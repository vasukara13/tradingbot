"""Price momentum with a long-term trend filter (avoid longs in downtrends)."""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

from .base import Strategy
from ..indicators import indicators as ind


class MomentumStrategy(Strategy):
    name = "momentum"

    def __init__(self, period: int = 60, trend_period: int = 100,
                 scale: float = 15.0, **kwargs):
        super().__init__(**kwargs)
        self.period = period
        self.trend_period = trend_period
        self.scale = scale

    def score(self, df: pd.DataFrame) -> pd.Series:
        roc = ind.roc(df["close"], self.period)
        base = np.tanh(roc / self.scale)
        trend = ind.sma(df["close"], self.trend_period)
        below = df["close"] < trend
        # In a downtrend, don't allow positive (long) conviction.
        return base.where(~below, np.minimum(base, 0.0))

    def indicator_snapshot(self, df: pd.DataFrame) -> Dict[str, float]:
        roc = ind.roc(df["close"], self.period).iloc[-1]
        trend = ind.sma(df["close"], self.trend_period).iloc[-1]
        return {f"roc{self.period}": round(float(roc), 2) if not np.isnan(roc) else float("nan"),
                f"sma{self.trend_period}": round(float(trend), 2) if not np.isnan(trend) else float("nan")}

    def _rationale(self, df, action, score, position) -> str:
        snap = self.indicator_snapshot(df)
        return (f"{self.period}-bar momentum {snap[f'roc{self.period}']}% "
                f"with price {'above' if score > 0 else 'below/near'} "
                f"SMA{self.trend_period}.")
