"""Headless smoke & interaction tests for the Streamlit pages (offline)."""
from pathlib import Path
from unittest.mock import patch

import pytest

from conftest import FakeProvider, make_ohlcv

try:
    from streamlit.testing.v1 import AppTest
    HAS_APPTEST = True
except Exception:  # pragma: no cover
    HAS_APPTEST = False

ROOT = Path(__file__).resolve().parents[1]
PAGES = [
    ROOT / "app" / "dashboard.py",
    ROOT / "app" / "pages" / "1_Config.py",
    ROOT / "app" / "pages" / "2_Simulation.py",
    ROOT / "app" / "pages" / "4_Backtest.py",
]


@pytest.mark.skipif(not HAS_APPTEST, reason="streamlit AppTest unavailable")
@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_page_renders_without_exception(page):
    at = AppTest.from_file(str(page), default_timeout=60)
    at.run()
    assert not at.exception, f"{page.name} raised: {at.exception}"


@pytest.mark.skipif(not HAS_APPTEST, reason="streamlit AppTest unavailable")
def test_backtest_page_click_runs_without_error():
    fake_data = {
        "RELIANCE.NS": make_ohlcv(n=260, trend=0.002, seed=1),
        "TCS.NS": make_ohlcv(n=260, trend=0.001, seed=2),
    }
    provider = FakeProvider(fake_data)
    with patch("src.data.provider.get_provider", return_value=provider), \
         patch("app.common.get_universe", return_value=["RELIANCE.NS", "TCS.NS"]):
        at = AppTest.from_file(str(ROOT / "app" / "pages" / "4_Backtest.py"), default_timeout=60)
        at.run()
        at.button[0].click().run()
        assert not at.exception, f"4_Backtest click raised: {at.exception}"
        assert not at.error, f"4_Backtest errors: {[e.value for e in at.error]}"


@pytest.mark.skipif(not HAS_APPTEST, reason="streamlit AppTest unavailable")
def test_dashboard_finder_click_shows_picks():
    fake_data = {
        "RELIANCE.NS": make_ohlcv(n=260, trend=0.003, noise=0.007, start=200.0, seed=5),
        "INFY.NS": make_ohlcv(n=260, trend=-0.003, noise=0.007, start=1500.0, seed=6),
    }
    provider = FakeProvider(fake_data)
    with patch("src.data.provider.get_provider", return_value=provider), \
         patch("src.data.universe.get_universe", return_value=["RELIANCE.NS", "INFY.NS"]):
        at = AppTest.from_file(str(ROOT / "app" / "dashboard.py"), default_timeout=60)
        at.run()
        at.number_input[0].set_value(100000.0).run()
        at.button[0].click().run()
        assert not at.exception, f"dashboard scan raised: {at.exception}"
        assert len(at.dataframe) >= 1
        qty_100k = int(at.dataframe[0].value["Qty"].iloc[0])

        # Changing capital updates displayed Qty immediately without re-scanning.
        at.number_input[0].set_value(20000.0).run()
        assert not at.exception, f"dashboard resize raised: {at.exception}"
        qty_20k = int(at.dataframe[0].value["Qty"].iloc[0])
        assert 0 < qty_20k < qty_100k
