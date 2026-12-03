"""VWAP trend (best used with intraday interval data)."""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

from .base import Strategy
from ..indicators import indicators as ind


class VWAPStrategy(Strategy):
    name = "vwap"

    def __init__(self, scale: float = 100.0, **kwargs):
        super().__init__(**kwargs)
        self.scale = scale

    def score(self, df: pd.DataFrame) -> pd.Series:
        vw = ind.vwap(df)
        rel = (df["close"] - vw) / vw.replace(0, np.nan)
        return np.tanh(self.scale * rel)

    def indicator_snapshot(self, df: pd.DataFrame) -> Dict[str, float]:
        vw = ind.vwap(df).iloc[-1]
        return {"vwap": round(float(vw), 2) if not np.isnan(vw) else float("nan"),
                "close": round(float(df["close"].iloc[-1]), 2)}

    def _rationale(self, df, action, score, position) -> str:
        snap = self.indicator_snapshot(df)
        rel = "above" if snap["close"] > snap["vwap"] else "below"
        return f"Close {snap['close']} is {rel} VWAP {snap['vwap']}."
