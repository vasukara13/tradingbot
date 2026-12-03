"""MACD momentum (histogram sign & strength)."""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

from .base import Strategy
from ..indicators import indicators as ind


class MACDStrategy(Strategy):
    name = "macd"

    def __init__(self, fast: int = 12, slow: int = 26, signal: int = 9, **kwargs):
        super().__init__(**kwargs)
        self.fast = fast
        self.slow = slow
        self.signal = signal

    def score(self, df: pd.DataFrame) -> pd.Series:
        _, _, hist = ind.macd(df["close"], self.fast, self.slow, self.signal)
        vol = df["close"].rolling(20, min_periods=5).std(ddof=0)
        hist_norm = hist / vol.replace(0, np.nan)
        return np.tanh(hist_norm)

    def indicator_snapshot(self, df: pd.DataFrame) -> Dict[str, float]:
        macd_line, signal_line, hist = ind.macd(
            df["close"], self.fast, self.slow, self.signal)
        return {"macd": round(float(macd_line.iloc[-1]), 3),
                "signal": round(float(signal_line.iloc[-1]), 3),
                "hist": round(float(hist.iloc[-1]), 3)}

    def _rationale(self, df, action, score, position) -> str:
        snap = self.indicator_snapshot(df)
        rel = "above" if snap["macd"] > snap["signal"] else "below"
        return (f"MACD {snap['macd']} is {rel} signal {snap['signal']} "
                f"(hist {snap['hist']:+}).")
