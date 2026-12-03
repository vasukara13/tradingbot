"""Tests for strategies and the score->position framework."""
import numpy as np

from src.strategies.base import Action, SignalResult, positions_from_score
from src.strategies.registry import available_strategies, get_strategy
import pandas as pd


def test_positions_from_score_hysteresis():
    score = pd.Series([0.0, 0.3, 0.1, -0.1, -0.3, 0.0])
    pos = positions_from_score(score, upper=0.2, lower=-0.2, long_only=True)
    # Enter long at 0.3, hold through 0.1 and -0.1, exit at -0.3, stay flat.
    assert list(pos) == [0.0, 1.0, 1.0, 1.0, 0.0, 0.0]


def test_all_strategies_produce_valid_positions(trending_df):
    for name in available_strategies():
        strat = get_strategy(name)
        pos = strat.generate_positions(trending_df)
        assert len(pos) == len(trending_df)
        assert set(pos.unique()).issubset({-1.0, 0.0, 1.0})


def test_latest_returns_signalresult(trending_df):
    for name in available_strategies():
        res = get_strategy(name).latest(trending_df)
        assert isinstance(res, SignalResult)
        assert res.action in (Action.BUY, Action.SELL, Action.HOLD)
        assert 0.0 <= res.confidence <= 1.0
        assert -1.0 <= res.score <= 1.0


def test_trend_strategy_goes_long_in_uptrend(trending_df):
    # A persistent uptrend should have the MA-crossover long by the end.
    pos = get_strategy("ma_crossover").generate_positions(trending_df)
    assert pos.iloc[-1] == 1.0


def test_ensemble_score_in_range(trending_df):
    score = get_strategy("ensemble").score(trending_df)
    valid = score.dropna()
    assert (valid >= -1.0).all() and (valid <= 1.0).all()
