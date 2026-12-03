"""Shared pytest fixtures: synthetic OHLCV data and an offline data provider.

Using synthetic data keeps the test suite fast and network-independent.
"""
import numpy as np
import pandas as pd
import pytest

from src.config import Config
from src.data.provider import DataProvider


def make_ohlcv(n: int = 300, trend: float = 0.0008, noise: float = 0.01,
               start: float = 100.0, seed: int = 0) -> pd.DataFrame:
    """Generate a deterministic OHLCV frame with a configurable drift."""
    rng = np.random.default_rng(seed)
    rets = trend + noise * rng.standard_normal(n)
    close = start * np.exp(np.cumsum(rets))
    close = pd.Series(close)
    open_ = close.shift(1).fillna(start)
    high = np.maximum(open_, close) * (1 + abs(noise) * 0.3)
    low = np.minimum(open_, close) * (1 - abs(noise) * 0.3)
    volume = rng.integers(1_000, 1_000_000, size=n)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=n)
    return pd.DataFrame(
        {"open": open_.values, "high": high.values, "low": low.values,
         "close": close.values, "volume": volume},
        index=idx,
    )


class FakeProvider(DataProvider):
    """Offline provider returning pre-built synthetic frames."""

    def __init__(self, data: dict):
        self._data = data
        self.interval = "1d"
        self.lookback_days = 730

    def get_history(self, symbol, interval=None, lookback_days=None):
        return self._data.get(symbol, pd.DataFrame()).copy()


@pytest.fixture
def trending_df():
    return make_ohlcv(n=320, trend=0.002, noise=0.008, seed=1)


@pytest.fixture
def synthetic_data():
    return {
        "UP1.NS": make_ohlcv(n=320, trend=0.003, noise=0.008, seed=2),
        "UP2.NS": make_ohlcv(n=320, trend=0.002, noise=0.010, seed=3),
        "DOWN1.NS": make_ohlcv(n=320, trend=-0.003, noise=0.008, seed=4),
    }


@pytest.fixture
def fake_provider(synthetic_data):
    return FakeProvider(synthetic_data)


@pytest.fixture
def base_config():
    cfg = Config()
    cfg.capital = 100000.0
    cfg.universe.custom = ["UP1.NS", "UP2.NS", "DOWN1.NS"]
    cfg.universe.segments = []
    cfg.universe.max_symbols = 10
    return cfg
