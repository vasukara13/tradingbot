"""Home page: Minimalist NSE Stock Finder for Swing & Intraday trading.

Run with:  streamlit run app/dashboard.py
"""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.common import (  # noqa: E402
    DISCLAIMER, apply_theme, get_config, money, parse_holdings,
    render_nav, render_page_header, render_pick_card, set_config, trade_chart,
)
from src.advisory.advisor import (Advisor, AdvisoryResult,  # noqa: E402
                                  resize_recommendations)
from src.advisory.alerts import format_recommendations  # noqa: E402
from src.config import apply_style_defaults  # noqa: E402
from src.data.provider import get_provider  # noqa: E402
from src.data.universe import (  # noqa: E402
    catalog_counts, get_universe, refresh_nse_universe,
)
from src.strategies.registry import available_strategies, get_strategy  # noqa: E402

st.set_page_config(page_title="NSE Pulse · Stock Finder", page_icon="▲",
                   layout="wide", initial_sidebar_state="collapsed")
apply_theme()
render_nav()

cfg = get_config()
counts = catalog_counts()

render_page_header(
    "Stock Finder",
    f"Swing & Intraday setups across {counts['all_nse']:,} NSE equities — net profit after Indian charges.",
)

# --- Minimal control bar --------------------------------------------------
with st.container(border=True):
    c1, c2, c3, c4 = st.columns([1.25, 1.85, 1.3, 1.2])

    style_choice = c1.radio(
        "Mode", ["Swing", "Intraday"], horizontal=True,
        index=0 if cfg.trading.style != "intraday" else 1,
        help="Swing = daily multi-day holds. Intraday = 15m/5m same-day trades (square off 3:15 PM).",
    )
    style = style_choice.lower()

    scope_labels = {
        "nifty50": f"NIFTY 50 ({counts['nifty50']} · fast)",
        "nifty500": f"NIFTY 500 ({counts['nifty500']})",
        "all_nse": f"All NSE ({counts['all_nse']:,})",
        "custom": "Custom symbols",
    }
    scope_keys = list(scope_labels.keys())
    default_scope = cfg.universe.segments[0] if (
        cfg.universe.segments and cfg.universe.segments[0] in scope_keys
    ) else "nifty50"
    scope = c2.selectbox(
        "Universe", scope_keys,
        index=scope_keys.index(default_scope),
        format_func=lambda k: scope_labels[k],
    )

    capital = c3.number_input(
        "Capital (Rs)", min_value=500.0, max_value=100_000_000.0,
        value=float(cfg.capital), step=1000.0,
    )
    cfg.capital = capital

    c4.write("")
    scan_clicked = c4.button("Find Top Stocks", icon=":material/search:",
                             type="primary", width="stretch")

    custom_txt = ""
    if scope == "custom":
        custom_txt = st.text_input(
            "NSE symbols (comma-separated, no .NS needed)",
            value=", ".join(s.replace(".NS", "") for s in cfg.universe.custom)
            or "RELIANCE, TCS, HDFCBANK, SBIN, INFY, TRENT",
        )

    with st.expander("Filters & holdings"):
        f1, f2, f3, f4, f5 = st.columns(5)
        sizing_mode = f1.radio(
            "Capital sizing", ["Full amount / stock", "Risk-sized split"],
            index=0,
            help="Full amount invests up to 100% of your capital in each pick; Risk-sized splits across stocks using Config limits.",
        )
        use_full_capital = sizing_mode == "Full amount / stock"
        min_conf_pct = f2.slider("Min confidence (%)", 30, 90, 55, 5)
        interval_opts = ["15m", "5m", "1h"] if style == "intraday" else ["1d"]
        interval = f3.selectbox("Timeframe", interval_opts, index=0)
        strat_opts = ["Auto (recommended)"] + available_strategies()
        strat_pick = f4.selectbox("Strategy", strat_opts, index=0)
        liq_opts = {
            "Liquid (Rs.1 Cr+/day)": 1e7,
            "High liquidity (Rs.5 Cr+/day)": 5e7,
            "No filter": 0.0,
        }
        default_liq = 1 if (style == "intraday" and scope != "custom") else (
            0 if scope != "custom" else 2
        )
        liq_label = f5.selectbox("Liquidity", list(liq_opts.keys()), index=default_liq)
        min_turnover = liq_opts[liq_label]

        h1, h2 = st.columns([3.2, 1])
        holdings_txt = h1.text_input(
            "Holdings for EXIT alerts (e.g. RELIANCE:10, INFY:20)",
            value=st.session_state.get("holdings_txt", ""),
        )
        st.session_state["holdings_txt"] = holdings_txt
        h2.write("")
        if h2.button("Refresh NSE list", width="stretch"):
            with st.spinner("Downloading latest NSE equity list..."):
                try:
                    df_cat = refresh_nse_universe()
                    st.success(f"Updated {len(df_cat):,} NSE stocks.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not reach NSE archives: {exc}")

# --- Run scan -------------------------------------------------------------
if scan_clicked:
    scan_cfg = copy.deepcopy(cfg)
    scan_cfg.capital = capital
    apply_style_defaults(scan_cfg, style)
    scan_cfg.data.interval = interval
    if strat_pick != "Auto (recommended)":
        scan_cfg.strategy.name = strat_pick

    if scope == "custom":
        raw_list = [x.strip() for x in custom_txt.split(",") if x.strip()]
        symbols = get_universe([], custom=raw_list)
        scan_cfg.universe.segments = []
        scan_cfg.universe.custom = symbols
    else:
        symbols = get_universe([scope])
        scan_cfg.universe.segments = [scope]
        scan_cfg.universe.max_symbols = 0

    set_config(scan_cfg)

    holdings = parse_holdings(holdings_txt)
    for held_sym in holdings:
        if held_sym not in symbols:
            symbols.append(held_sym)

    if not symbols:
        st.error("Enter at least one stock symbol to scan.")
        st.stop()

    prog = st.progress(0.0, text=f"Fetching {len(symbols):,} NSE stocks ({interval})...")

    def _on_progress(done: int, total: int):
        if total > 0:
            prog.progress(min(done / total, 1.0),
                          text=f"Downloaded {done:,} / {total:,} NSE stocks...")

    advisor = Advisor(scan_cfg, get_provider(scan_cfg),
                      get_strategy(scan_cfg.strategy.name))
    result = advisor.recommend(
        symbols=symbols,
        capital=capital,
        min_confidence=0.05,
        current_holdings=holdings or None,
        style=style,
        interval=interval,
        lookback_days=scan_cfg.data.lookback_days,
        use_atr=True,
        min_turnover_inr=min_turnover,
        min_price=20.0 if scope != "custom" else 0.0,
        full_capital=use_full_capital,
        progress_cb=_on_progress,
    )
    prog.empty()

    st.session_state["finder_result"] = result
    st.session_state["finder_meta"] = {
        "style": style, "interval": interval, "scope": scope,
        "strategy": scan_cfg.strategy.name, "capital": capital,
    }

# --- Display results ------------------------------------------------------
result = st.session_state.get("finder_result")
if result is None:
    st.markdown(
        '<div style="text-align:center; padding:3.5rem 1rem; color:#8b95a7; '
        'border:1px dashed rgba(255,255,255,0.08); border-radius:14px; margin-top:1.2rem;">'
        '<div style="font-size:1.05rem; color:#e2e8f0; font-weight:500;">Ready to scan</div>'
        '<div style="font-size:0.86rem; margin-top:0.35rem;">'
        'Choose Swing or Intraday, set your capital, and click <b>Find Top Stocks</b>.'
        '</div></div>',
        unsafe_allow_html=True,
    )
    st.caption(DISCLAIMER)
    st.stop()

meta = st.session_state.get("finder_meta", {})
sized_buys = resize_recommendations(
    result.buys, capital, cfg, result.style, full_capital=use_full_capital,
)
buys = [r for r in sized_buys if r.confidence_pct >= min_conf_pct]

if use_full_capital:
    st.caption(f"Sized for **Rs. {capital:,.0f}** per stock · switch to *Risk-sized split* in Filters for portfolio splitting.")
else:
    max_per_stock = capital * cfg.risk.max_alloc_pct / 100.0
    st.caption(f"Portfolio risk-sized for **Rs. {capital:,.0f}** (max {cfg.risk.max_alloc_pct:.0f}% = Rs. {max_per_stock:,.0f}/stock · {cfg.risk.risk_per_trade_pct:.1f}% risk/trade).")

if meta.get("capital") and capital > meta["capital"]:
    st.info("Capital increased since last scan — click **Find Top Stocks** to include higher-priced stocks.")

# KPI strip
k1, k2, k3, k4 = st.columns(4)
k1.metric("Scanned", f"{result.scanned:,}",
          f"{result.skipped_illiquid:,} filtered" if result.skipped_illiquid else meta.get("interval", ""))
k2.metric(f"{result.style.title()} Setups", f"{len(buys)}",
          f"{sum(1 for b in buys if b.fresh)} fresh")
best_conf = buys[0].confidence_pct if buys else 0
k3.metric("Top Confidence", f"{best_conf}%" if buys else "-")
top_profit = max((b.expected_profit for b in buys), default=0.0)
k4.metric("Top Est. Net Profit", money(top_profit) if buys else "-",
          "after fees & slippage" if buys else "")

if result.style == "intraday":
    st.caption("Intraday trades square off before 3:15 PM IST. Yahoo quotes are ~15 min delayed — verify live price in your broker.")

if result.sells:
    st.markdown('<div class="section-label">Exit / Sell Alerts</div>', unsafe_allow_html=True)
    sell_rows = [
        {"Stock": r.symbol.replace(".NS", ""), "Price (Rs)": round(r.price, 2),
         "Qty": r.quantity, "Confidence %": r.confidence_pct, "Reason": r.rationale}
        for r in result.sells
    ]
    st.dataframe(pd.DataFrame(sell_rows), width="stretch", hide_index=True)

if not buys:
    st.warning(
        f"No {result.style} setups met the {min_conf_pct}% confidence filter for "
        f"Rs. {capital:,.0f}. Lower the confidence slider or adjust capital."
    )
    st.caption(DISCLAIMER)
    st.stop()

# Top 3 editorial cards
st.markdown(f'<div class="section-label">Top {min(3, len(buys))} {result.style} picks</div>',
            unsafe_allow_html=True)
top_cols = st.columns(min(3, len(buys)))
for i, (col, rec) in enumerate(zip(top_cols, buys[:3])):
    with col:
        render_pick_card(rec, idx=i)

# Ranked table
st.markdown(f'<div class="section-label">All qualifying setups ({len(buys)})</div>',
            unsafe_allow_html=True)
df_buys = pd.DataFrame([r.to_row() for r in buys])
st.dataframe(
    df_buys,
    width="stretch",
    hide_index=True,
    column_config={
        "Confidence %": st.column_config.ProgressColumn(
            "Confidence", min_value=0, max_value=100, format="%d%%"),
        "Entry (Rs)": st.column_config.NumberColumn(format="Rs. %.2f"),
        "Stop-Loss (Rs)": st.column_config.NumberColumn(format="Rs. %.2f"),
        "Target (Rs)": st.column_config.NumberColumn(format="Rs. %.2f"),
        "Invest (Rs)": st.column_config.NumberColumn(format="Rs. %.0f"),
        "Est. Profit (Rs)": st.column_config.NumberColumn(format="Rs. %.0f"),
        "Max Risk (Rs)": st.column_config.NumberColumn(format="Rs. %.0f"),
        "Profit %": st.column_config.NumberColumn(format="%.2f%%"),
        "R:R": st.column_config.NumberColumn(format="1 : %.2f"),
    },
)

# Interactive Trade Chart & P&L Breakdown
chartable = [r for r in buys if r.symbol in result.charts]
if chartable:
    st.markdown('<div class="section-label">Trade plan & chart</div>', unsafe_allow_html=True)
    pick_sym = st.selectbox(
        "Inspect stock",
        [r.symbol for r in chartable],
        label_visibility="collapsed",
        format_func=lambda s: next(
            f"{r.symbol.replace('.NS', '')}  ·  {r.confidence_pct}% confidence  ·  +{money(r.expected_profit)}"
            for r in chartable if r.symbol == s
        ),
    )
    rec = next(r for r in chartable if r.symbol == pick_sym)
    ch_l, ch_r = st.columns([2.6, 1])
    with ch_l:
        with st.container(border=True):
            st.plotly_chart(trade_chart(result.charts[pick_sym], rec), width="stretch")
    with ch_r:
        gross = (rec.target - rec.price) * rec.quantity
        rows_html = "".join([
            f'<div class="plan-row"><span class="plan-k">Quantity</span><span class="plan-v">{rec.quantity} sh</span></div>',
            f'<div class="plan-row"><span class="plan-k">Capital used</span><span class="plan-v">{money(rec.investment)}</span></div>',
            f'<div class="plan-row"><span class="plan-k">Entry</span><span class="plan-v">Rs.{rec.price:,.2f}</span></div>',
            f'<div class="plan-row"><span class="plan-k">Target (+{rec.reward_pct:.1f}%)</span><span class="plan-v pos">Rs.{rec.target:,.2f}</span></div>',
            f'<div class="plan-row"><span class="plan-k">Stop-Loss (-{rec.risk_pct:.1f}%)</span><span class="plan-v neg">Rs.{rec.stop_loss:,.2f}</span></div>',
            f'<div class="plan-row"><span class="plan-k">Gross profit</span><span class="plan-v">Rs.{gross:,.0f}</span></div>',
            f'<div class="plan-row"><span class="plan-k">Fees & slippage</span><span class="plan-v neg">-Rs.{rec.charges:,.0f}</span></div>',
            f'<div class="plan-row"><span class="plan-k">Est. net profit</span><span class="plan-v pos">+Rs.{rec.expected_profit:,.0f} ({rec.expected_profit_pct:.1f}%)</span></div>',
            f'<div class="plan-row"><span class="plan-k">Max loss at SL</span><span class="plan-v neg">-Rs.{rec.max_loss:,.0f}</span></div>',
            f'<div class="plan-row"><span class="plan-k">Risk : Reward</span><span class="plan-v">1 : {rec.risk_reward:.2f}</span></div>',
        ])
        st.markdown(
            f'<div class="pick-card">'
            f'<div class="pick-sym" style="margin-bottom:0.65rem">{rec.symbol.replace(".NS", "")} Plan</div>'
            f'{rows_html}'
            f'<div class="pick-why">Last candle: {rec.last_bar}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

# Export row
ex1, ex2 = st.columns([1, 3])
with ex1:
    st.download_button(
        "Download CSV",
        df_buys.to_csv(index=False).encode("utf-8"),
        file_name=f"nse_{result.style}_picks.csv",
        mime="text/csv",
        width="stretch",
    )
with ex2:
    with st.expander("Copyable text alert"):
        sized_res = AdvisoryResult(buys=buys, sells=result.sells, style=result.style)
        st.code(format_recommendations(sized_res), language="text")

st.caption(DISCLAIMER)
