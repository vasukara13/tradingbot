"""Backtest page: validate Swing & Intraday strategies vs Buy & Hold."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.common import (DISCLAIMER, apply_theme, current_symbols,  # noqa: E402
                        get_config, multi_equity_chart, render_nav,
                        render_page_header)
from src.backtest.engine import run_backtest, run_backtest_universe  # noqa: E402
from src.config import STYLE_DEFAULTS  # noqa: E402
from src.data.provider import get_provider  # noqa: E402
from src.strategies.registry import available_strategies, get_strategy  # noqa: E402

st.set_page_config(page_title="NSE Pulse · Backtest", page_icon="▲",
                   layout="wide", initial_sidebar_state="collapsed")
apply_theme()
render_nav()
render_page_header(
    "Backtest",
    "Compare Swing & Intraday strategies against Buy & Hold with realistic Indian transaction costs.",
)

cfg = get_config()
symbols = current_symbols(cfg)

m_col, c1, c2, c3 = st.columns([1.2, 2, 1.8, 1])
mode = m_col.radio("Style", ["Swing", "Intraday"], horizontal=True,
                   index=0 if cfg.trading.style != "intraday" else 1).lower()
dflt = STYLE_DEFAULTS[mode]
default_strats = [dflt["strategy"]] if dflt["strategy"] in available_strategies() else [cfg.strategy.name]

chosen = c1.multiselect("Strategies to compare", available_strategies(),
                        default=default_strats)
scope = c2.selectbox(
    "Scope",
    [f"Universe ({len(symbols):,} stocks, equal weight)"]
    + [s.replace(".NS", "") for s in symbols],
)
c3.write("")
run = c3.button("▶️ Run backtest", type="primary", width="stretch")

# Approximate Indian statutory + brokerage round-trip cost in bps per side.
est_cost_bps = 5.0 if mode == "intraday" else 11.0
bt_interval = cfg.data.interval if mode == cfg.trading.style else dflt["interval"]
bt_lookback = cfg.data.lookback_days if mode == cfg.trading.style else dflt["lookback_days"]
st.caption(f"Mode: **{mode.title()}** | Interval: **{bt_interval}** | "
           f"Lookback: **{bt_lookback}d** | Est. fees: **{est_cost_bps:.0f} bps/side** + "
           f"**{cfg.costs.slippage_bps:.0f} bps** slippage"
           + (" | Auto square-off at 15:15 IST" if mode == "intraday" else ""))

if run:
    if not chosen:
        st.error("Pick at least one strategy.")
        st.stop()
    if not symbols:
        st.error("No symbols selected. Pick a market scope on the home page or Config.")
        st.stop()

    provider = get_provider(cfg)
    curves = {}
    rows = []
    squareoff = mode == "intraday"

    with st.spinner("Running backtests..."):
        if scope.startswith("Universe"):
            data = provider.get_history_multi(symbols, bt_interval, bt_lookback)
            valid = {s: d for s, d in data.items() if d is not None and len(d) > 3}
            if not valid:
                st.error("No historical data returned. Check your internet connection or try different symbols.")
                st.stop()

            for name in chosen:
                res = run_backtest_universe(
                    valid, lambda n=name: get_strategy(n), cfg.capital,
                    cost_bps=est_cost_bps, slippage_bps=cfg.costs.slippage_bps,
                    interval=bt_interval, intraday_squareoff=squareoff,
                )
                curves[name] = res.equity
                rows.append({"Strategy": name, **res.metrics})

            # Equal-weight Buy & Hold across valid symbols (aligned & forward-filled).
            per_cap = cfg.capital / len(valid)
            bh_parts = [
                (d["close"] / d["close"].iloc[0] * per_cap).rename(sym)
                for sym, d in valid.items()
            ]
            curves["Buy & Hold"] = pd.concat(bh_parts, axis=1).sort_index().ffill().bfill().sum(axis=1)
        else:
            sym = next(s for s in symbols if s.replace(".NS", "") == scope)
            df = provider.get_history(sym, bt_interval, bt_lookback)
            if df is None or len(df) < 3:
                st.error(f"No data returned for {scope}.")
                st.stop()
            for name in chosen:
                res = run_backtest(
                    df, get_strategy(name), cfg.capital,
                    cost_bps=est_cost_bps, slippage_bps=cfg.costs.slippage_bps,
                    interval=bt_interval, intraday_squareoff=squareoff,
                )
                curves[name] = res.equity
                rows.append({"Strategy": name, **res.metrics})
            curves["Buy & Hold"] = df["close"] / df["close"].iloc[0] * cfg.capital

    st.session_state["bt_curves"] = curves
    st.session_state["bt_rows"] = rows

curves = st.session_state.get("bt_curves")
rows = st.session_state.get("bt_rows")
if not curves:
    st.info("Choose Swing or Intraday, pick strategies, and click **Run backtest**.")
    st.stop()

st.plotly_chart(multi_equity_chart(curves), width="stretch")

st.subheader("Metrics comparison")
metrics_df = pd.DataFrame(rows).set_index("Strategy")
cols = ["total_return_pct", "cagr_pct", "sharpe", "sortino",
        "max_drawdown_pct", "volatility_pct", "win_rate_pct",
        "profit_factor", "num_trades", "final_equity"]
metrics_df = metrics_df[[c for c in cols if c in metrics_df.columns]]
st.dataframe(metrics_df, width="stretch")

best = metrics_df["total_return_pct"].idxmax() if "total_return_pct" in metrics_df else None
if best is not None:
    st.success(f"Best total return in this test: **{best}** "
               f"({metrics_df.loc[best, 'total_return_pct']:.2f}%). "
               "Past performance does not guarantee future results.")

st.caption(DISCLAIMER)
