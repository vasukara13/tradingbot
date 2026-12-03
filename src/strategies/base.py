"""Strategy base class.

Every strategy produces a continuous conviction ``score`` in [-1, 1] for each
bar (sign = direction, magnitude = confidence). A shared, stateful converter
turns scores into target positions with a neutral hysteresis band to avoid
churn. Because everything reduces to a score, strategies compose trivially into
an :class:`~src.strategies.ensemble.EnsembleStrategy`.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict

import numpy as np
import pandas as pd


class Action(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class SignalResult:
    action: Action
    score: float             # -1..1 conviction at the latest bar
    confidence: float        # 0..1 (abs of score)
    current_position: int    # -1 / 0 / 1 target exposure at latest bar
    price: float             # latest close
    rationale: str
    indicators: Dict[str, float] = field(default_factory=dict)


def positions_from_score(score: pd.Series, upper: float = 0.2,
                         lower: float = -0.2, long_only: bool = True) -> pd.Series:
    """Convert a conviction score into stateful target positions.

    Long entry when score rises above ``upper``; exit (and short, if allowed)
    when it falls below ``lower``; otherwise hold the previous state. The gap
    between ``lower`` and ``upper`` is a neutral band that reduces whipsaw.
    """
    vals = score.to_numpy(dtype=float)
    out = np.zeros(len(vals), dtype=float)
    state = 0.0
    for i, s in enumerate(vals):
        if not np.isnan(s):
            if s >= upper:
                state = 1.0
            elif s <= lower:
                state = -1.0 if not long_only else 0.0
        out[i] = state
    return pd.Series(out, index=score.index)


class Strategy(ABC):
    name: str = "base"

    def __init__(self, long_only: bool = True, entry_threshold: float = 0.2,
                 exit_threshold: float = -0.2, **params):
        self.long_only = long_only
        self.entry_threshold = entry_threshold
        self.exit_threshold = exit_threshold
        self.params = params

    @abstractmethod
    def score(self, df: pd.DataFrame) -> pd.Series:
        """Return a conviction score in [-1, 1] aligned to ``df.index``."""

    def generate_positions(self, df: pd.DataFrame) -> pd.Series:
        """Target position series in {-1, 0, 1}."""
        return positions_from_score(
            self.score(df).clip(-1, 1),
            upper=self.entry_threshold,
            lower=self.exit_threshold,
            long_only=self.long_only,
        )

    def indicator_snapshot(self, df: pd.DataFrame) -> Dict[str, float]:
        """Optional: key indicator values at the latest bar (for display)."""
        return {}

    def latest(self, df: pd.DataFrame) -> SignalResult:
        """Actionable signal for the most recent bar (used by advisory mode)."""
        if df is None or len(df) < 2:
            return SignalResult(Action.HOLD, 0.0, 0.0, 0, float("nan"),
                                f"{self.name}: insufficient data")
        score = self.score(df).clip(-1, 1)
        positions = positions_from_score(
            score, self.entry_threshold, self.exit_threshold, self.long_only)
        cur = int(positions.iloc[-1])
        prev = int(positions.iloc[-2])
        s_last = float(score.iloc[-1]) if not np.isnan(score.iloc[-1]) else 0.0

        if cur > prev:
            action = Action.BUY
        elif cur < prev:
            action = Action.SELL
        else:
            action = Action.HOLD

        price = float(df["close"].iloc[-1])
        rationale = self._rationale(df, action, s_last, cur)
        return SignalResult(
            action=action,
            score=round(s_last, 3),
            confidence=round(abs(s_last), 3),
            current_position=cur,
            price=price,
            rationale=rationale,
            indicators=self.indicator_snapshot(df),
        )

    def _rationale(self, df: pd.DataFrame, action: Action, score: float,
                   position: int) -> str:
        return f"{self.name}: score={score:+.2f}, target position={position}"
