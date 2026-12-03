"""Ensemble strategy: weighted average of sub-strategy conviction scores.

Combining trend (MA, MACD, Supertrend, Momentum) and mean-reversion (RSI,
Bollinger) signals makes the ensemble more selective -- it takes larger
positions only when multiple independent signals agree.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import pandas as pd

from .base import Strategy
from .ma_crossover import MACrossoverStrategy
from .rsi import RSIStrategy
from .macd import MACDStrategy
from .bollinger import BollingerStrategy
from .supertrend import SupertrendStrategy
from .momentum import MomentumStrategy


def _default_members() -> List[Tuple[Strategy, float]]:
    # (strategy, weight) -- trend signals weighted a touch higher.
    return [
        (MACrossoverStrategy(), 1.0),
        (MACDStrategy(), 1.0),
        (SupertrendStrategy(), 1.0),
        (MomentumStrategy(), 1.0),
        (RSIStrategy(), 0.75),
        (BollingerStrategy(), 0.75),
    ]


class EnsembleStrategy(Strategy):
    name = "ensemble"

    def __init__(self, members: Optional[List[Tuple[Strategy, float]]] = None,
                 entry_threshold: float = 0.15, exit_threshold: float = -0.15,
                 **kwargs):
        kwargs.pop("entry_threshold", None)
        kwargs.pop("exit_threshold", None)
        super().__init__(entry_threshold=entry_threshold,
                         exit_threshold=exit_threshold, **kwargs)
        self.members = members or _default_members()
        self._total_weight = sum(w for _, w in self.members) or 1.0

    def score(self, df: pd.DataFrame) -> pd.Series:
        combined = None
        snap: Dict[str, float] = {}
        for strat, weight in self.members:
            raw = strat.score(df).clip(-1, 1)
            last = raw.iloc[-1] if len(raw) else float("nan")
            snap[strat.name] = round(float(last), 2) if pd.notna(last) else float("nan")
            s = raw.fillna(0.0) * weight
            combined = s if combined is None else combined.add(s, fill_value=0.0)
        # Cache last-bar sub-scores so latest() doesn't recompute all 6 strategies 3x.
        self._last_snap = snap
        self._last_key = (len(df), df.index[-1], float(df["close"].iloc[-1])) if len(df) else None
        return (combined / self._total_weight).clip(-1, 1)

    def indicator_snapshot(self, df: pd.DataFrame) -> Dict[str, float]:
        key = (len(df), df.index[-1], float(df["close"].iloc[-1])) if len(df) else None
        if key is not None and getattr(self, "_last_key", None) == key and hasattr(self, "_last_snap"):
            return dict(self._last_snap)
        snap: Dict[str, float] = {}
        for strat, _ in self.members:
            try:
                s = strat.score(df).clip(-1, 1).iloc[-1]
                snap[strat.name] = round(float(s), 2)
            except Exception:
                snap[strat.name] = float("nan")
        return snap

    def _rationale(self, df, action, score, position) -> str:
        snap = self.indicator_snapshot(df)
        agree = ", ".join(f"{k}={v:+.2f}" for k, v in snap.items())
        return f"Ensemble score {score:+.2f} from [{agree}]."
