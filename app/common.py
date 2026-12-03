"""Shared helpers for the Streamlit dashboard: config state, builders, charts."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from src.config import Config, load_config  # noqa: E402
from src.data.universe import get_universe, normalize_symbol  # noqa: E402
from src.indicators import indicators as ind  # noqa: E402

DISCLAIMER = (
    "**Educational & advisory tool — not SEBI-registered investment advice.** "
    "This bot scans market data and suggests trade setups with estimated P&L; "
    "it **never places real orders** automatically. Markets carry real financial "
    "risk and no profit is guaranteed. Verify every level and size responsibly."
)


def get_config() -> Config:
    if "config" not in st.session_state:
        st.session_state["config"] = load_config()
    return st.session_state["config"]


def set_config(cfg: Config) -> None:
    st.session_state["config"] = cfg


def current_symbols(cfg: Config) -> List[str]:
    cap = cfg.universe.max_symbols if cfg.universe.max_symbols and cfg.universe.max_symbols > 0 else None
    return get_universe(cfg.universe.segments, cfg.universe.custom, cap)


def parse_holdings(raw: str) -> Dict[str, dict]:
    """Parse ``RELIANCE:10, INFY:25`` into ``{"RELIANCE.NS": {"qty": 10}}``."""
    holdings: Dict[str, dict] = {}
    for token in (raw or "").replace("\n", ",").split(","):
        token = token.strip()
        if not token:
            continue
        parts = token.split(":")
        sym = normalize_symbol(parts[0])
        if not sym:
            continue
        try:
            qty = max(int(parts[1].strip()), 1) if len(parts) > 1 else 1
        except ValueError:
            qty = 1
        holdings[sym] = {"qty": qty}
    return holdings


def confidence_badge(pct: int) -> str:
    if pct >= 75:
        return f"🟢 {pct}% (High)"
    if pct >= 55:
        return f"🟡 {pct}% (Medium)"
    return f"⚪ {pct}% (Moderate)"


def money(x: float) -> str:
    return f"Rs. {x:,.0f}"


def equity_chart(series: pd.Series, title: str = "Equity curve",
                 name: str = "Portfolio") -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=series.index, y=series.values, mode="lines",
                             name=name, line=dict(width=2)))
    fig.update_layout(title=title, xaxis_title="Date",
                      yaxis_title="Equity (INR)", height=400,
                      margin=dict(l=10, r=10, t=40, b=10))
    return fig


def multi_equity_chart(curves: dict, title: str = "Strategy comparison") -> go.Figure:
    fig = go.Figure()
    for label, series in curves.items():
        if series is not None and len(series):
            fig.add_trace(go.Scatter(x=series.index, y=series.values,
                                     mode="lines", name=label))
    fig.update_layout(title=title, xaxis_title="Date",
                      yaxis_title="Equity (INR)", height=440,
                      margin=dict(l=10, r=10, t=40, b=10))
    return fig


def trade_chart(df: pd.DataFrame, rec) -> go.Figure:
    """Candlestick chart with Entry, Stop-Loss, Target, and VWAP/EMA overlays."""
    view = df.tail(90)
    fig = go.Figure()
    fig.add_trace(go.Candlestick(
        x=view.index, open=view["open"], high=view["high"],
        low=view["low"], close=view["close"], name=rec.symbol.replace(".NS", ""),
    ))

    if rec.style == "intraday":
        vw = ind.vwap(df).reindex(view.index)
        fig.add_trace(go.Scatter(x=view.index, y=vw, mode="lines",
                                 name="VWAP", line=dict(color="#f59e0b", width=1.6)))
        e9 = ind.ema(df["close"], 9).reindex(view.index)
        fig.add_trace(go.Scatter(x=view.index, y=e9, mode="lines",
                                 name="EMA 9", line=dict(color="#3b82f6", width=1.2)))
    else:
        e20 = ind.ema(df["close"], 20).reindex(view.index)
        e50 = ind.ema(df["close"], 50).reindex(view.index)
        fig.add_trace(go.Scatter(x=view.index, y=e20, mode="lines",
                                 name="EMA 20", line=dict(color="#3b82f6", width=1.4)))
        fig.add_trace(go.Scatter(x=view.index, y=e50, mode="lines",
                                 name="EMA 50", line=dict(color="#f59e0b", width=1.4)))

    if rec.target and rec.target > 0:
        fig.add_hline(y=rec.target, line_dash="dash", line_color="#16a34a",
                      annotation_text=f"Target Rs.{rec.target:,.2f} (+{rec.reward_pct:.1f}%)",
                      annotation_position="top left")
    fig.add_hline(y=rec.price, line_dash="dot", line_color="#2563eb",
                  annotation_text=f"Entry Rs.{rec.price:,.2f}",
                  annotation_position="top right")
    if rec.stop_loss and rec.stop_loss > 0:
        fig.add_hline(y=rec.stop_loss, line_dash="dash", line_color="#dc2626",
                      annotation_text=f"Stop-Loss Rs.{rec.stop_loss:,.2f} (-{rec.risk_pct:.1f}%)",
                      annotation_position="bottom left")

    sym_clean = rec.symbol.replace(".NS", "")
    title = f"{sym_clean} — {rec.company}" if rec.company and rec.company != sym_clean else sym_clean
    fig.update_layout(
        title=f"{title} ({rec.style.upper()} setup)",
        yaxis_title="Price (INR)",
        xaxis_rangeslider_visible=False,
        height=440,
        margin=dict(l=10, r=10, t=42, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig
