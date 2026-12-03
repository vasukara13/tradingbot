"""Supertrend (ATR-based trend following)."""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

from .base import Strategy
from ..indicators import indicators as ind


class SupertrendStrategy(Strategy):
    name = "supertrend"

    def __init__(self, period: int = 10, multiplier: float = 3.0, **kwargs):
        super().__init__(**kwargs)
        self.period = period
        self.multiplier = multiplier

    def score(self, df: pd.DataFrame) -> pd.Series:
        _, direction = ind.supertrend(df, self.period, self.multiplier)
        return direction.fillna(0.0)

    def indicator_snapshot(self, df: pd.DataFrame) -> Dict[str, float]:
        st, direction = ind.supertrend(df, self.period, self.multiplier)
        return {"supertrend": round(float(st.iloc[-1]), 2)
                if not np.isnan(st.iloc[-1]) else float("nan"),
                "direction": int(direction.iloc[-1])
                if not np.isnan(direction.iloc[-1]) else 0}

    def _rationale(self, df, action, score, position) -> str:
        snap = self.indicator_snapshot(df)
        trend = "uptrend" if snap["direction"] == 1 else "downtrend"
        return f"Supertrend {snap['supertrend']} indicates {trend}."
