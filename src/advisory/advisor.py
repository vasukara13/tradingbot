"""Advisory (alerts-only) engine for Swing & Intraday NSE scanning.

Scans any NSE universe (NIFTY 50, NIFTY 500, or all ~2,400+ NSE stocks) and
produces ranked BUY/SELL setups with entry, ATR-adapted stop-loss & target,
exact net expected profit in INR (after Indian brokerage, STT, GST, stamp duty
and slippage), max loss, risk:reward ratio, and a 0-100% confidence score.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from ..data.provider import DataProvider
from ..data.universe import get_universe, symbol_meta
from ..indicators import indicators as ind
from ..portfolio.broker_sim import CostModel
from ..portfolio.risk import (RiskParams, atr_levels, estimate_roundtrip_pnl,
                              position_size, stop_loss_price, target_price)
from ..strategies.base import Action, Strategy


def _avg_daily_turnover(df: pd.DataFrame) -> float:
    """Estimate recent average daily traded value in INR (works for 1d & intraday)."""
    val = df["close"] * df["volume"]
    is_intraday = (
        len(df) > 1
        and isinstance(df.index, pd.DatetimeIndex)
        and df.index.normalize().duplicated().any()
    )
    if is_intraday:
        daily = val.groupby(df.index.normalize()).sum()
        return float(daily.tail(5).mean()) if len(daily) else 0.0
    return float(val.tail(20).mean()) if len(val) else 0.0


def _confidence_pct(score: float, rr: float, vol_ratio: float, fresh: bool) -> int:
    """Calibrated 0-100% confidence score (capped at 96%; markets are never 100%)."""
    conf = 30.0 + 62.0 * min(abs(score), 1.0)
    if rr >= 2.0:
        conf += 4.0
    if vol_ratio >= 1.3:
        conf += 4.0
    if fresh:
        conf += 3.0
    return int(round(max(10.0, min(96.0, conf))))


@dataclass
class Recommendation:
    symbol: str
    action: str            # BUY | SELL
    price: float           # suggested entry / current price
    quantity: int
    investment: float
    stop_loss: float
    target: float
    confidence: float      # 0..1 (backwards-compatible)
    score: float           # -1..1
    risk_pct: float
    reward_pct: float
    rationale: str
    fresh: bool = False    # True if the signal flipped on the latest bar
    reason: str = ""       # for SELL: why exit
    company: str = ""
    sector: str = ""
    style: str = "swing"
    expected_profit: float = 0.0      # net profit at target (INR, after fees)
    expected_profit_pct: float = 0.0  # net return % on investment
    max_loss: float = 0.0             # net loss at stop-loss (INR, positive number)
    risk_reward: float = 0.0          # expected_profit / max_loss
    confidence_pct: int = 0           # 0..100 calibrated score
    charges: float = 0.0              # estimated round-trip fees (INR)
    last_bar: str = ""

    def to_row(self) -> Dict[str, object]:
        return {
            "Stock": self.symbol.replace(".NS", ""),
            "Sector": self.sector or "-",
            "Action": self.action,
            "Confidence %": self.confidence_pct,
            "Entry (Rs)": round(self.price, 2),
            "Stop-Loss (Rs)": round(self.stop_loss, 2),
            "Target (Rs)": round(self.target, 2),
            "Qty": self.quantity,
            "Invest (Rs)": round(self.investment, 0),
            "Est. Profit (Rs)": round(self.expected_profit, 0),
            "Profit %": round(self.expected_profit_pct, 2),
            "Max Risk (Rs)": round(self.max_loss, 0),
            "R:R": round(self.risk_reward, 2),
            "Fresh": "NEW" if self.fresh else "",
            "Why": self.rationale,
        }


@dataclass
class AdvisoryResult:
    buys: List[Recommendation] = field(default_factory=list)
    sells: List[Recommendation] = field(default_factory=list)
    scanned: int = 0
    skipped_illiquid: int = 0
    style: str = "swing"
    charts: Dict[str, pd.DataFrame] = field(default_factory=dict)


class Advisor:
    def __init__(self, config, provider: DataProvider, strategy: Strategy):
        self.config = config
        self.provider = provider
        self.strategy = strategy
        self.risk = RiskParams(
            risk_per_trade_pct=config.risk.risk_per_trade_pct,
            stop_loss_pct=config.risk.stop_loss_pct,
            target_pct=config.risk.target_pct,
            trailing_stop_pct=config.risk.trailing_stop_pct,
            max_positions=config.risk.max_positions,
            max_alloc_pct=config.risk.max_alloc_pct,
            daily_loss_limit_pct=config.risk.daily_loss_limit_pct,
        )

    def _universe(self, symbols: Optional[List[str]]) -> List[str]:
        if symbols:
            return symbols
        return get_universe(self.config.universe.segments,
                            self.config.universe.custom,
                            self.config.universe.max_symbols)

    def recommend(self, symbols: Optional[List[str]] = None,
                  capital: Optional[float] = None,
                  min_confidence: float = 0.0,
                  current_holdings: Optional[Dict[str, dict]] = None,
                  style: Optional[str] = None,
                  interval: Optional[str] = None,
                  lookback_days: Optional[int] = None,
                  use_atr: bool = True,
                  min_turnover_inr: float = 0.0,
                  min_price: float = 0.0,
                  full_capital: bool = False,
                  progress_cb=None) -> AdvisoryResult:
        symbols = self._universe(symbols)
        capital = capital if capital is not None else self.config.capital
        eff_style = (style or self.config.trading.style or "swing").lower()
        eff_interval = interval or self.config.data.interval
        eff_lookback = lookback_days or self.config.data.lookback_days

        cost_seg = "intraday" if eff_style == "intraday" else self.config.costs.segment
        cost_model = CostModel(
            segment=cost_seg,
            brokerage_per_order=self.config.costs.brokerage_per_order,
            slippage_bps=self.config.costs.slippage_bps,
        )

        data = self.provider.get_history_multi(
            symbols, eff_interval, eff_lookback, progress_cb=progress_cb)
        meta = symbol_meta()
        min_bars = 30 if eff_interval in DataProvider.INTRADAY_MAX_DAYS else 55

        buys: List[Recommendation] = []
        sells: List[Recommendation] = []
        skipped_illiquid = 0

        for sym, df in data.items():
            if df is None or len(df) < min_bars:
                continue

            price = float(df["close"].iloc[-1])
            held_now = bool(current_holdings and sym in current_holdings)
            if not held_now:
                if min_price > 0 and price < min_price:
                    skipped_illiquid += 1
                    continue
                if min_turnover_inr > 0 and _avg_daily_turnover(df) < min_turnover_inr:
                    skipped_illiquid += 1
                    continue

            sig = self.strategy.latest(df)
            price = sig.price
            if not np.isfinite(price) or price <= 0:
                continue

            company, sector = meta.get(sym, (sym.replace(".NS", ""), ""))
            last_bar = str(df.index[-1])[:16] if len(df) else ""
            vr_s = ind.volume_ratio(df["volume"], 20)
            vol_ratio = float(vr_s.iloc[-1]) if len(vr_s) and np.isfinite(vr_s.iloc[-1]) else 1.0
            if len(vr_s) >= 2 and vol_ratio < 0.35 and np.isfinite(vr_s.iloc[-2]):
                vol_ratio = float(vr_s.iloc[-2])

            # Exit advice for names the user already holds.
            if held_now:
                if sig.current_position <= 0 or sig.action == Action.SELL:
                    held = current_holdings[sym]
                    qty_h = int(held.get("qty", 0))
                    conf_p = _confidence_pct(sig.score, 1.5, vol_ratio, sig.action == Action.SELL)
                    sells.append(Recommendation(
                        symbol=sym, action="SELL", price=price, quantity=qty_h,
                        investment=round(price * qty_h, 2),
                        stop_loss=held.get("stop_loss", 0.0),
                        target=held.get("target", 0.0),
                        confidence=sig.confidence, score=sig.score,
                        risk_pct=self.risk.stop_loss_pct,
                        reward_pct=self.risk.target_pct,
                        rationale=sig.rationale,
                        reason="Signal turned bearish / exit condition met.",
                        company=company, sector=sector, style=eff_style,
                        confidence_pct=conf_p, last_bar=last_bar,
                    ))

            # Buy candidates: currently long AND meets conviction threshold.
            if sig.current_position > 0 and sig.score >= max(min_confidence, 0.0):
                if use_atr:
                    atr_series = ind.atr(df["high"], df["low"], df["close"], 14)
                    atr_v = float(atr_series.iloc[-1]) if len(atr_series) else float("nan")
                    sl, tg, sl_pct, tg_pct = atr_levels(price, atr_v, eff_style, self.risk)
                else:
                    sl = round(stop_loss_price(price, self.risk), 2)
                    tg = round(target_price(price, self.risk), 2)
                    sl_pct = round(self.risk.stop_loss_pct, 2)
                    tg_pct = round(self.risk.target_pct, 2)

                if not (sl < price < tg):
                    continue

                # Size against actual stop distance so risk-per-trade stays exact.
                eff_risk = RiskParams(
                    risk_per_trade_pct=self.risk.risk_per_trade_pct,
                    stop_loss_pct=sl_pct,
                    target_pct=tg_pct,
                    trailing_stop_pct=self.risk.trailing_stop_pct,
                    max_positions=self.risk.max_positions,
                    max_alloc_pct=self.risk.max_alloc_pct,
                    daily_loss_limit_pct=self.risk.daily_loss_limit_pct,
                )
                sized = _size_buy(price, sl, tg, capital, eff_risk, cost_model,
                                  full_capital=full_capital)
                if sized is None:
                    continue
                qty, investment, net_profit, net_profit_pct, max_loss, rr, fees = sized

                fresh = sig.action == Action.BUY
                conf_p = _confidence_pct(sig.score, rr, vol_ratio, fresh)

                buys.append(Recommendation(
                    symbol=sym, action="BUY", price=price, quantity=qty,
                    investment=investment, stop_loss=sl, target=tg,
                    confidence=round(conf_p / 100.0, 2), score=sig.score,
                    risk_pct=sl_pct, reward_pct=tg_pct,
                    rationale=sig.rationale, fresh=fresh,
                    company=company, sector=sector, style=eff_style,
                    expected_profit=net_profit,
                    expected_profit_pct=net_profit_pct,
                    max_loss=max_loss, risk_reward=rr,
                    confidence_pct=conf_p, charges=fees, last_bar=last_bar,
                ))

        buys.sort(key=lambda r: (r.confidence_pct, r.score, r.expected_profit_pct),
                  reverse=True)

        # Keep recent candles for top picks + sells so UI charts render instantly.
        keep_syms = {r.symbol for r in buys[:30]} | {r.symbol for r in sells}
        charts = {s: data[s].tail(160) for s in keep_syms if s in data}

        return AdvisoryResult(
            buys=buys, sells=sells, scanned=len(data),
            skipped_illiquid=skipped_illiquid, style=eff_style, charts=charts,
        )


def _size_buy(price: float, stop_loss: float, target: float, capital: float,
              risk: RiskParams, cost_model: CostModel,
              full_capital: bool = False):
    """Compute (qty, investment, net_profit, net_profit_pct, max_loss, rr, fees)."""
    if full_capital:
        qty = int(capital // price) if (price > 0 and capital > 0) else 0
    else:
        qty = position_size(capital, price, risk, available_cash=capital)
    if qty <= 0:
        return None
    investment = round(price * qty, 2)
    net_profit, fees = estimate_roundtrip_pnl(price, target, qty, cost_model)
    net_loss_signed, _ = estimate_roundtrip_pnl(price, stop_loss, qty, cost_model)
    max_loss = round(abs(min(net_loss_signed, 0.0)), 2)
    if net_profit <= 0:
        return None
    rr = round(net_profit / max_loss, 2) if max_loss > 0 else 0.0
    net_profit_pct = round(net_profit / investment * 100.0, 2) if investment > 0 else 0.0
    return qty, investment, net_profit, net_profit_pct, max_loss, rr, fees


def resize_recommendations(recs: List[Recommendation], capital: float,
                           config, style: str = "swing",
                           full_capital: bool = False) -> List[Recommendation]:
    """Recompute qty, investment, net profit, and max loss for a new capital."""
    from dataclasses import replace

    cost_seg = "intraday" if style == "intraday" else config.costs.segment
    cost_model = CostModel(
        segment=cost_seg,
        brokerage_per_order=config.costs.brokerage_per_order,
        slippage_bps=config.costs.slippage_bps,
    )
    out: List[Recommendation] = []
    for r in recs:
        eff_risk = RiskParams(
            risk_per_trade_pct=config.risk.risk_per_trade_pct,
            stop_loss_pct=r.risk_pct or config.risk.stop_loss_pct,
            target_pct=r.reward_pct or config.risk.target_pct,
            trailing_stop_pct=config.risk.trailing_stop_pct,
            max_positions=config.risk.max_positions,
            max_alloc_pct=config.risk.max_alloc_pct,
            daily_loss_limit_pct=config.risk.daily_loss_limit_pct,
        )
        sized = _size_buy(r.price, r.stop_loss, r.target, capital, eff_risk,
                          cost_model, full_capital=full_capital)
        if sized is None:
            continue
        qty, investment, net_profit, net_profit_pct, max_loss, rr, fees = sized
        out.append(replace(
            r, quantity=qty, investment=investment,
            expected_profit=net_profit, expected_profit_pct=net_profit_pct,
            max_loss=max_loss, risk_reward=rr, charges=fees,
        ))
    return out
