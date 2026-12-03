"""Tests for full NSE universe, Swing/Intraday strategies, ATR profit sizing, and risk controls."""
from datetime import datetime

import numpy as np
import pandas as pd

from app.common import parse_holdings
from conftest import FakeProvider, make_ohlcv
from src.advisory.advisor import Advisor
from src.backtest.engine import run_backtest
from src.backtest.metrics import compute_metrics
from src.config import Config, apply_style_defaults, load_config, save_config
from src.data import cache
from src.data.universe import (catalog_counts, get_universe, load_nse_catalog,
                               normalize_symbol)
from src.data.yfinance_provider import YFinanceProvider
from src.portfolio.risk import RiskParams, atr_levels
from src.simulation.paper_engine import SimulationEngine
from src.strategies.registry import get_strategy
from src.utils.market_calendar import is_trading_day


def _make_intraday_df(days: int = 4, trend: float = 0.0015, seed: int = 10) -> pd.DataFrame:
    """Build synthetic 15m NSE session bars (09:15-15:15 IST)."""
    rng = np.random.default_rng(seed)
    stamps = []
    for d in pd.bdate_range("2026-11-24", periods=days):
        for t in pd.date_range(f"{d:%Y-%m-%d} 09:15", f"{d:%Y-%m-%d} 15:15", freq="15min"):
            stamps.append(t)
    n = len(stamps)
    rets = trend + 0.001 * rng.standard_normal(n)
    close = 500.0 * np.exp(np.cumsum(rets))
    open_ = pd.Series(close).shift(1).fillna(500.0).to_numpy()
    high = np.maximum(open_, close) * 1.002
    low = np.minimum(open_, close) * 0.998
    vol = rng.integers(50_000, 200_000, size=n)
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": vol},
        index=pd.DatetimeIndex(stamps),
    )


def test_full_nse_catalog_and_normalization():
    cat = load_nse_catalog()
    assert len(cat) >= 2000  # full NSE EQ catalog bundled
    counts = catalog_counts()
    assert counts["nifty50"] == 50
    assert counts["nifty500"] >= 450
    assert counts["all_nse"] >= 2000

    n50 = get_universe(["nifty50"])
    assert "TATAMOTORS.NS" not in n50
    assert "RELIANCE.NS" in n50
    assert normalize_symbol("reliance") == "RELIANCE.NS"
    assert normalize_symbol("TCS.BO") == "TCS.BO"


def test_yfinance_intraday_lookback_never_exceeds_yahoo_limit():
    p = YFinanceProvider(interval="15m", lookback_days=730)
    assert p._effective_days("15m", 730) <= 55
    assert p._effective_days("1m", 30) <= 7
    assert p._effective_days("5m", 100) <= 55


def test_intraday_strategy_respects_late_cutoff():
    df = _make_intraday_df(days=4, trend=0.002)
    strat = get_strategy("intraday")
    scores = strat.score(df)
    late_mask = df.index.hour * 60 + df.index.minute >= 15 * 60 + 10
    assert (scores[late_mask] <= 0.0).all()
    assert (scores[~late_mask] > 0.2).any()


def test_swing_strategy_uptrend_vs_downtrend():
    up = make_ohlcv(n=260, trend=0.003, noise=0.007, seed=11)
    dn = make_ohlcv(n=260, trend=-0.003, noise=0.007, seed=12)
    strat = get_strategy("swing")
    assert strat.latest(up).score > 0.2
    assert strat.latest(dn).score <= 0.05


def test_atr_levels_bounds_for_swing_and_intraday():
    risk = RiskParams()
    sl_i, tg_i, slp_i, tgp_i = atr_levels(1000.0, 10.0, "intraday", risk)
    assert 0.85 <= slp_i <= 2.2
    assert tgp_i >= 2.2 * slp_i
    assert sl_i < 1000.0 < tg_i

    sl_s, tg_s, slp_s, tgp_s = atr_levels(1000.0, 25.0, "swing", risk)
    assert 2.5 <= slp_s <= 7.5
    assert tgp_s >= 2.0 * slp_s
    assert sl_s < 1000.0 < tg_s


def test_advisor_computes_net_profit_confidence_and_liquidity_filter():
    cfg = apply_style_defaults(Config(), "swing")
    up_liq = make_ohlcv(n=260, trend=0.003, noise=0.007, start=500.0, seed=15)
    up_illiq = up_liq.copy()
    up_illiq["volume"] = 10  # tiny turnover ~Rs.5,000/day

    provider = FakeProvider({"LIQ.NS": up_liq, "ILLIQ.NS": up_illiq})
    adv = Advisor(cfg, provider, get_strategy("swing"))
    res = adv.recommend(symbols=["LIQ.NS", "ILLIQ.NS"], capital=100000.0,
                        min_turnover_inr=1_000_000.0)
    assert res.skipped_illiquid == 1
    assert len(res.buys) == 1
    rec = res.buys[0]
    assert rec.symbol == "LIQ.NS"
    assert rec.expected_profit > 0
    assert rec.max_loss > 0
    assert rec.risk_reward >= 1.5
    assert 10 <= rec.confidence_pct <= 96
    assert rec.charges > 0
    assert "LIQ.NS" in res.charts


def test_simulation_intraday_auto_squareoff():
    cfg = apply_style_defaults(Config(), "intraday")
    cfg.risk.stop_loss_pct = 5.0
    cfg.risk.target_pct = 15.0
    df = _make_intraday_df(days=5, trend=0.0018, seed=21)
    engine = SimulationEngine(cfg, FakeProvider({"TEST.NS": df}), get_strategy("intraday"))
    res = engine.run_replay(symbols=["TEST.NS"], interval="15m", lookback_days=10)
    assert len(res.equity_curve) > 0
    assert res.holdings.empty  # must square off at EOD, zero overnight holdings
    assert any(t.get("reason") == "eod-squareoff" for t in res.trades)


def test_simulation_trailing_stop_locks_profit():
    cfg = Config()
    cfg.capital = 100000.0
    cfg.risk.stop_loss_pct = 10.0
    cfg.risk.target_pct = 100.0
    cfg.risk.trailing_stop_pct = 3.0

    # Rally smoothly then pull back 5% (triggers 3% trailing stop above entry!).
    idx = pd.bdate_range("2026-01-01", periods=100)
    prices = np.concatenate([
        np.linspace(100.0, 150.0, 85),
        np.linspace(150.0, 138.0, 15),
    ])
    df = pd.DataFrame({
        "open": prices, "high": prices * 1.005, "low": prices * 0.995,
        "close": prices, "volume": np.full(100, 100_000),
    }, index=idx)
    engine = SimulationEngine(cfg, FakeProvider({"TRL.NS": df}), get_strategy("ma_crossover"))
    res = engine.run_replay(symbols=["TRL.NS"], interval="1d", warmup_bars=30)
    stop_exits = [t for t in res.trades if t.get("reason") == "stop-loss"]
    assert stop_exits, "Trailing stop should have triggered on the pullback"
    assert stop_exits[0]["realized_pnl"] > 0


def test_backtest_intraday_squareoff_zeros_session_end():
    df = _make_intraday_df(days=4, trend=0.002, seed=33)
    res = run_backtest(df, get_strategy("intraday"), 100000.0,
                       interval="15m", intraday_squareoff=True)
    # Last bar of every day must be flat (0.0).
    days = pd.Series(df.index.normalize(), index=df.index)
    day_ends = days != days.shift(-1)
    assert (res.positions[day_ends] == 0.0).all()


def test_cagr_short_window_and_zero_equity_no_overflow():
    short = pd.Series([100.0, 105.0, 110.0])
    m = compute_metrics(short, ppy=252 * 375)  # 3 bars of 1m data
    assert np.isfinite(m["cagr_pct"]) and m["cagr_pct"] == 0.0

    wiped = pd.Series([100.0, 50.0, 0.0])
    m2 = compute_metrics(wiped, ppy=252)
    assert np.isfinite(m2["cagr_pct"]) and m2["cagr_pct"] == 0.0


def test_simulation_gap_down_fills_at_open():
    cfg = Config()
    cfg.capital = 100000.0
    cfg.costs.slippage_bps = 0.0
    cfg.risk.stop_loss_pct = 5.0
    cfg.risk.target_pct = 50.0
    cfg.risk.trailing_stop_pct = 0.0

    # Uptrend past EMA50 warmup, then sudden gap-down open well below 5% stop.
    idx = pd.bdate_range("2026-01-01", periods=90)
    close = np.full(90, 120.0)
    close[:65] = np.linspace(80.0, 120.0, 65)
    open_ = close.copy()
    high = close * 1.005
    low = close * 0.995
    open_[75] = 95.0
    low[75] = 94.0
    close[75:] = 95.0
    df = pd.DataFrame({"open": open_, "high": high, "low": low, "close": close,
                       "volume": np.full(90, 100_000)}, index=idx)

    engine = SimulationEngine(cfg, FakeProvider({"GAP.NS": df}), get_strategy("ma_crossover"))
    res = engine.run_replay(symbols=["GAP.NS"], interval="1d", warmup_bars=55)
    stops = [t for t in res.trades if t.get("reason") == "stop-loss"]
    assert stops and stops[0]["price"] <= 95.0  # filled at gap open, not ~114 stop


def test_simulation_daily_loss_limit_halts_new_entries():
    cfg = apply_style_defaults(Config(), "intraday")
    cfg.capital = 100000.0
    cfg.risk.daily_loss_limit_pct = 0.5
    cfg.risk.risk_per_trade_pct = 5.0
    cfg.risk.max_alloc_pct = 50.0
    cfg.risk.stop_loss_pct = 2.0
    cfg.risk.target_pct = 10.0
    cfg.risk.trailing_stop_pct = 0.0

    # Intraday session that rises, enters, drops sharply (>0.5% portfolio loss), then rallies.
    df = _make_intraday_df(days=3, trend=0.002, seed=41)
    # Inject a sharp crash mid-day on day 2 to breach the 0.5% daily loss limit.
    day2 = df.index.normalize() == df.index.normalize().unique()[1]
    day2_pos = np.where(day2)[0]
    crash_i = day2_pos[len(day2_pos) // 2]
    df.iloc[crash_i, df.columns.get_loc("low")] *= 0.95
    df.iloc[crash_i, df.columns.get_loc("close")] *= 0.96

    engine = SimulationEngine(cfg, FakeProvider({"LIM.NS": df}), get_strategy("intraday"))
    res = engine.run_replay(symbols=["LIM.NS"], interval="15m", lookback_days=10)
    # No BUY trades should occur on day 2 after the crash bar.
    crash_t = df.index[crash_i]
    day2_buys_after_crash = [
        t for t in res.trades
        if t["side"] == "BUY" and t["time"].date() == crash_t.date() and t["time"] > crash_t
    ]
    assert not day2_buys_after_crash


def test_config_save_load_and_ignores_unknown_keys(tmp_path):
    cfg = apply_style_defaults(Config(), "intraday")
    cfg.capital = 250000.0
    p = tmp_path / "cfg.yaml"
    save_config(cfg, str(p))
    # Append an unknown key under `risk:` to ensure load_config tolerates typos.
    text = p.read_text(encoding="utf-8").replace("risk:\n", "risk:\n  unknown_typo: 123\n")
    p.write_text(text, encoding="utf-8")

    loaded = load_config(str(p))
    assert loaded.capital == 250000.0
    assert loaded.trading.style == "intraday"
    assert loaded.data.interval == "15m"


def test_parse_holdings_handles_valid_and_malformed_input():
    parsed = parse_holdings("reliance:10, TCS.NS:5, INFY:abc, , HDFCBANK")
    assert parsed == {
        "RELIANCE.NS": {"qty": 10},
        "TCS.NS": {"qty": 5},
        "INFY.NS": {"qty": 1},
        "HDFCBANK.NS": {"qty": 1},
    }


def test_csv_cache_roundtrip_and_ttl(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(cache, "_PRUNED", True)
    df = make_ohlcv(n=10, seed=99)
    cache.save("TEST.NS_1d_10", df)
    loaded = cache.load("TEST.NS_1d_10", ttl_minutes=60)
    assert loaded is not None and len(loaded) == 10
    assert list(loaded.columns) == list(df.columns)


def test_market_calendar_2026_and_2027_holidays():
    assert is_trading_day(datetime(2026, 1, 26)) is False  # Republic Day 2026
    assert is_trading_day(datetime(2027, 1, 26)) is False  # Republic Day 2027
    assert is_trading_day(datetime(2027, 3, 22)) is False  # Holi 2027
    assert is_trading_day(datetime(2027, 1, 27)) is True   # Regular Wednesday


def test_resize_recommendations_scales_with_capital():
    from src.advisory.advisor import resize_recommendations

    cfg = apply_style_defaults(Config(), "swing")
    df = make_ohlcv(n=260, trend=0.003, noise=0.007, start=200.0, seed=15)
    res = Advisor(cfg, FakeProvider({"TEST.NS": df}), get_strategy("swing")).recommend(
        symbols=["TEST.NS"], capital=100000.0,
    )
    assert len(res.buys) == 1
    orig = res.buys[0]

    smaller = resize_recommendations(res.buys, 20000.0, cfg, "swing")
    assert len(smaller) == 1
    assert smaller[0].quantity < orig.quantity
    assert smaller[0].expected_profit < orig.expected_profit
    assert smaller[0].investment <= 20000.0 * (cfg.risk.max_alloc_pct / 100.0) + 1e-6

    full = resize_recommendations(res.buys, 10000.0, cfg, "swing", full_capital=True)
    assert len(full) == 1
    assert full[0].quantity == int(10000.0 // full[0].price)
    assert full[0].investment <= 10000.0
    assert full[0].investment > 10000.0 - full[0].price


def test_snapshot_cache_does_not_collide_for_equal_length_stocks():
    df_a = make_ohlcv(n=250, start=100.0, seed=1)
    df_b = make_ohlcv(n=250, start=900.0, seed=2)
    strat = get_strategy("swing")
    strat.score(df_a)
    snap_b = strat.indicator_snapshot(df_b)
    assert snap_b["ema20"] > 500.0  # must reflect df_b, not cached df_a
