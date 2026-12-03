"""Abstract market-data provider interface + factory.

The rest of the bot only depends on this interface, so swapping the free
yfinance source for a realtime broker feed (Angel One) later is a one-line
config change with no code rewrites.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, List, Optional

import pandas as pd

# Canonical OHLCV column names used everywhere downstream.
OHLCV = ["open", "high", "low", "close", "volume"]


class DataProvider(ABC):
    """Return historical OHLCV bars and latest prices for NSE symbols."""

    #: Safe lookback caps strictly within Yahoo Finance's intraday limits.
    INTRADAY_MAX_DAYS: Dict[str, int] = {
        "1m": 7,
        "5m": 55,
        "15m": 55,
        "30m": 55,
        "1h": 700,
    }

    @abstractmethod
    def get_history(self, symbol: str, interval: Optional[str] = None,
                    lookback_days: Optional[int] = None) -> pd.DataFrame:
        """Return a DataFrame indexed by datetime with columns in :data:`OHLCV`."""

    def get_history_multi(self, symbols: List[str], interval: Optional[str] = None,
                          lookback_days: Optional[int] = None,
                          progress_cb=None) -> Dict[str, pd.DataFrame]:
        """Fetch history for many symbols; failures are skipped, not fatal."""
        out: Dict[str, pd.DataFrame] = {}
        total = len(symbols)
        for idx, sym in enumerate(symbols, 1):
            try:
                df = self.get_history(sym, interval, lookback_days)
                if df is not None and not df.empty:
                    out[sym] = df
            except Exception:
                pass
            if progress_cb:
                progress_cb(idx, total)
        return out


def get_provider(config) -> DataProvider:
    """Build the configured market-data provider."""
    name = (config.data.provider or "yfinance").lower()
    if name == "yfinance":
        from .yfinance_provider import YFinanceProvider
        return YFinanceProvider(
            interval=config.data.interval,
            lookback_days=config.data.lookback_days,
            cache_ttl_minutes=config.data.cache_ttl_minutes,
        )
    raise ValueError(f"Unknown data provider: {config.data.provider!r}")
