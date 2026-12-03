"""Tests for technical indicators."""
import numpy as np
import pandas as pd

from src.indicators import indicators as ind


def test_sma_matches_manual():
    s = pd.Series([1, 2, 3, 4, 5], dtype=float)
    result = ind.sma(s, 3)
    assert np.isnan(result.iloc[1])
    assert result.iloc[2] == 2.0  # (1+2+3)/3
    assert result.iloc[4] == 4.0  # (3+4+5)/3


def test_ema_is_finite_after_warmup():
    s = pd.Series(np.arange(1, 51), dtype=float)
    e = ind.ema(s, 10)
    assert np.isnan(e.iloc[0])
    assert np.isfinite(e.iloc[-1])
    # EMA should trail an increasing series.
    assert e.iloc[-1] < s.iloc[-1]


def test_rsi_bounds_and_extremes():
    up = pd.Series(np.arange(1, 60), dtype=float)
    down = pd.Series(np.arange(60, 1, -1), dtype=float)
    rsi_up = ind.rsi(up, 14).iloc[-1]
    rsi_down = ind.rsi(down, 14).iloc[-1]
    assert rsi_up == 100.0
    assert rsi_down == 0.0
    r = ind.rsi(pd.Series(np.random.default_rng(0).standard_normal(200).cumsum() + 100), 14)
    valid = r.dropna()
    assert (valid >= 0).all() and (valid <= 100).all()


def test_macd_histogram_identity():
    s = pd.Series(np.random.default_rng(1).standard_normal(200).cumsum() + 100)
    macd_line, signal_line, hist = ind.macd(s)
    diff = (macd_line - signal_line) - hist
    assert np.allclose(diff.dropna(), 0.0, atol=1e-9)


def test_bollinger_ordering():
    s = pd.Series(np.random.default_rng(2).standard_normal(100).cumsum() + 100)
    middle, upper, lower = ind.bollinger(s, 20, 2.0)
    m, u, l = middle.dropna(), upper.dropna(), lower.dropna()
    assert (u >= m).all()
    assert (m >= l).all()


def test_atr_positive():
    from conftest import make_ohlcv
    df = make_ohlcv(120, seed=5)
    a = ind.atr(df["high"], df["low"], df["close"], 14).dropna()
    assert len(a) > 50
    assert (a > 0).all()


def test_supertrend_direction_values():
    from conftest import make_ohlcv
    df = make_ohlcv(200, trend=0.003, seed=6)
    _, direction = ind.supertrend(df, 10, 3.0)
    vals = set(direction.dropna().unique())
    assert len(vals) > 0
    assert vals.issubset({-1.0, 1.0})


def test_vwap_resets_each_intraday_session():
    idx = pd.to_datetime([
        "2026-12-01 09:15", "2026-12-01 09:30",
        "2026-12-02 09:15", "2026-12-02 09:30",
    ])
    df = pd.DataFrame({
        "open": [100.0, 100.0, 500.0, 500.0],
        "high": [100.0, 100.0, 500.0, 500.0],
        "low": [100.0, 100.0, 500.0, 500.0],
        "close": [100.0, 100.0, 500.0, 500.0],
        "volume": [1000.0, 1000.0, 1000.0, 1000.0],
    }, index=idx)
    vw = ind.vwap(df)
    # Day 2 first bar must equal 500.0 (session reset, not dragged down by day 1's 100.0).
    assert vw.iloc[2] == 500.0


def test_adx_and_volume_ratio():
    from conftest import make_ohlcv
    df = make_ohlcv(120, trend=0.005, noise=0.005, seed=7)
    a = ind.adx(df["high"], df["low"], df["close"], 14).dropna()
    assert (a >= 0).all() and (a <= 100).all()
    assert a.iloc[-1] > 20.0

    vol = pd.Series([100.0] * 25 + [300.0])
    vr = ind.volume_ratio(vol, 20)
    assert vr.iloc[-1] > 2.5
