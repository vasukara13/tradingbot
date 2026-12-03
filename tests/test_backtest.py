"""Tests for the backtest engine and metrics."""
import numpy as np

from src.backtest.engine import run_backtest, run_backtest_universe
from src.backtest.metrics import compute_metrics, max_drawdown
from src.strategies.registry import get_strategy


def test_no_lookahead_positions_are_shifted(trending_df):
    strat = get_strategy("ma_crossover")
    res = run_backtest(trending_df, strat, 100000)
    raw = strat.generate_positions(trending_df).shift(1).fillna(0.0)
    assert (res.positions.values == raw.values).all()
    assert res.positions.iloc[0] == 0.0  # cannot trade on the very first bar


def test_backtest_profits_in_strong_uptrend(trending_df):
    res = run_backtest(trending_df, get_strategy("ma_crossover"), 100000,
                       slippage_bps=5)
    assert res.metrics["total_return_pct"] > 0
    assert res.equity.iloc[-1] > 100000
    # Trend follower should be holding long at the end of a persistent uptrend
    # (it may never close the position, so completed-trade count can be 0).
    assert res.positions.iloc[-1] == 1.0


def test_metrics_keys_present(trending_df):
    res = run_backtest(trending_df, get_strategy("ensemble"), 100000)
    for key in ("total_return_pct", "cagr_pct", "sharpe", "sortino",
                "max_drawdown_pct", "volatility_pct", "win_rate_pct",
                "profit_factor", "num_trades", "final_equity"):
        assert key in res.metrics


def test_max_drawdown_sign():
    import pandas as pd
    equity = pd.Series([100, 120, 90, 130], dtype=float)
    dd = max_drawdown(equity)
    assert dd < 0
    assert abs(dd - (-25.0)) < 1e-6  # 120 -> 90 is -25%


def test_universe_backtest_aggregates(synthetic_data):
    res = run_backtest_universe(
        synthetic_data, lambda: get_strategy("ma_crossover"), 300000,
        slippage_bps=5)
    assert len(res.equity) > 0
    assert "total_return_pct" in res.metrics
    assert res.initial_capital == 300000
