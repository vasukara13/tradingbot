"""Realistic Indian equity transaction-cost model + slippage.

Approximates a discount broker (Zerodha-style) so simulated P&L reflects the
real drag of brokerage, STT, exchange charges, GST, SEBI fees and stamp duty.
Figures are close approximations, not exact regulatory values.
"""
from __future__ import annotations

from dataclasses import dataclass

# Rates as fractions of turnover.
_EXCHANGE_TXN = 0.0000297   # NSE ~0.00297%
_SEBI = 0.000001            # Rs.10 per crore = 0.0001%
_GST = 0.18                 # on (brokerage + txn + sebi)


@dataclass
class CostModel:
    segment: str = "delivery"          # "delivery" | "intraday"
    brokerage_per_order: float = 20.0  # intraday cap (INR)
    slippage_bps: float = 5.0

    def brokerage(self, turnover: float) -> float:
        if self.segment == "delivery":
            return 0.0
        return min(self.brokerage_per_order, 0.0003 * turnover)  # 0.03% capped

    def charges(self, side: str, price: float, qty: float) -> float:
        """Total statutory + brokerage charges for one order."""
        side = side.upper()
        turnover = price * qty
        if turnover <= 0:
            return 0.0

        brokerage = self.brokerage(turnover)
        if self.segment == "delivery":
            stt = 0.001 * turnover                                  # 0.1% both sides
            stamp = 0.00015 * turnover if side == "BUY" else 0.0    # 0.015% buy
        else:  # intraday
            stt = 0.00025 * turnover if side == "SELL" else 0.0     # 0.025% sell
            stamp = 0.00003 * turnover if side == "BUY" else 0.0    # 0.003% buy

        txn = _EXCHANGE_TXN * turnover
        sebi = _SEBI * turnover
        gst = _GST * (brokerage + txn + sebi)
        return brokerage + stt + stamp + txn + sebi + gst

    def fill_price(self, side: str, price: float) -> float:
        """Apply slippage: buys fill a little higher, sells a little lower."""
        slip = self.slippage_bps / 10000.0
        return price * (1 + slip) if side.upper() == "BUY" else price * (1 - slip)
