"""Moving-average crossover (trend following)."""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

from .base import Action, Strategy
from ..indicators import indicators as ind


class MACrossoverStrategy(Strategy):
    name = "ma_crossover"

    def __init__(self, fast: int = 20, slow: int = 50, **kwargs):
        super().__init__(**kwargs)
        self.fast = fast
        self.slow = slow

    def score(self, df: pd.DataFrame) -> pd.Series:
        ema_fast = ind.ema(df["close"], self.fast)
        ema_slow = ind.ema(df["close"], self.slow)
        gap = (ema_fast - ema_slow) / ema_slow.replace(0, np.nan)
        return np.tanh(20.0 * gap)

    def indicator_snapshot(self, df: pd.DataFrame) -> Dict[str, float]:
        ema_fast = ind.ema(df["close"], self.fast).iloc[-1]
        ema_slow = ind.ema(df["close"], self.slow).iloc[-1]
        return {f"ema{self.fast}": round(float(ema_fast), 2),
                f"ema{self.slow}": round(float(ema_slow), 2)}

    def _rationale(self, df, action, score, position) -> str:
        snap = self.indicator_snapshot(df)
        rel = "above" if snap[f"ema{self.fast}"] > snap[f"ema{self.slow}"] else "below"
        return (f"EMA{self.fast} is {rel} EMA{self.slow} "
                f"({snap[f'ema{self.fast}']} vs {snap[f'ema{self.slow}']}); "
                f"trend {'bullish' if score > 0 else 'bearish'}.")
