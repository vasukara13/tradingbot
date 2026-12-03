"""Swing trading strategy for NSE equities (daily bars, multi-day holds).

Combines EMA trend alignment + 200-SMA regime filter, Supertrend, MACD momentum,
healthy RSI zone (avoids chasing overbought spikes), ADX trend strength, and
relative volume confirmation.
"""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

from .base import Strategy
from ..indicators import indicators as ind


class SwingStrategy(Strategy):
    name = "swing"

    def __init__(self, fast: int = 20, slow: int = 50, regime: int = 200,
                 entry_threshold: float = 0.22, exit_threshold: float = -0.15,
                 **kwargs):
        kwargs.pop("entry_threshold", None)
        kwargs.pop("exit_threshold", None)
        super().__init__(entry_threshold=entry_threshold,
                         exit_threshold=exit_threshold, **kwargs)
        self.fast = fast
        self.slow = slow
        self.regime = regime

    def score(self, df: pd.DataFrame) -> pd.Series:
        close = df["close"]
        ema_fast = ind.ema(close, self.fast)
        ema_slow = ind.ema(close, self.slow)
        trend_gap = (ema_fast - ema_slow) / ema_slow.replace(0, np.nan)
        trend_s = np.tanh(18.0 * trend_gap).fillna(0.0)

        _, st_dir = ind.supertrend(df, period=10, multiplier=2.5)
        st_s = st_dir.fillna(0.0)

        _, _, hist = ind.macd(close, 12, 26, 9)
        vol_std = close.rolling(20, min_periods=5).std(ddof=0).replace(0, np.nan)
        macd_s = np.tanh(1.5 * hist / vol_std).fillna(0.0)

        # Healthy momentum/pullback RSI: strong in 45-68, tapers past 72 (avoid blowoffs).
        rsi_val = ind.rsi(close, 14)
        rsi_s = ((rsi_val - 42.0) / 18.0).clip(-1.0, 1.0)
        rsi_s = rsi_s.where(rsi_val <= 70.0, (82.0 - rsi_val) / 12.0).clip(-1.0, 1.0).fillna(0.0)
        rsi_s = rsi_s.where(trend_s > -0.1, np.minimum(rsi_s, 0.0))

        raw = 0.30 * trend_s + 0.20 * st_s + 0.30 * macd_s + 0.20 * rsi_s

        # ADX trend-strength modifier: dampen choppy sideways markets (ADX < 20).
        adx_val = ind.adx(df["high"], df["low"], close, 14).fillna(22.0)
        adx_mult = np.where(adx_val >= 20.0, np.minimum(1.15, 0.95 + (adx_val - 20.0) / 100.0),
                            np.maximum(0.65, adx_val / 20.0))

        # Volume confirmation: recent 3-bar peak (handles incomplete live midday bar).
        vr = ind.volume_ratio(df["volume"], 20).rolling(3, min_periods=1).max().fillna(1.0)
        vol_mult = np.clip(0.85 + 0.15 * vr, 0.80, 1.15)

        out = pd.Series(raw.to_numpy(dtype=float) * adx_mult * vol_mult,
                        index=df.index).clip(-1.0, 1.0)

        # Regime filter: never emit bullish conviction below 200-SMA.
        sma_long = ind.sma(close, self.regime)
        below_regime = sma_long.notna() & (close < sma_long)
        result = out.where(~below_regime, np.minimum(out, 0.0))

        # Cache last-bar snapshot so latest() avoids recomputing all indicators 3x.
        if len(df):
            vr_s = ind.volume_ratio(df["volume"], 20)
            vr_last = float(vr_s.iloc[-1])
            if len(vr_s) >= 2 and (not np.isfinite(vr_last) or vr_last < 0.35):
                prev_vr = float(vr_s.iloc[-2])
                if np.isfinite(prev_vr):
                    vr_last = prev_vr
            self._last_key = (len(df), df.index[-1], float(close.iloc[-1]))
            self._last_snap = {
                "ema20": round(float(ema_fast.iloc[-1]), 2) if np.isfinite(ema_fast.iloc[-1]) else float("nan"),
                "ema50": round(float(ema_slow.iloc[-1]), 2) if np.isfinite(ema_slow.iloc[-1]) else float("nan"),
                "rsi": round(float(rsi_val.iloc[-1]), 1) if np.isfinite(rsi_val.iloc[-1]) else float("nan"),
                "adx": round(float(adx_val.iloc[-1]), 1) if np.isfinite(adx_val.iloc[-1]) else float("nan"),
                "vol_ratio": round(vr_last, 2) if np.isfinite(vr_last) else 1.0,
                "supertrend": int(st_dir.iloc[-1]) if np.isfinite(st_dir.iloc[-1]) else 0,
            }
        return result

    def indicator_snapshot(self, df: pd.DataFrame) -> Dict[str, float]:
        key = (len(df), df.index[-1], float(df["close"].iloc[-1])) if len(df) else None
        if key is not None and getattr(self, "_last_key", None) == key and hasattr(self, "_last_snap"):
            return dict(self._last_snap)
        close = df["close"]
        e_fast = float(ind.ema(close, self.fast).iloc[-1])
        e_slow = float(ind.ema(close, self.slow).iloc[-1])
        rsi_v = float(ind.rsi(close, 14).iloc[-1])
        adx_v = float(ind.adx(df["high"], df["low"], close, 14).iloc[-1])
        vr_s = ind.volume_ratio(df["volume"], 20)
        vr = float(vr_s.iloc[-1]) if len(vr_s) else 1.0
        if len(vr_s) >= 2 and (not np.isfinite(vr) or vr < 0.35):
            prev_vr = float(vr_s.iloc[-2])
            if np.isfinite(prev_vr):
                vr = prev_vr
        _, st_dir = ind.supertrend(df, period=10, multiplier=2.5)
        return {
            "ema20": round(e_fast, 2) if np.isfinite(e_fast) else float("nan"),
            "ema50": round(e_slow, 2) if np.isfinite(e_slow) else float("nan"),
            "rsi": round(rsi_v, 1) if np.isfinite(rsi_v) else float("nan"),
            "adx": round(adx_v, 1) if np.isfinite(adx_v) else float("nan"),
            "vol_ratio": round(vr, 2) if np.isfinite(vr) else 1.0,
            "supertrend": int(st_dir.iloc[-1]) if np.isfinite(st_dir.iloc[-1]) else 0,
        }

    def _rationale(self, df, action, score, position) -> str:
        s = self.indicator_snapshot(df)
        trend = "EMA20 > EMA50" if s["ema20"] > s["ema50"] else "EMA20 < EMA50"
        st_txt = "Supertrend UP" if s["supertrend"] == 1 else "Supertrend DOWN"
        return (f"Swing: {trend}, {st_txt} | ADX {s['adx']} | "
                f"RSI {s['rsi']} | Vol {s['vol_ratio']:.1f}x avg")
