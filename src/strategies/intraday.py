"""Intraday momentum + Opening Range Breakout (ORB) + VWAP strategy.

Built for NSE 5m / 15m bars:
- Price vs session-reset VWAP (institutional bias)
- Opening Range Breakout (first 30 mins, 09:15-09:45 IST)
- Fast EMA(9) vs EMA(21) and fast Supertrend(7, 2.0)
- Relative volume surge confirmation + RSI overbought guard
- Drops long bias at/after 15:10 IST so no fresh trades open before close
"""
from __future__ import annotations

from datetime import time
from typing import Dict

import numpy as np
import pandas as pd

from .base import Strategy
from ..indicators import indicators as ind

_NO_NEW_ENTRY_TIME = time(15, 10)
_ORB_END_TIME = time(9, 45)


def _is_intraday_index(index: pd.Index) -> bool:
    return (
        len(index) > 1
        and isinstance(index, pd.DatetimeIndex)
        and index.normalize().duplicated().any()
    )


def _orb_signal(df: pd.DataFrame) -> pd.Series:
    """+1 above session opening-range high, -1 below low, 0 inside."""
    close = df["close"]
    if not _is_intraday_index(df.index):
        # Graceful fallback on daily bars: 5-bar breakout.
        hi = df["high"].rolling(5, min_periods=2).max().shift(1)
        lo = df["low"].rolling(5, min_periods=2).min().shift(1)
        return pd.Series(np.where(close > hi, 1.0, np.where(close < lo, -1.0, 0.0)),
                         index=df.index)

    day = df.index.normalize()
    times = pd.Series(df.index.time, index=df.index)
    in_or = times < _ORB_END_TIME

    or_high = df["high"].where(in_or).groupby(day).transform("max")
    or_low = df["low"].where(in_or).groupby(day).transform("min")
    # If data starts after 09:45 for a day, use that day's first bar high/low.
    first_high = df["high"].groupby(day).transform("first")
    first_low = df["low"].groupby(day).transform("first")
    or_high = or_high.fillna(first_high)
    or_low = or_low.fillna(first_low)

    sig = np.where(close > or_high, 1.0, np.where(close < or_low, -1.0, 0.0))
    # Don't trigger breakout during the opening range itself.
    sig = np.where(in_or, 0.0, sig)
    return pd.Series(sig, index=df.index)


class IntradayStrategy(Strategy):
    name = "intraday"

    def __init__(self, fast: int = 9, slow: int = 21,
                 entry_threshold: float = 0.45, exit_threshold: float = -0.10,
                 **kwargs):
        kwargs.pop("entry_threshold", None)
        kwargs.pop("exit_threshold", None)
        super().__init__(entry_threshold=entry_threshold,
                         exit_threshold=exit_threshold, **kwargs)
        self.fast = fast
        self.slow = slow

    def score(self, df: pd.DataFrame) -> pd.Series:
        close = df["close"]
        vw = ind.vwap(df)
        vwap_rel = (close - vw) / vw.replace(0, np.nan)
        vwap_s = np.tanh(120.0 * vwap_rel).fillna(0.0)

        ema_f = ind.ema(close, self.fast)
        ema_s = ind.ema(close, self.slow)
        ema_gap = (ema_f - ema_s) / ema_s.replace(0, np.nan)
        ema_score = np.tanh(60.0 * ema_gap).fillna(0.0)

        _, st_dir = ind.supertrend(df, period=7, multiplier=2.0)
        st_s = st_dir.fillna(0.0)

        orb_s = _orb_signal(df)

        raw = 0.30 * vwap_s + 0.25 * ema_score + 0.25 * st_s + 0.20 * orb_s

        # Overbought guard: avoid chasing vertical spikes (RSI > 74).
        rsi_v = ind.rsi(close, 14).fillna(50.0)
        raw = raw.where(~((raw > 0) & (rsi_v > 74.0)), raw * 0.4)

        # Recent 2-bar peak volume ratio (handles currently forming 0-vol live bar).
        vr = ind.volume_ratio(df["volume"], 20).rolling(2, min_periods=1).max().fillna(1.0)
        vol_mult = np.clip(0.80 + 0.20 * vr, 0.75, 1.22)
        out = pd.Series(raw.to_numpy(dtype=float) * vol_mult, index=df.index).clip(-1.0, 1.0)

        # Avoid opening fresh intraday entries right before NSE 15:30 square-off.
        if _is_intraday_index(df.index):
            late = pd.Series(df.index.time >= _NO_NEW_ENTRY_TIME, index=df.index)
            out = out.where(~late, np.minimum(out, 0.0))

        # Cache last-bar snapshot so latest() avoids recomputing indicators 3x.
        if len(df):
            vr_s = ind.volume_ratio(df["volume"], 20)
            vr_last = float(vr_s.iloc[-1])
            if len(vr_s) >= 2 and (not np.isfinite(vr_last) or vr_last < 0.35):
                prev_vr = float(vr_s.iloc[-2])
                if np.isfinite(prev_vr):
                    vr_last = prev_vr
            self._last_key = (len(df), df.index[-1], float(close.iloc[-1]))
            self._last_snap = {
                "close": round(float(close.iloc[-1]), 2),
                "vwap": round(float(vw.iloc[-1]), 2) if np.isfinite(vw.iloc[-1]) else float("nan"),
                "ema9": round(float(ema_f.iloc[-1]), 2) if np.isfinite(ema_f.iloc[-1]) else float("nan"),
                "ema21": round(float(ema_s.iloc[-1]), 2) if np.isfinite(ema_s.iloc[-1]) else float("nan"),
                "rsi": round(float(rsi_v.iloc[-1]), 1) if np.isfinite(rsi_v.iloc[-1]) else float("nan"),
                "vol_ratio": round(vr_last, 2) if np.isfinite(vr_last) else 1.0,
                "orb": int(orb_s.iloc[-1]),
            }
        return out

    def indicator_snapshot(self, df: pd.DataFrame) -> Dict[str, float]:
        key = (len(df), df.index[-1], float(df["close"].iloc[-1])) if len(df) else None
        if key is not None and getattr(self, "_last_key", None) == key and hasattr(self, "_last_snap"):
            return dict(self._last_snap)
        close = float(df["close"].iloc[-1])
        vw = float(ind.vwap(df).iloc[-1])
        e9 = float(ind.ema(df["close"], self.fast).iloc[-1])
        e21 = float(ind.ema(df["close"], self.slow).iloc[-1])
        rsi_v = float(ind.rsi(df["close"], 14).iloc[-1])
        vr_s = ind.volume_ratio(df["volume"], 20)
        vr = float(vr_s.iloc[-1]) if len(vr_s) else 1.0
        if len(vr_s) >= 2 and (not np.isfinite(vr) or vr < 0.35):
            prev_vr = float(vr_s.iloc[-2])
            if np.isfinite(prev_vr):
                vr = prev_vr
        orb = float(_orb_signal(df).iloc[-1])
        return {
            "close": round(close, 2),
            "vwap": round(vw, 2) if np.isfinite(vw) else float("nan"),
            "ema9": round(e9, 2) if np.isfinite(e9) else float("nan"),
            "ema21": round(e21, 2) if np.isfinite(e21) else float("nan"),
            "rsi": round(rsi_v, 1) if np.isfinite(rsi_v) else float("nan"),
            "vol_ratio": round(vr, 2) if np.isfinite(vr) else 1.0,
            "orb": int(orb),
        }

    def _rationale(self, df, action, score, position) -> str:
        s = self.indicator_snapshot(df)
        vw_rel = "Above" if s["close"] >= s["vwap"] else "Below"
        orb_txt = " + ORB breakout" if s["orb"] > 0 else (" + ORB breakdown" if s["orb"] < 0 else "")
        ema_txt = "EMA9 > EMA21" if s["ema9"] > s["ema21"] else "EMA9 < EMA21"
        return (f"Intraday: {vw_rel} VWAP Rs.{s['vwap']}{orb_txt} | "
                f"{ema_txt} | RSI {s['rsi']} | Vol {s['vol_ratio']:.1f}x")
