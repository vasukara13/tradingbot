"""Bollinger Band mean-reversion (buy near lower band, exit toward mean)."""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

from .base import Strategy
from ..indicators import indicators as ind


class BollingerStrategy(Strategy):
    name = "bollinger"

    def __init__(self, period: int = 20, num_std: float = 2.0,
                 entry_threshold: float = 0.5, exit_threshold: float = 0.0,
                 **kwargs):
        kwargs.pop("entry_threshold", None)
        kwargs.pop("exit_threshold", None)
        super().__init__(entry_threshold=entry_threshold,
                         exit_threshold=exit_threshold, **kwargs)
        self.period = period
        self.num_std = num_std

    def score(self, df: pd.DataFrame) -> pd.Series:
        middle, upper, _ = ind.bollinger(df["close"], self.period, self.num_std)
        half_width = (upper - middle).replace(0, np.nan)
        return ((middle - df["close"]) / half_width).clip(-1, 1)

    def indicator_snapshot(self, df: pd.DataFrame) -> Dict[str, float]:
        middle, upper, lower = ind.bollinger(df["close"], self.period, self.num_std)
        return {"lower": round(float(lower.iloc[-1]), 2),
                "middle": round(float(middle.iloc[-1]), 2),
                "upper": round(float(upper.iloc[-1]), 2),
                "close": round(float(df["close"].iloc[-1]), 2)}

    def _rationale(self, df, action, score, position) -> str:
        snap = self.indicator_snapshot(df)
        return (f"Close {snap['close']} vs bands "
                f"[{snap['lower']}, {snap['middle']}, {snap['upper']}]; "
                f"{'near lower (cheap)' if score > 0 else 'near upper (rich)'}.")
