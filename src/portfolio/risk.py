"""Position sizing and stop-loss / target helpers (risk management)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RiskParams:
    risk_per_trade_pct: float = 1.0
    stop_loss_pct: float = 5.0
    target_pct: float = 10.0
    trailing_stop_pct: float = 0.0
    max_positions: int = 10
    max_alloc_pct: float = 20.0
    daily_loss_limit_pct: float = 5.0


def position_size(capital: float, price: float, risk: RiskParams,
                  available_cash: float = None) -> int:
    """Quantity to buy using fixed-fractional risk sizing, capped by allocation.

    - Risk-based qty: risk_amount / (price * stop_loss%). This caps the loss on
      the position to ``risk_per_trade_pct`` of capital if the stop is hit.
    - Allocation cap: never put more than ``max_alloc_pct`` of capital in one name.
    - Cash cap: never exceed cash actually available.
    """
    if price <= 0 or capital <= 0:
        return 0

    risk_amount = capital * risk.risk_per_trade_pct / 100.0
    per_share_risk = price * (risk.stop_loss_pct / 100.0)
    qty_risk = risk_amount / per_share_risk if per_share_risk > 0 else 0.0

    qty_alloc = (capital * risk.max_alloc_pct / 100.0) / price

    qty = min(qty_risk, qty_alloc)
    if available_cash is not None:
        qty = min(qty, available_cash / price)

    return max(int(qty), 0)


def stop_loss_price(entry: float, risk: RiskParams, direction: int = 1) -> float:
    return entry * (1 - direction * risk.stop_loss_pct / 100.0)


def target_price(entry: float, risk: RiskParams, direction: int = 1) -> float:
    return entry * (1 + direction * risk.target_pct / 100.0)


def atr_levels(price: float, atr_val: float, style: str,
               risk: RiskParams) -> tuple[float, float, float, float]:
    """Volatility-adaptive (stop_loss, target, sl_pct, target_pct) from ATR.

    Falls back to fixed percentage stops from ``risk`` when ATR is unavailable.
    """
    if price <= 0 or atr_val <= 0 or atr_val != atr_val:  # NaN check
        return (round(stop_loss_price(price, risk), 2),
                round(target_price(price, risk), 2),
                round(risk.stop_loss_pct, 2),
                round(risk.target_pct, 2))

    atr_pct = (atr_val / price) * 100.0
    if str(style).lower() == "intraday":
        # Keep intraday stops wide enough that Indian fees+slippage don't destroy R:R.
        sl_pct = min(max(1.4 * atr_pct, 0.85), 2.2)
        tg_pct = max(2.2 * sl_pct, min(max(3.0 * atr_pct, 2.0), 5.0))
    else:
        sl_pct = min(max(1.8 * atr_pct, 2.5), 7.5)
        tg_pct = max(2.1 * sl_pct, min(max(3.8 * atr_pct, 6.0), 18.0))

    sl = round(price * (1.0 - sl_pct / 100.0), 2)
    tg = round(price * (1.0 + tg_pct / 100.0), 2)
    return sl, tg, round(sl_pct, 2), round(tg_pct, 2)


def estimate_roundtrip_pnl(entry: float, exit_price: float, qty: int,
                           cost_model) -> tuple[float, float]:
    """Return ``(net_pnl_inr, total_charges_inr)`` after slippage and Indian fees."""
    if qty <= 0 or entry <= 0 or exit_price <= 0:
        return 0.0, 0.0
    buy_fill = cost_model.fill_price("BUY", entry)
    sell_fill = cost_model.fill_price("SELL", exit_price)
    fees = (cost_model.charges("BUY", buy_fill, qty)
            + cost_model.charges("SELL", sell_fill, qty))
    net = (sell_fill - buy_fill) * qty - fees
    return round(net, 2), round(fees, 2)
