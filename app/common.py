"""Shared helpers, minimalist dark-editorial theme, cards, and charts."""
from __future__ import annotations

import html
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
    "Educational & advisory tool — not SEBI-registered investment advice. "
    "Scans market data and estimates P&L; never places real orders. "
    "Verify every level and trade at your own risk."
)

_THEME_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

:root {
  --bg: #090b10;
  --surface: #10131b;
  --surface-2: #161b26;
  --border: rgba(255, 255, 255, 0.07);
  --border-hi: rgba(16, 185, 129, 0.35);
  --text: #f1f5f9;
  --muted: #8b95a7;
  --emerald: #10b981;
  --rose: #f43f5e;
  --amber: #f59e0b;
}

html, body, [class*="css"] {
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
}

.stApp {
  background:
    radial-gradient(ellipse 75% 35% at 50% -12%, rgba(16, 185, 129, 0.09), transparent 70%),
    var(--bg);
}

.block-container {
  padding-top: 2.2rem !important;
  padding-bottom: 3rem !important;
  max-width: 1280px !important;
}

/* Hide noisy default Streamlit chrome & sidebar */
#MainMenu, footer, [data-testid="stDeployButton"],
section[data-testid="stSidebar"], [data-testid="collapsedControl"] {
  display: none !important;
}
header[data-testid="stHeader"] { background: transparent !important; height: 0 !important; }

/* Keyframe animations */
@keyframes fadeUp {
  from { opacity: 0; transform: translateY(10px); }
  to   { opacity: 1; transform: translateY(0); }
}
@keyframes pulseRing {
  0%   { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.65); }
  70%  { box-shadow: 0 0 0 7px rgba(16, 185, 129, 0); }
  100% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0); }
}
@keyframes barGrow {
  from { transform: scaleX(0); }
  to   { transform: scaleX(1); }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; }
}

/* Top glassmorphic navbar */
.nav-brand {
  display: inline-flex; align-items: center; gap: 0.55rem;
  font-weight: 600; font-size: 0.98rem; letter-spacing: -0.02em;
  color: var(--text); padding: 0.35rem 0;
}
.nav-brand-dot {
  width: 26px; height: 26px; border-radius: 8px;
  display: inline-flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, rgba(16,185,129,0.22), rgba(5,150,105,0.08));
  border: 1px solid rgba(16,185,129,0.35);
}
[data-testid="stPageLink-NavLink"] {
  background: transparent !important;
  border: 1px solid transparent !important;
  border-radius: 9px !important;
  padding: 0.38rem 0.85rem !important;
  color: var(--muted) !important;
  font-size: 0.84rem !important;
  font-weight: 500 !important;
  transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1) !important;
  justify-content: center !important;
}
[data-testid="stPageLink-NavLink"]:hover {
  background: rgba(255, 255, 255, 0.05) !important;
  color: var(--text) !important;
  transform: translateY(-1px);
}
[data-testid="stPageLink-NavLink"][aria-current="page"] {
  background: rgba(16, 185, 129, 0.14) !important;
  border-color: rgba(16, 185, 129, 0.32) !important;
  color: #6ee7b7 !important;
}
.nav-divider {
  height: 1px; background: var(--border);
  margin: 0.45rem 0 1.35rem 0;
}

/* Typography */
h1, h2, h3 {
  letter-spacing: -0.025em !important;
  font-weight: 600 !important;
  color: var(--text) !important;
}
h1 { font-size: 1.95rem !important; margin-bottom: 0.15rem !important; }
h2, h3 { font-size: 1.05rem !important; color: #cbd5e1 !important; margin-top: 1.2rem !important; }

/* Subtle hairline containers */
[data-testid="stVerticalBlockBorderWrapper"] {
  background: var(--surface) !important;
  border: 1px solid var(--border) !important;
  border-radius: 14px !important;
  padding: 0.25rem !important;
}

/* Metric tiles */
[data-testid="stMetric"] {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 0.9rem 1.05rem;
  animation: fadeUp 0.4s cubic-bezier(0.16, 1, 0.3, 1) both;
  transition: border-color 0.2s ease, transform 0.2s cubic-bezier(0.16, 1, 0.3, 1);
}
[data-testid="stMetric"]:hover {
  border-color: rgba(255, 255, 255, 0.15);
  transform: translateY(-2px);
}
[data-testid="stMetricLabel"] {
  color: var(--muted) !important;
  font-size: 0.76rem !important;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
[data-testid="stMetricValue"] {
  font-family: 'JetBrains Mono', monospace !important;
  font-size: 1.4rem !important;
  font-weight: 600 !important;
  font-variant-numeric: tabular-nums;
}

/* Primary button */
button[kind="primary"] {
  background: linear-gradient(135deg, #10b981, #059669) !important;
  color: #03150e !important;
  font-weight: 600 !important;
  border: none !important;
  border-radius: 10px !important;
  letter-spacing: -0.01em;
  transition: transform 0.12s ease, filter 0.15s ease;
}
button[kind="primary"]:hover { filter: brightness(1.08); transform: translateY(-1px); }

/* Inputs & dataframes */
div[data-baseweb="select"] > div,
div[data-baseweb="input"] > div {
  background-color: var(--surface-2) !important;
  border-color: var(--border) !important;
  border-radius: 9px !important;
}
[data-testid="stDataFrame"] {
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
}

/* Custom editorial components */
.nse-header {
  display: flex; align-items: center; justify-content: space-between;
  gap: 1rem; margin-bottom: 1.15rem; flex-wrap: wrap;
}
.nse-title {
  font-size: 1.85rem; font-weight: 600; letter-spacing: -0.03em;
  color: var(--text); margin: 0; line-height: 1.15;
}
.nse-sub { color: var(--muted); font-size: 0.9rem; margin-top: 0.25rem; }
.nse-pill {
  display: inline-flex; align-items: center; gap: 0.45rem;
  padding: 0.38rem 0.85rem; border-radius: 999px;
  font-size: 0.78rem; font-weight: 500;
  font-family: 'JetBrains Mono', monospace;
  background: var(--surface); border: 1px solid var(--border);
  color: var(--muted);
}
.nse-pill.open { border-color: rgba(16,185,129,0.35); color: #6ee7b7; }
.nse-dot { width: 7px; height: 7px; border-radius: 50%; background: #64748b; }
.nse-pill.open .nse-dot {
  background: #10b981;
  animation: pulseRing 2.2s infinite;
}

.pick-card {
  background: linear-gradient(180deg, #121621 0%, #0e1119 100%);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 1.15rem 1.2rem;
  transition: border-color 0.22s ease, transform 0.22s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.22s ease;
  animation: fadeUp 0.45s cubic-bezier(0.16, 1, 0.3, 1) both;
  height: 100%;
}
.pick-card:hover {
  border-color: var(--border-hi);
  transform: translateY(-3px);
  box-shadow: 0 12px 28px -12px rgba(16, 185, 129, 0.22);
}
.pick-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 0.5rem; }
.pick-sym { font-size: 1.18rem; font-weight: 600; letter-spacing: -0.02em; color: var(--text); }
.pick-new {
  font-size: 0.65rem; font-weight: 600; text-transform: uppercase;
  padding: 0.12rem 0.42rem; border-radius: 5px; margin-left: 0.4rem;
  background: rgba(16,185,129,0.16); color: #34d399; vertical-align: middle;
}
.pick-meta {
  color: var(--muted); font-size: 0.76rem; margin-top: 0.15rem;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.pick-conf {
  font-family: 'JetBrains Mono', monospace; font-size: 0.76rem; font-weight: 600;
  padding: 0.22rem 0.55rem; border-radius: 999px; white-space: nowrap;
}
.conf-hi { background: rgba(16,185,129,0.14); color: #34d399; border: 1px solid rgba(16,185,129,0.28); }
.conf-md { background: rgba(245,158,11,0.14); color: #fbbf24; border: 1px solid rgba(245,158,11,0.28); }
.conf-lo { background: rgba(148,163,184,0.12); color: #cbd5e1; border: 1px solid var(--border); }

.pick-hero {
  display: flex; justify-content: space-between; align-items: baseline;
  margin: 0.95rem 0 0.55rem 0;
}
.pick-profit {
  font-family: 'JetBrains Mono', monospace; font-size: 1.45rem;
  font-weight: 600; color: #34d399; font-variant-numeric: tabular-nums;
}
.pick-pct { font-size: 0.82rem; color: #6ee7b7; margin-left: 0.35rem; font-weight: 500; }
.pick-rr {
  font-family: 'JetBrains Mono', monospace; font-size: 0.76rem; color: var(--muted);
}

.pick-bar {
  width: 100%; height: 3px; border-radius: 99px;
  background: rgba(255,255,255,0.06); overflow: hidden; margin-bottom: 0.9rem;
}
.pick-bar-fill {
  height: 100%; border-radius: 99px;
  background: linear-gradient(90deg, #059669, #34d399);
  transform-origin: left center;
  animation: barGrow 0.65s cubic-bezier(0.16, 1, 0.3, 1) both;
}

.pick-grid {
  display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.4rem;
  padding-top: 0.75rem; border-top: 1px solid var(--border);
}
.pick-lbl { font-size: 0.65rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }
.pick-val {
  font-family: 'JetBrains Mono', monospace; font-size: 0.82rem;
  font-weight: 500; color: var(--text); margin-top: 0.15rem;
}
.pick-val.tg { color: #34d399; }
.pick-val.sl { color: #fb7185; }
.pick-why {
  margin-top: 0.75rem; font-size: 0.74rem; color: var(--muted);
  line-height: 1.4;
}

.plan-row {
  display: flex; justify-content: space-between; align-items: baseline;
  padding: 0.42rem 0; border-bottom: 1px solid var(--border);
  font-size: 0.84rem;
}
.plan-row:last-child { border-bottom: none; }
.plan-k { color: var(--muted); }
.plan-v { font-family: 'JetBrains Mono', monospace; color: var(--text); font-weight: 500; }
.plan-v.pos { color: #34d399; font-weight: 600; }
.plan-v.neg { color: #fb7185; }

.section-label {
  font-size: 0.74rem; font-weight: 600; text-transform: uppercase;
  letter-spacing: 0.09em; color: var(--muted);
  margin: 1.5rem 0 0.65rem 0;
}
</style>
"""


def apply_theme() -> None:
    """Inject the minimalist dark-editorial CSS once per page render."""
    st.markdown(_THEME_CSS, unsafe_allow_html=True)


def render_nav() -> None:
    """Render a sleek top navigation bar with Material icons and live NSE pill."""
    from src.utils.market_calendar import market_status, now_ist

    status = market_status()
    is_open = status == "OPEN"
    pill_cls = "nse-pill open" if is_open else "nse-pill"
    pill_txt = f"{'NSE OPEN' if is_open else 'CLOSED'} · {now_ist():%H:%M} IST"

    brand, n1, n2, n3, n4, pill = st.columns([1.45, 1.05, 1.05, 0.95, 0.95, 1.45])
    with brand:
        st.markdown(
            '<div class="nav-brand">'
            '<span class="nav-brand-dot">'
            '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#34d399" '
            'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
            '<polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/>'
            '<polyline points="16 7 22 7 22 13"/></svg></span>'
            'NSE Pulse</div>',
            unsafe_allow_html=True,
        )
    nav_items = [
        (n1, "dashboard.py", "Stock Finder", ":material/radar:"),
        (n2, "pages/2_Simulation.py", "Simulation", ":material/show_chart:"),
        (n3, "pages/4_Backtest.py", "Backtest", ":material/science:"),
        (n4, "pages/1_Config.py", "Settings", ":material/tune:"),
    ]
    for col, target, label, icon in nav_items:
        with col:
            try:
                st.page_link(target, label=label, icon=icon, width="stretch")
            except KeyError:
                # Standalone AppTest of a sub-page has no multipage registry.
                st.caption(label)
    with pill:
        st.markdown(
            f'<div style="text-align:right; padding-top:0.2rem;">'
            f'<span class="{pill_cls}"><span class="nse-dot"></span>{pill_txt}</span></div>',
            unsafe_allow_html=True,
        )
    st.markdown('<div class="nav-divider"></div>', unsafe_allow_html=True)


def render_page_header(title: str, subtitle: str, badge_text: str = "",
                       badge_open: bool = False) -> None:
    """Minimal editorial page header with optional status pill."""
    pill = ""
    if badge_text:
        cls = "nse-pill open" if badge_open else "nse-pill"
        pill = f'<span class="{cls}"><span class="nse-dot"></span>{html.escape(badge_text)}</span>'
    st.markdown(
        f'<div class="nse-header" style="animation:fadeUp 0.35s cubic-bezier(0.16,1,0.3,1) both">'
        f'<div><div class="nse-title">{html.escape(title)}</div>'
        f'<div class="nse-sub">{subtitle}</div></div>'
        f'{pill}</div>',
        unsafe_allow_html=True,
    )


def render_pick_card(rec, idx: int = 0) -> None:
    """Render an animated minimalist card for a top stock pick."""
    sym = html.escape(rec.symbol.replace(".NS", ""))
    new_tag = '<span class="pick-new">New</span>' if rec.fresh else ""
    sub_parts = [x for x in [rec.company, rec.sector] if x and x != rec.symbol.replace(".NS", "")]
    sub = html.escape(" · ".join(sub_parts)[:58]) or "NSE Equity"
    conf_cls = "conf-hi" if rec.confidence_pct >= 75 else (
        "conf-md" if rec.confidence_pct >= 55 else "conf-lo"
    )
    why = html.escape(rec.rationale)
    delay = round(0.05 + idx * 0.08, 2)
    card = (
        f'<div class="pick-card" style="animation-delay:{delay}s">'
        f'<div class="pick-top">'
        f'<div style="min-width:0"><div class="pick-sym">{sym}{new_tag}</div>'
        f'<div class="pick-meta">{sub}</div></div>'
        f'<span class="pick-conf {conf_cls}">{rec.confidence_pct}%</span>'
        f'</div>'
        f'<div class="pick-hero">'
        f'<div><span class="pick-profit">+Rs.{rec.expected_profit:,.0f}</span>'
        f'<span class="pick-pct">+{rec.expected_profit_pct:.1f}%</span></div>'
        f'<span class="pick-rr">R:R 1:{rec.risk_reward:.1f}</span>'
        f'</div>'
        f'<div class="pick-bar"><div class="pick-bar-fill" style="width:{rec.confidence_pct}%"></div></div>'
        f'<div class="pick-grid">'
        f'<div><div class="pick-lbl">Entry</div><div class="pick-val">{rec.price:,.1f}</div></div>'
        f'<div><div class="pick-lbl">Target</div><div class="pick-val tg">{rec.target:,.1f}</div></div>'
        f'<div><div class="pick-lbl">Stop</div><div class="pick-val sl">{rec.stop_loss:,.1f}</div></div>'
        f'<div><div class="pick-lbl">Qty</div><div class="pick-val">{rec.quantity}</div></div>'
        f'</div>'
        f'<div class="pick-why">{why}</div>'
        f'</div>'
    )
    st.markdown(card, unsafe_allow_html=True)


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


def money(x: float) -> str:
    return f"Rs. {x:,.0f}"


def _chart_layout(title: str, yaxis_title: str, height: int = 410) -> dict:
    return dict(
        title=dict(text=title, font=dict(size=14, color="#e2e8f0", family="Inter, sans-serif"), x=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#94a3b8", family="Inter, sans-serif", size=11),
        xaxis=dict(showgrid=False, zeroline=False, showline=False),
        yaxis=dict(
            title=yaxis_title,
            gridcolor="rgba(255,255,255,0.05)",
            zeroline=False, showline=False,
        ),
        height=height,
        margin=dict(l=8, r=8, t=42, b=10),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                    bgcolor="rgba(0,0,0,0)"),
    )


def equity_chart(series: pd.Series, title: str = "Portfolio equity",
                 name: str = "Portfolio") -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=series.index, y=series.values, mode="lines", name=name,
        line=dict(color="#10b981", width=2),
        fill="tozeroy", fillcolor="rgba(16,185,129,0.08)",
    ))
    fig.update_layout(**_chart_layout(title, "Equity (INR)", height=390))
    return fig


def multi_equity_chart(curves: dict, title: str = "Strategy comparison") -> go.Figure:
    palette = ["#10b981", "#38bdf8", "#f59e0b", "#a78bfa", "#fb7185", "#94a3b8"]
    fig = go.Figure()
    for i, (label, series) in enumerate(curves.items()):
        if series is not None and len(series):
            is_bh = label == "Buy & Hold"
            fig.add_trace(go.Scatter(
                x=series.index, y=series.values, mode="lines", name=label,
                line=dict(
                    color="#64748b" if is_bh else palette[i % len(palette)],
                    width=1.6 if is_bh else 2.2,
                    dash="dot" if is_bh else "solid",
                ),
            ))
    fig.update_layout(**_chart_layout(title, "Equity (INR)", height=430))
    return fig


def trade_chart(df: pd.DataFrame, rec) -> go.Figure:
    """Minimalist dark candlestick chart with Entry, Stop-Loss, Target, and VWAP/EMA."""
    view = df.tail(90)
    fig = go.Figure()
    fig.add_trace(go.Candlestick(
        x=view.index, open=view["open"], high=view["high"],
        low=view["low"], close=view["close"], name=rec.symbol.replace(".NS", ""),
        increasing_line_color="#10b981", increasing_fillcolor="rgba(16,185,129,0.75)",
        decreasing_line_color="#f43f5e", decreasing_fillcolor="rgba(244,63,94,0.75)",
    ))

    if rec.style == "intraday":
        vw = ind.vwap(df).reindex(view.index)
        fig.add_trace(go.Scatter(x=view.index, y=vw, mode="lines",
                                 name="VWAP", line=dict(color="#f59e0b", width=1.5)))
        e9 = ind.ema(df["close"], 9).reindex(view.index)
        fig.add_trace(go.Scatter(x=view.index, y=e9, mode="lines",
                                 name="EMA 9", line=dict(color="#38bdf8", width=1.2)))
    else:
        e20 = ind.ema(df["close"], 20).reindex(view.index)
        e50 = ind.ema(df["close"], 50).reindex(view.index)
        fig.add_trace(go.Scatter(x=view.index, y=e20, mode="lines",
                                 name="EMA 20", line=dict(color="#38bdf8", width=1.4)))
        fig.add_trace(go.Scatter(x=view.index, y=e50, mode="lines",
                                 name="EMA 50", line=dict(color="#f59e0b", width=1.4)))

    if rec.target and rec.target > 0:
        fig.add_hline(y=rec.target, line_dash="dash", line_color="#10b981", line_width=1.2,
                      annotation_text=f"Target Rs.{rec.target:,.1f} (+{rec.reward_pct:.1f}%)",
                      annotation_font_color="#34d399", annotation_position="top left")
    fig.add_hline(y=rec.price, line_dash="dot", line_color="#38bdf8", line_width=1.2,
                  annotation_text=f"Entry Rs.{rec.price:,.1f}",
                  annotation_font_color="#7dd3fc", annotation_position="top right")
    if rec.stop_loss and rec.stop_loss > 0:
        fig.add_hline(y=rec.stop_loss, line_dash="dash", line_color="#f43f5e", line_width=1.2,
                      annotation_text=f"Stop Rs.{rec.stop_loss:,.1f} (-{rec.risk_pct:.1f}%)",
                      annotation_font_color="#fb7185", annotation_position="bottom left")

    sym_clean = rec.symbol.replace(".NS", "")
    title = f"{sym_clean}  ·  {rec.company}" if rec.company and rec.company != sym_clean else sym_clean
    layout = _chart_layout(f"{title} ({rec.style.upper()})", "Price (INR)", height=430)
    layout["xaxis_rangeslider_visible"] = False
    fig.update_layout(**layout)
    return fig
