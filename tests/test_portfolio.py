"""Tests for portfolio accounting, costs and risk sizing."""
import pytest

from src.portfolio.broker_sim import CostModel
from src.portfolio.portfolio import Portfolio
from src.portfolio.risk import (RiskParams, position_size, stop_loss_price,
                                target_price)


def test_cost_model_fill_price_direction():
    cm = CostModel(slippage_bps=10)
    assert cm.fill_price("BUY", 100.0) > 100.0
    assert cm.fill_price("SELL", 100.0) < 100.0


def test_cost_model_charges_positive():
    cm = CostModel(segment="delivery")
    assert cm.charges("BUY", 100.0, 100) > 0
    intraday = CostModel(segment="intraday")
    assert intraday.charges("SELL", 100.0, 100) > 0


def test_buy_reduces_cash_and_tracks_position():
    pf = Portfolio(100000, CostModel(slippage_bps=0, segment="delivery"))
    assert pf.buy("TEST.NS", 10, 100.0)
    assert pf.cash < 100000
    assert "TEST.NS" in pf.positions
    assert pf.positions["TEST.NS"].quantity == 10


def test_insufficient_cash_rejected():
    pf = Portfolio(500)
    assert pf.buy("TEST.NS", 100, 100.0) is False
    assert not pf.positions


def test_sell_realizes_profit():
    pf = Portfolio(100000, CostModel(slippage_bps=0, segment="delivery"))
    pf.buy("TEST.NS", 10, 100.0)
    pf.sell("TEST.NS", 10, 150.0)
    assert "TEST.NS" not in pf.positions
    assert pf.realized_pnl > 0
    # Roughly (150-100)*10 minus charges.
    assert 400 < pf.realized_pnl < 500


def test_total_equity_valuation():
    pf = Portfolio(100000, CostModel(slippage_bps=0, segment="delivery"))
    pf.buy("TEST.NS", 10, 100.0)
    eq = pf.total_equity({"TEST.NS": 120.0})
    assert eq > 100000  # unrealized gain


def test_position_size_respects_risk_and_allocation():
    risk = RiskParams(risk_per_trade_pct=1.0, stop_loss_pct=5.0, max_alloc_pct=20.0)
    # risk-based: 1000 / (100*0.05) = 200 ; alloc: 20000/100 = 200 -> 200
    assert position_size(100000, 100.0, risk) == 200
    # Tighten allocation to 10% -> 100 shares cap.
    risk.max_alloc_pct = 10.0
    assert position_size(100000, 100.0, risk) == 100


def test_stop_and_target_prices():
    risk = RiskParams(stop_loss_pct=5.0, target_pct=10.0)
    assert stop_loss_price(100.0, risk) == pytest.approx(95.0)
    assert target_price(100.0, risk) == pytest.approx(110.0)
