"""Vectorized technical indicators (pure functions over pandas objects).

All functions are side-effect free and return new Series/DataFrames aligned to
the input index, which keeps strategies and backtests easy to reason about.
"""
from __future__ import annotations

from typing import Tuple

import numpy as np
import pandas as pd


def sma(series: pd.Series, period: int) -> pd.Series:
    """Simple moving average."""
    return series.rolling(window=period, min_periods=period).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    """Exponential moving average."""
    return series.ewm(span=period, adjust=False, min_periods=period).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Relative Strength Index (Wilder's smoothing), range 0-100."""
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out = 100 - (100 / (1 + rs))
    # When there are no losses RSI is 100; when no gains it is 0.
    out = out.where(avg_loss != 0, 100.0)
    out = out.where(avg_gain != 0, out.where(avg_loss == 0, 0.0))
    return out


def macd(series: pd.Series, fast: int = 12, slow: int = 26,
         signal: int = 9) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """MACD line, signal line, and histogram."""
    macd_line = ema(series, fast) - ema(series, slow)
    signal_line = macd_line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def bollinger(series: pd.Series, period: int = 20,
              num_std: float = 2.0) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """Bollinger Bands: (middle, upper, lower)."""
    middle = sma(series, period)
    std = series.rolling(window=period, min_periods=period).std(ddof=0)
    upper = middle + num_std * std
    lower = middle - num_std * std
    return middle, upper, lower


def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    prev_close = close.shift(1)
    ranges = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1)
    return ranges.max(axis=1)


def atr(high: pd.Series, low: pd.Series, close: pd.Series,
        period: int = 14) -> pd.Series:
    """Average True Range (Wilder's smoothing)."""
    tr = true_range(high, low, close)
    return tr.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()


def supertrend(df: pd.DataFrame, period: int = 10,
               multiplier: float = 3.0) -> Tuple[pd.Series, pd.Series]:
    """Supertrend line and direction (+1 uptrend, -1 downtrend)."""
    high, low, close = df["high"], df["low"], df["close"]
    hl2 = (high + low) / 2.0
    atr_val = atr(high, low, close, period)
    upper_basic = (hl2 + multiplier * atr_val).to_numpy(dtype=float)
    lower_basic = (hl2 - multiplier * atr_val).to_numpy(dtype=float)
    close_arr = close.to_numpy(dtype=float)

    n = len(df)
    upper = upper_basic.copy()
    lower = lower_basic.copy()
    st = np.full(n, np.nan, dtype=float)
    direction = np.full(n, np.nan, dtype=float)

    for i in range(1, n):
        if close_arr[i - 1] <= upper[i - 1]:
            if not np.isnan(upper[i - 1]) and not np.isnan(upper_basic[i]):
                upper[i] = min(upper_basic[i], upper[i - 1])
        if close_arr[i - 1] >= lower[i - 1]:
            if not np.isnan(lower[i - 1]) and not np.isnan(lower_basic[i]):
                lower[i] = max(lower_basic[i], lower[i - 1])

        prev_dir = direction[i - 1]
        if np.isnan(prev_dir):
            prev_dir = 1.0
        if close_arr[i] > upper[i - 1]:
            direction[i] = 1.0
        elif close_arr[i] < lower[i - 1]:
            direction[i] = -1.0
        else:
            direction[i] = prev_dir
        st[i] = lower[i] if direction[i] == 1.0 else upper[i]

    return pd.Series(st, index=df.index), pd.Series(direction, index=df.index)


def vwap(df: pd.DataFrame) -> pd.Series:
    """Volume-Weighted Average Price (resets each trading day on intraday bars)."""
    typical = (df["high"] + df["low"] + df["close"]) / 3.0
    vol = df["volume"].astype(float)
    tpv = typical * vol
    is_intraday = (
        len(df) > 1
        and isinstance(df.index, pd.DatetimeIndex)
        and df.index.normalize().duplicated().any()
    )
    if is_intraday:
        day = df.index.normalize()
        cum_vol = vol.groupby(day).cumsum().replace(0.0, np.nan)
        return tpv.groupby(day).cumsum() / cum_vol
    roll_vol = vol.rolling(20, min_periods=1).sum().replace(0.0, np.nan)
    return tpv.rolling(20, min_periods=1).sum() / roll_vol


def adx(high: pd.Series, low: pd.Series, close: pd.Series,
        period: int = 14) -> pd.Series:
    """Average Directional Index (Wilder's smoothing), range 0-100."""
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)

    atr_val = atr(high, low, close, period).replace(0.0, np.nan)
    plus_di = 100.0 * plus_dm.ewm(alpha=1 / period, min_periods=period, adjust=False).mean() / atr_val
    minus_di = 100.0 * minus_dm.ewm(alpha=1 / period, min_periods=period, adjust=False).mean() / atr_val
    di_sum = (plus_di + minus_di).replace(0.0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / di_sum
    return dx.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()


def volume_ratio(volume: pd.Series, period: int = 20) -> pd.Series:
    """Current bar volume relative to its rolling mean (e.g. 1.5 = +50% surge)."""
    avg = volume.astype(float).rolling(window=period, min_periods=max(5, period // 4)).mean()
    return volume.astype(float) / avg.replace(0.0, np.nan)


def roc(series: pd.Series, period: int = 20) -> pd.Series:
    """Rate of change (%) over ``period`` bars."""
    return series.pct_change(periods=period) * 100.0
