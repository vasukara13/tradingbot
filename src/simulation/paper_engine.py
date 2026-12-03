"""Paper-trading simulation engine for Swing and Intraday styles.

Enforces realistic risk controls:
- Intrabar stop-loss, take-profit, and trailing stop-loss
- Daily loss circuit-breaker (halts new entries for the day when hit)
- Intraday auto-square-off at/after 15:15 IST (or last bar of each session)
- Indian brokerage, STT, GST, stamp duty, and slippage via CostModel
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from ..backtest.metrics import compute_metrics, periods_per_year
from ..data.provider import DataProvider
from ..data.universe import get_universe
from ..indicators import indicators as ind
from ..portfolio.broker_sim import CostModel
from ..portfolio.portfolio import Portfolio
from ..portfolio.risk import (RiskParams, atr_levels, position_size,
                              stop_loss_price, target_price)
from ..strategies.base import Strategy
from ..utils.logging import get_logger

log = get_logger("simulation")

_INTRADAY_SQUAREOFF_TIME = time(15, 15)


@dataclass
class SimResult:
    equity_curve: pd.Series
    metrics: Dict[str, float] = field(default_factory=dict)
    summary: Dict[str, float] = field(default_factory=dict)
    trades: List[dict] = field(default_factory=list)
    holdings: pd.DataFrame = field(default_factory=pd.DataFrame)


class SimulationEngine:
    def __init__(self, config, provider: DataProvider, strategy: Strategy):
        self.config = config
        self.provider = provider
        self.strategy = strategy
        self.style = (config.trading.style or "swing").lower()
        self.risk = RiskParams(
            risk_per_trade_pct=config.risk.risk_per_trade_pct,
            stop_loss_pct=config.risk.stop_loss_pct,
            target_pct=config.risk.target_pct,
            trailing_stop_pct=config.risk.trailing_stop_pct,
            max_positions=config.risk.max_positions,
            max_alloc_pct=config.risk.max_alloc_pct,
            daily_loss_limit_pct=config.risk.daily_loss_limit_pct,
        )
        cost_seg = "intraday" if self.style == "intraday" else config.costs.segment
        self.cost_model = CostModel(
            segment=cost_seg,
            brokerage_per_order=config.costs.brokerage_per_order,
            slippage_bps=config.costs.slippage_bps,
        )
        self.portfolio = Portfolio(config.capital, self.cost_model)
        self.last_prices: Dict[str, float] = {}
        self.equity_curve = pd.Series(dtype=float)

    def _universe(self, symbols: Optional[List[str]]) -> List[str]:
        if symbols:
            return symbols
        return get_universe(self.config.universe.segments,
                            self.config.universe.custom,
                            self.config.universe.max_symbols)

    # -- historical replay -----------------------------------------------
    def run_replay(self, symbols: Optional[List[str]] = None,
                   interval: Optional[str] = None,
                   lookback_days: Optional[int] = None,
                   warmup_bars: int = 60,
                   use_atr: bool = False) -> SimResult:
        symbols = self._universe(symbols)
        interval = interval or self.config.data.interval
        lookback_days = lookback_days or self.config.data.lookback_days

        data = self.provider.get_history_multi(symbols, interval, lookback_days)
        min_req = 25 if interval in DataProvider.INTRADAY_MAX_DAYS else min(warmup_bars, 55)
        data = {s: d for s, d in data.items() if d is not None and len(d) > min_req}
        if not data:
            return SimResult(pd.Series(dtype=float))

        # Precompute shifted target positions, scores, and optional ATR (no lookahead).
        pos_map: Dict[str, pd.Series] = {}
        score_map: Dict[str, pd.Series] = {}
        atr_map: Dict[str, pd.Series] = {}
        for sym, df in data.items():
            pos_map[sym] = self.strategy.generate_positions(df).shift(1).fillna(0.0)
            score_map[sym] = self.strategy.score(df).clip(-1, 1).shift(1).fillna(0.0)
            if use_atr:
                atr_map[sym] = ind.atr(df["high"], df["low"], df["close"], 14).shift(1)

        all_dates = sorted(set().union(*[df.index for df in data.values()]))
        eff_warmup = min(warmup_bars, max(20, len(all_dates) // 4))
        all_dates = all_dates[eff_warmup:]
        if not all_dates:
            return SimResult(pd.Series(dtype=float))

        is_intraday_series = (
            self.style == "intraday"
            and len(all_dates) > 1
            and pd.DatetimeIndex(all_dates).normalize().duplicated().any()
        )

        self.portfolio = Portfolio(self.config.capital, self.cost_model)
        self.last_prices = {}
        self._cooldown_until: Dict[str, int] = {}  # prevent immediate churn after stop-loss
        eq_times: List[datetime] = []
        eq_vals: List[float] = []

        current_day = None
        day_start_equity = float(self.config.capital)
        n_dates = len(all_dates)

        for idx, t in enumerate(all_dates):
            for sym, df in data.items():
                if t in df.index:
                    self.last_prices[sym] = float(df.at[t, "close"])

            t_day = t.date() if hasattr(t, "date") else None
            if t_day != current_day:
                current_day = t_day
                day_start_equity = self.portfolio.total_equity(self.last_prices)

            self._process_exits(t, idx, data, pos_map)

            # Intraday auto-square-off at/after 15:15 IST or on session's final bar.
            squareoff_now = False
            if is_intraday_series:
                next_day = (all_dates[idx + 1].date() if idx + 1 < n_dates
                            and hasattr(all_dates[idx + 1], "date") else None)
                t_time = t.time() if hasattr(t, "time") else time(0, 0)
                if t_time >= _INTRADAY_SQUAREOFF_TIME or next_day != t_day:
                    squareoff_now = True
                    for sym in list(self.portfolio.positions):
                        pos = self.portfolio.positions[sym]
                        px = self.last_prices.get(sym, pos.avg_price)
                        self.portfolio.sell(sym, pos.quantity, px, t, "eod-squareoff")

            # Daily loss circuit-breaker: halt new entries if daily loss limit hit.
            equity_now = self.portfolio.total_equity(self.last_prices)
            daily_dd_pct = (
                (day_start_equity - equity_now) / day_start_equity * 100.0
                if day_start_equity > 0 else 0.0
            )
            limit_hit = (
                self.risk.daily_loss_limit_pct > 0
                and daily_dd_pct >= self.risk.daily_loss_limit_pct
            )

            if not squareoff_now and not limit_hit:
                self._process_entries(t, idx, data, pos_map, score_map,
                                      atr_map if use_atr else None)

            eq_times.append(t)
            eq_vals.append(self.portfolio.total_equity(self.last_prices))

        self.equity_curve = pd.Series(eq_vals, index=pd.to_datetime(eq_times))
        return self._build_result(interval)

    def _process_exits(self, t, bar_idx: int, data, pos_map) -> None:
        trail_pct = self.risk.trailing_stop_pct
        for sym in list(self.portfolio.positions):
            df = data.get(sym)
            if df is None or t not in df.index:
                continue
            pos = self.portfolio.positions[sym]
            bar = df.loc[t]
            # Check stop-loss before updating trail (gap-down fills at open, not stop).
            if pos.stop_loss and bar["low"] <= pos.stop_loss:
                exit_px = min(pos.stop_loss, float(bar["open"]))
                self.portfolio.sell(sym, pos.quantity, exit_px, t, "stop-loss")
                self._cooldown_until[sym] = bar_idx + 3
                continue
            if pos.target and bar["high"] >= pos.target:
                exit_px = max(pos.target, float(bar["open"]))
                self.portfolio.sell(sym, pos.quantity, exit_px, t, "target")
                continue
            # Ratchet trailing stop upward on new highs.
            if trail_pct and trail_pct > 0:
                hi = float(bar["high"])
                if hi > pos.highest_price:
                    pos.highest_price = hi
                trailed = pos.highest_price * (1.0 - trail_pct / 100.0)
                if pos.stop_loss is None or trailed > pos.stop_loss:
                    pos.stop_loss = trailed
            if pos_map[sym].loc[t] <= 0:
                self.portfolio.sell(sym, pos.quantity, float(bar["close"]), t, "signal")

    def _process_entries(self, t, bar_idx: int, data, pos_map, score_map, atr_map=None) -> None:
        equity_now = self.portfolio.total_equity(self.last_prices)
        candidates = []
        for sym, df in data.items():
            if t not in df.index or sym in self.portfolio.positions:
                continue
            if bar_idx < self._cooldown_until.get(sym, -1):
                continue
            if pos_map[sym].loc[t] > 0:
                candidates.append((sym, float(score_map[sym].loc[t])))
        candidates.sort(key=lambda x: x[1], reverse=True)

        for sym, _score in candidates:
            if len(self.portfolio.positions) >= self.risk.max_positions:
                break
            close = float(data[sym].at[t, "close"])
            if atr_map is not None and sym in atr_map and t in atr_map[sym].index:
                atr_v = float(atr_map[sym].loc[t])
                sl, tg, sl_pct, tg_pct = atr_levels(close, atr_v, self.style, self.risk)
                eff_risk = RiskParams(
                    risk_per_trade_pct=self.risk.risk_per_trade_pct,
                    stop_loss_pct=sl_pct, target_pct=tg_pct,
                    trailing_stop_pct=self.risk.trailing_stop_pct,
                    max_positions=self.risk.max_positions,
                    max_alloc_pct=self.risk.max_alloc_pct,
                    daily_loss_limit_pct=self.risk.daily_loss_limit_pct,
                )
            else:
                sl = stop_loss_price(close, self.risk)
                tg = target_price(close, self.risk)
                eff_risk = self.risk

            qty = position_size(equity_now, close, eff_risk,
                                available_cash=self.portfolio.cash)
            if qty <= 0:
                continue
            self.portfolio.buy(sym, qty, close, t, sl, tg)

    # -- results ----------------------------------------------------------
    def _build_result(self, interval: str) -> SimResult:
        returns = self.equity_curve.pct_change().fillna(0.0)
        roundtrips = [{"pnl": t["realized_pnl"]} for t in self.portfolio.trades
                      if t["side"] == "SELL"]
        metrics = compute_metrics(self.equity_curve, returns, roundtrips,
                                  ppy=periods_per_year(interval))
        return SimResult(
            equity_curve=self.equity_curve,
            metrics=metrics,
            summary=self.portfolio.summary(self.last_prices),
            trades=self.portfolio.trades,
            holdings=self.portfolio.holdings_frame(self.last_prices),
        )
