"""Free market-data provider backed by Yahoo Finance (``yfinance``).

No account or API key required, so you can start scanning, simulating, and
backtesting immediately. Uses batched multi-ticker downloads + on-disk cache so
scanning hundreds or all NSE equities stays fast.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Dict, List, Optional

import pandas as pd

from . import cache
from .provider import OHLCV, DataProvider
from ..utils.logging import get_logger
from ..utils.market_calendar import now_ist

log = get_logger("data.yfinance")

_BATCH_SIZE = 80


def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Flatten/rename yfinance output to canonical lowercase IST OHLCV."""
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=OHLCV)

    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = df.columns.get_level_values(0)

    df = df.rename(columns={c: str(c).lower() for c in df.columns})
    df = df.rename(columns={"adj close": "adj_close"})

    keep = [c for c in OHLCV if c in df.columns]
    if len(keep) < len(OHLCV):
        return pd.DataFrame(columns=OHLCV)
    df = df[keep].copy()
    df = df.apply(pd.to_numeric, errors="coerce").dropna(how="any")
    if df.empty:
        return df

    idx = pd.to_datetime(df.index)
    # Normalize all timestamps to IST tz-naive so intraday and daily frames align cleanly.
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_convert("Asia/Kolkata").tz_localize(None)
    df.index = idx
    df = df[df["close"] > 0]
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df


def _silence_yfinance(fn):
    """Run ``fn`` while suppressing noisy per-ticker 404/delisted stderr logs."""
    yf_log = logging.getLogger("yfinance")
    prev = yf_log.level
    yf_log.setLevel(logging.CRITICAL)
    try:
        return fn()
    finally:
        yf_log.setLevel(prev)


class YFinanceProvider(DataProvider):
    def __init__(self, interval: str = "1d", lookback_days: int = 730,
                 cache_ttl_minutes: float = 30):
        self.interval = interval
        self.lookback_days = lookback_days
        self.cache_ttl_minutes = cache_ttl_minutes
        import yfinance as yf  # noqa: F401
        self._yf = yf

    def _effective_days(self, interval: str, lookback_days: int) -> int:
        max_days = self.INTRADAY_MAX_DAYS.get(interval)
        return min(lookback_days, max_days) if max_days else lookback_days

    def _start_date(self, interval: str, days: int) -> str:
        # Intraday limits are strict on Yahoo; only pad daily/weekly requests.
        pad = 0 if interval in self.INTRADAY_MAX_DAYS else 5
        return (now_ist() - timedelta(days=days + pad)).strftime("%Y-%m-%d")

    def get_history(self, symbol: str, interval: Optional[str] = None,
                    lookback_days: Optional[int] = None) -> pd.DataFrame:
        interval = interval or self.interval
        days = self._effective_days(interval, lookback_days or self.lookback_days)
        key = f"{symbol}_{interval}_{days}_adj"
        cached = cache.load(key, self.cache_ttl_minutes)
        if cached is not None:
            return cached

        start_str = self._start_date(interval, days)
        try:
            raw = _silence_yfinance(lambda: self._yf.download(
                symbol, start=start_str, interval=interval,
                auto_adjust=True, progress=False, threads=False,
            ))
        except Exception as exc:
            log.warning("history fetch failed for %s: %s", symbol, exc)
            return pd.DataFrame(columns=OHLCV)

        df = _normalize(raw)
        if not df.empty:
            cache.save(key, df)
        return df

    def get_history_multi(self, symbols: List[str], interval: Optional[str] = None,
                          lookback_days: Optional[int] = None,
                          progress_cb=None) -> Dict[str, pd.DataFrame]:
        """Fast batched multi-ticker fetch using cache + threaded chunk downloads."""
        interval = interval or self.interval
        days = self._effective_days(interval, lookback_days or self.lookback_days)
        out: Dict[str, pd.DataFrame] = {}
        missing: List[str] = []

        for sym in symbols:
            cached = cache.load(f"{sym}_{interval}_{days}_adj", self.cache_ttl_minutes)
            if cached is not None and not cached.empty:
                out[sym] = cached
            else:
                missing.append(sym)

        total = len(symbols)
        done = len(out)
        if progress_cb and total:
            progress_cb(done, total)

        if not missing:
            return out

        start_str = self._start_date(interval, days)
        for i in range(0, len(missing), _BATCH_SIZE):
            chunk = missing[i:i + _BATCH_SIZE]
            if len(chunk) == 1:
                df = self.get_history(chunk[0], interval, days)
                if not df.empty:
                    out[chunk[0]] = df
            else:
                try:
                    raw = _silence_yfinance(lambda c=chunk: self._yf.download(
                        c, start=start_str, interval=interval,
                        group_by="ticker", auto_adjust=True,
                        progress=False, threads=True,
                    ))
                except Exception as exc:
                    log.warning("batch download failed (%d syms): %s", len(chunk), exc)
                    raw = None

                if raw is not None and not raw.empty:
                    is_multi = isinstance(raw.columns, pd.MultiIndex)
                    top_level = set(raw.columns.get_level_values(0)) if is_multi else set()
                    for sym in chunk:
                        sub = raw[sym] if (is_multi and sym in top_level) else None
                        if sub is None:
                            continue
                        df = _normalize(sub)
                        if not df.empty:
                            cache.save(f"{sym}_{interval}_{days}_adj", df)
                            out[sym] = df

            done += len(chunk)
            if progress_cb and total:
                progress_cb(min(done, total), total)

        return out
