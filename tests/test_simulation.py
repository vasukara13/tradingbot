"""Tests for the simulation engine and advisory engine (offline)."""
from src.advisory.advisor import Advisor
from src.simulation.paper_engine import SimulationEngine
from src.strategies.registry import get_strategy


def test_simulation_runs_and_reports(base_config, fake_provider):
    engine = SimulationEngine(base_config, fake_provider, get_strategy("ma_crossover"))
    result = engine.run_replay(symbols=["UP1.NS", "UP2.NS", "DOWN1.NS"],
                               interval="1d", lookback_days=730)
    assert len(result.equity_curve) > 0
    assert "total_pnl" in result.summary
    assert "total_return_pct" in result.metrics
    # Equity should start near the configured capital.
    assert abs(result.equity_curve.iloc[0] - base_config.capital) < base_config.capital


def test_simulation_trend_following_profits_on_uptrends(base_config, fake_provider):
    # Only uptrending names -> a trend follower should end up ahead.
    engine = SimulationEngine(base_config, fake_provider, get_strategy("ma_crossover"))
    result = engine.run_replay(symbols=["UP1.NS", "UP2.NS"], interval="1d")
    assert result.summary["total_equity"] > base_config.capital


def test_advisory_only_recommends_positive_score(base_config, fake_provider):
    advisor = Advisor(base_config, fake_provider, get_strategy("ma_crossover"))
    result = advisor.recommend(symbols=["UP1.NS", "UP2.NS", "DOWN1.NS"])
    buy_syms = {r.symbol for r in result.buys}
    # Uptrend names should surface; the downtrend name should not be a BUY.
    assert "DOWN1.NS" not in buy_syms
    assert all(r.score >= 0 for r in result.buys)
    for r in result.buys:
        assert r.quantity > 0
        assert r.stop_loss < r.price < r.target


def test_advisory_generates_sell_for_bearish_holding(base_config, fake_provider):
    advisor = Advisor(base_config, fake_provider, get_strategy("ma_crossover"))
    holdings = {"DOWN1.NS": {"qty": 10, "stop_loss": 90.0, "target": 130.0}}
    result = advisor.recommend(symbols=["DOWN1.NS"], current_holdings=holdings)
    assert any(r.symbol == "DOWN1.NS" for r in result.sells)
