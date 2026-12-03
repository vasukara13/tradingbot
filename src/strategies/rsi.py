"""RSI mean-reversion (buy oversold, exit as it recovers)."""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

from .base import Strategy
from ..indicators import indicators as ind


class RSIStrategy(Strategy):
    name = "rsi"

    def __init__(self, period: int = 14, entry_threshold: float = 0.5,
                 exit_threshold: float = 0.0, **kwargs):
        # Buy when RSI <= ~40 (score >= 0.5), exit when RSI >= 50 (score <= 0).
        kwargs.pop("entry_threshold", None)
        kwargs.pop("exit_threshold", None)
        super().__init__(entry_threshold=entry_threshold,
                         exit_threshold=exit_threshold, **kwargs)
        self.period = period

    def score(self, df: pd.DataFrame) -> pd.Series:
        rsi = ind.rsi(df["close"], self.period)
        return ((50.0 - rsi) / 20.0).clip(-1, 1)

    def indicator_snapshot(self, df: pd.DataFrame) -> Dict[str, float]:
        rsi = ind.rsi(df["close"], self.period).iloc[-1]
        return {"rsi": round(float(rsi), 1) if not np.isnan(rsi) else float("nan")}

    def _rationale(self, df, action, score, position) -> str:
        rsi = self.indicator_snapshot(df)["rsi"]
        state = "oversold" if rsi < 40 else ("overbought" if rsi > 60 else "neutral")
        return f"RSI({self.period}) = {rsi} ({state})."
