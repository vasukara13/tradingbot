"""Simulation page: paper-trade Swing & Intraday strategies bar-by-bar."""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.common import (DISCLAIMER, apply_theme, current_symbols,  # noqa: E402
                        equity_chart, get_config, render_nav, render_page_header)
from src.config import apply_style_defaults  # noqa: E402
from src.data.provider import get_provider  # noqa: E402
from src.simulation.paper_engine import SimulationEngine  # noqa: E402
from src.strategies.registry import available_strategies, get_strategy  # noqa: E402

st.set_page_config(page_title="NSE Pulse · Simulation", page_icon="▲",
                   layout="wide", initial_sidebar_state="collapsed")
apply_theme()
render_nav()
render_page_header(
    "Paper Simulation",
    "Bar-by-bar replay with realistic Indian charges, trailing stops, daily loss limits, and 15:15 IST intraday square-off.",
)

cfg = get_config()
symbols = current_symbols(cfg)

c1, c2, c3, c4 = st.columns([1.2, 1.5, 1.1, 1.2])
mode = c1.radio("Style", ["Swing", "Intraday"], horizontal=True,
                index=0 if cfg.trading.style != "intraday" else 1).lower()
strategies = available_strategies()
default_strat = cfg.strategy.name if mode == cfg.trading.style else (
    "intraday" if mode == "intraday" else "swing"
)
strat_name = c2.selectbox(
    "Strategy", strategies,
    index=strategies.index(default_strat) if default_strat in strategies else 0)
use_atr = c3.checkbox("ATR dynamic stops", value=True,
                      help="Adapt stop-loss and target to each stock's volatility.")
c4.write("")
run = c4.button("▶️ Run simulation", type="primary", width="stretch")

sim_cfg = copy.deepcopy(cfg)
if mode != cfg.trading.style:
    apply_style_defaults(sim_cfg, mode)
sim_cfg.strategy.name = strat_name

st.caption(f"Capital **Rs. {sim_cfg.capital:,.0f}** | **{len(symbols):,}** symbols (from Config) | "
           f"Mode **{mode.title()}** | Interval **{sim_cfg.data.interval}** ({sim_cfg.data.lookback_days}d)"
           + (" · auto square-off 15:15 IST" if mode == "intraday" else ""))

if run:
    if not symbols:
        st.error("No symbols selected. Pick a market scope on the home page or Config.")
    else:
        with st.spinner(f"Simulating {len(symbols):,} symbols ({mode}, {sim_cfg.data.interval})..."):
            engine = SimulationEngine(sim_cfg, get_provider(sim_cfg),
                                      get_strategy(strat_name))
            result = engine.run_replay(
                symbols=symbols,
                interval=sim_cfg.data.interval,
                lookback_days=sim_cfg.data.lookback_days,
                use_atr=use_atr,
            )
            st.session_state["sim_result"] = result

result = st.session_state.get("sim_result")
if result is None:
    st.info("Choose **Swing** or **Intraday** and click **Run simulation** to start.")
    st.stop()

if result.equity_curve is None or len(result.equity_curve) == 0:
    st.error("No data returned. Check your internet connection or try different symbols.")
    st.stop()

s = result.summary
m = result.metrics
st.subheader("Results")
a = st.columns(4)
a[0].metric("Total equity", f"Rs. {s['total_equity']:,.0f}", f"{s['total_pnl_pct']:+.2f}%")
a[1].metric("Total P&L", f"Rs. {s['total_pnl']:,.0f}")
a[2].metric("Realized / Unrealized",
            f"Rs. {s['realized_pnl']:,.0f} / {s['unrealized_pnl']:,.0f}")
a[3].metric("Fees paid", f"Rs. {s['total_fees']:,.0f}")

b = st.columns(4)
b[0].metric("CAGR", f"{m['cagr_pct']:.2f}%")
b[1].metric("Sharpe", f"{m['sharpe']:.2f}")
b[2].metric("Max drawdown", f"{m['max_drawdown_pct']:.2f}%")
b[3].metric("Win rate", f"{m['win_rate_pct']:.1f}%  ({m['num_trades']} trades)")

st.plotly_chart(equity_chart(result.equity_curve, "Portfolio equity over time"),
                width="stretch")

col1, col2 = st.columns(2)
with col1:
    st.subheader("Open holdings")
    if result.holdings is not None and not result.holdings.empty:
        st.dataframe(result.holdings, width="stretch", hide_index=True)
    else:
        st.write("No open positions at the end of the run.")
with col2:
    st.subheader("Recent trades")
    if result.trades:
        tdf = pd.DataFrame(result.trades)
        st.dataframe(tdf.tail(30).iloc[::-1], width="stretch", hide_index=True)
    else:
        st.write("No trades were executed.")

st.caption(DISCLAIMER)
