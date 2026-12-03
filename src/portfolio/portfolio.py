"""Portfolio accounting: cash, positions, realized/unrealized P&L, trade log."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

from .broker_sim import CostModel


@dataclass
class Position:
    symbol: str
    quantity: int
    avg_price: float
    stop_loss: Optional[float] = None
    target: Optional[float] = None
    entry_time: Optional[datetime] = None
    highest_price: float = 0.0

    def __post_init__(self) -> None:
        if self.highest_price <= 0:
            self.highest_price = self.avg_price


class Portfolio:
    """Tracks cash and holdings for the paper-trading simulator."""

    def __init__(self, initial_cash: float, cost_model: Optional[CostModel] = None):
        self.initial_cash = float(initial_cash)
        self.cash = float(initial_cash)
        self.cost_model = cost_model or CostModel()
        self.positions: Dict[str, Position] = {}
        self.realized_pnl = 0.0
        self.total_fees = 0.0
        self.trades: List[dict] = []

    # -- orders -----------------------------------------------------------
    def buy(self, symbol: str, qty: int, price: float,
            timestamp: Optional[datetime] = None,
            stop_loss: Optional[float] = None,
            target: Optional[float] = None) -> bool:
        if qty <= 0:
            return False
        fill = self.cost_model.fill_price("BUY", price)
        charges = self.cost_model.charges("BUY", fill, qty)
        total_cost = fill * qty + charges
        if total_cost > self.cash + 1e-6:
            return False  # insufficient cash

        self.cash -= total_cost
        self.total_fees += charges

        pos = self.positions.get(symbol)
        if pos:
            new_qty = pos.quantity + qty
            pos.avg_price = (pos.avg_price * pos.quantity + fill * qty) / new_qty
            pos.quantity = new_qty
            if stop_loss is not None:
                pos.stop_loss = stop_loss
            if target is not None:
                pos.target = target
        else:
            self.positions[symbol] = Position(
                symbol, qty, fill, stop_loss, target, timestamp)

        self.trades.append({
            "time": timestamp, "symbol": symbol, "side": "BUY",
            "qty": qty, "price": round(fill, 2), "charges": round(charges, 2),
            "realized_pnl": 0.0,
        })
        return True

    def sell(self, symbol: str, qty: int, price: float,
             timestamp: Optional[datetime] = None,
             reason: str = "") -> bool:
        pos = self.positions.get(symbol)
        if not pos or qty <= 0:
            return False
        qty = min(qty, pos.quantity)

        fill = self.cost_model.fill_price("SELL", price)
        charges = self.cost_model.charges("SELL", fill, qty)
        proceeds = fill * qty - charges

        self.cash += proceeds
        self.total_fees += charges
        realized = (fill - pos.avg_price) * qty - charges
        self.realized_pnl += realized

        pos.quantity -= qty
        if pos.quantity <= 0:
            del self.positions[symbol]

        self.trades.append({
            "time": timestamp, "symbol": symbol, "side": "SELL",
            "qty": qty, "price": round(fill, 2), "charges": round(charges, 2),
            "realized_pnl": round(realized, 2), "reason": reason,
        })
        return True

    # -- valuation --------------------------------------------------------
    def market_value(self, prices: Dict[str, float]) -> float:
        total = 0.0
        for sym, pos in self.positions.items():
            px = prices.get(sym, pos.avg_price)
            total += pos.quantity * px
        return total

    def total_equity(self, prices: Dict[str, float]) -> float:
        return self.cash + self.market_value(prices)

    def unrealized_pnl(self, prices: Dict[str, float]) -> float:
        total = 0.0
        for sym, pos in self.positions.items():
            px = prices.get(sym, pos.avg_price)
            total += (px - pos.avg_price) * pos.quantity
        return total

    def holdings_frame(self, prices: Dict[str, float]) -> pd.DataFrame:
        rows = []
        for sym, pos in self.positions.items():
            px = prices.get(sym, pos.avg_price)
            value = pos.quantity * px
            upnl = (px - pos.avg_price) * pos.quantity
            cost_basis = pos.avg_price * pos.quantity
            rows.append({
                "Symbol": sym,
                "Qty": pos.quantity,
                "Avg Price": round(pos.avg_price, 2),
                "LTP": round(px, 2),
                "Value": round(value, 2),
                "Unrealized P&L": round(upnl, 2),
                "P&L %": round(upnl / cost_basis * 100.0, 2) if cost_basis else 0.0,
                "Stop": round(pos.stop_loss, 2) if pos.stop_loss else None,
                "Target": round(pos.target, 2) if pos.target else None,
            })
        return pd.DataFrame(rows)

    def summary(self, prices: Dict[str, float]) -> dict:
        equity = self.total_equity(prices)
        return {
            "cash": round(self.cash, 2),
            "holdings_value": round(self.market_value(prices), 2),
            "total_equity": round(equity, 2),
            "realized_pnl": round(self.realized_pnl, 2),
            "unrealized_pnl": round(self.unrealized_pnl(prices), 2),
            "total_pnl": round(equity - self.initial_cash, 2),
            "total_pnl_pct": round((equity / self.initial_cash - 1) * 100.0, 2)
            if self.initial_cash else 0.0,
            "total_fees": round(self.total_fees, 2),
            "num_positions": len(self.positions),
        }
