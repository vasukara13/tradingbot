"""Strategy registry: build strategies by name (used by config + dashboard)."""
from __future__ import annotations

from typing import Any, Dict, List

from .base import Strategy
from .ma_crossover import MACrossoverStrategy
from .rsi import RSIStrategy
from .macd import MACDStrategy
from .bollinger import BollingerStrategy
from .supertrend import SupertrendStrategy
from .momentum import MomentumStrategy
from .vwap import VWAPStrategy
from .ensemble import EnsembleStrategy
from .swing import SwingStrategy
from .intraday import IntradayStrategy

_REGISTRY = {
    "swing": SwingStrategy,
    "intraday": IntradayStrategy,
    "ensemble": EnsembleStrategy,
    "ma_crossover": MACrossoverStrategy,
    "rsi": RSIStrategy,
    "macd": MACDStrategy,
    "bollinger": BollingerStrategy,
    "supertrend": SupertrendStrategy,
    "momentum": MomentumStrategy,
    "vwap": VWAPStrategy,
}


def available_strategies() -> List[str]:
    return list(_REGISTRY.keys())


def get_strategy(name: str, params: Dict[str, Any] = None) -> Strategy:
    key = (name or "ensemble").lower()
    if key not in _REGISTRY:
        raise ValueError(
            f"Unknown strategy {name!r}. Available: {available_strategies()}")
    return _REGISTRY[key](**(params or {}))
