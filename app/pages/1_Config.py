"""Config page: advanced settings for capital, NSE universe, strategy and risk."""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from app.common import (apply_theme, current_symbols, get_config,  # noqa: E402
                        render_nav, render_page_header, set_config)
from src.config import apply_style_defaults, save_config  # noqa: E402
from src.data.universe import (catalog_counts, normalize_symbol,  # noqa: E402
                               refresh_nse_universe)
from src.strategies.registry import available_strategies  # noqa: E402

st.set_page_config(page_title="NSE Pulse · Settings", page_icon="▲",
                   layout="wide", initial_sidebar_state="collapsed")
apply_theme()
render_nav()
render_page_header(
    "Settings",
    "Configure universe, risk rules, costs, or save defaults to config.yaml.",
)

cfg = copy.deepcopy(get_config())
counts = catalog_counts()

# One-click style presets
p1, p2, p3 = st.columns([1, 1, 1.5])
if p1.button("📈 Apply Swing Preset", width="stretch"):
    apply_style_defaults(cfg, "swing")
    set_config(cfg)
    st.success("Applied Swing defaults (1d, swing strategy, delivery costs, 4% SL / 9% Target).")
    st.rerun()
if p2.button("⚡ Apply Intraday Preset", width="stretch"):
    apply_style_defaults(cfg, "intraday")
    set_config(cfg)
    st.success("Applied Intraday defaults (15m, intraday strategy, intraday costs, 1.2% SL / 2.5% Target).")
    st.rerun()
if p3.button(f"🔄 Refresh NSE Catalog ({counts['all_nse']:,} stocks)", width="stretch"):
    with st.spinner("Downloading latest NSE equity list..."):
        try:
            df_cat = refresh_nse_universe()
            st.success(f"Refreshed {len(df_cat):,} NSE stocks.")
            st.rerun()
        except Exception as exc:
            st.error(f"Refresh failed: {exc}")

st.divider()

c_cap, c_style, c_strat = st.columns(3)
cfg.capital = c_cap.number_input(
    "Capital (INR)", min_value=1000.0, max_value=100_000_000.0,
    value=float(cfg.capital), step=10000.0)
cfg.trading.style = c_style.selectbox(
    "Trading style", ["swing", "intraday"],
    index=0 if cfg.trading.style != "intraday" else 1)
strategies = available_strategies()
cfg.strategy.name = c_strat.selectbox(
    "Strategy", strategies,
    index=strategies.index(cfg.strategy.name) if cfg.strategy.name in strategies else 0)

st.subheader("Indian Market Universe")
u1, u2 = st.columns(2)
all_segments = ["nifty50", "nifty500", "all_nse", "largecap", "midcap", "smallcap"]
valid_defaults = [s for s in (cfg.universe.segments or ["nifty50"]) if s in all_segments] or ["nifty50"]
with u1:
    cfg.universe.segments = st.multiselect(
        "NSE market segments", all_segments, default=valid_defaults,
        help="nifty50 (~50), nifty500 (~495), all_nse (~2,429 NSE EQ stocks).")
    cfg.universe.max_symbols = st.number_input(
        "Max symbols cap (0 = no cap / scan all)", 0, 3000,
        int(cfg.universe.max_symbols or 0), step=25)
with u2:
    custom_txt = st.text_input(
        "Custom tickers (comma-separated, .NS optional)",
        value=", ".join(s.replace(".NS", "") for s in cfg.universe.custom),
        help="e.g. RELIANCE, TCS, ZOMATO, SUZLON")
    cfg.universe.custom = [normalize_symbol(s) for s in custom_txt.split(",") if s.strip()]

st.subheader("Data")
d1, d2 = st.columns(2)
cfg.data.provider = "yfinance"
intervals = ["1d", "1h", "15m", "5m", "1m"]
cfg.data.interval = d1.selectbox(
    "Interval", intervals,
    index=intervals.index(cfg.data.interval) if cfg.data.interval in intervals else 0)
cfg.data.lookback_days = d2.number_input(
    "Lookback (days)", 5, 1825, int(cfg.data.lookback_days), step=15)

st.subheader("Risk & Costs")
r1, r2, r3, r4 = st.columns(4)
cfg.risk.risk_per_trade_pct = r1.number_input(
    "Risk per trade (%)", 0.1, 10.0, float(cfg.risk.risk_per_trade_pct), 0.1)
cfg.risk.stop_loss_pct = r2.number_input(
    "Fallback stop-loss (%)", 0.3, 50.0, float(cfg.risk.stop_loss_pct), 0.2)
cfg.risk.target_pct = r3.number_input(
    "Fallback target (%)", 0.5, 100.0, float(cfg.risk.target_pct), 0.5)
cfg.risk.trailing_stop_pct = r4.number_input(
    "Trailing stop (%, 0=off)", 0.0, 30.0, float(cfg.risk.trailing_stop_pct), 0.5)

k1, k2, k3, k4 = st.columns(4)
cfg.risk.max_positions = k1.number_input(
    "Max concurrent positions", 1, 50, int(cfg.risk.max_positions))
cfg.risk.max_alloc_pct = k2.number_input(
    "Max allocation / stock (%)", 1.0, 100.0, float(cfg.risk.max_alloc_pct), 1.0)
cfg.risk.daily_loss_limit_pct = k3.number_input(
    "Daily loss limit (%)", 0.5, 50.0, float(cfg.risk.daily_loss_limit_pct), 0.5)
cfg.costs.segment = k4.selectbox(
    "Cost segment", ["delivery", "intraday"],
    index=0 if cfg.costs.segment == "delivery" else 1)

st.divider()
b1, b2 = st.columns(2)
if b1.button("💾 Apply for this session", type="primary", width="stretch"):
    set_config(cfg)
    st.success("Settings applied for this session.")
if b2.button("📁 Save as default (config.yaml)", width="stretch"):
    set_config(cfg)
    save_config(cfg)
    st.success("Saved settings to config.yaml.")

syms = current_symbols(cfg)
preview = ", ".join(s.replace(".NS", "") for s in syms[:30])
suffix = f" ... (+{len(syms) - 30:,} more)" if len(syms) > 30 else ""
st.caption(f"Active universe ({len(syms):,} symbols): {preview}{suffix}")
