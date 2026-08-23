import pytest

from src.clob_api import best_bid_ask, midpoint, spread_cents


BOOK = {
    "bids": [{"price": "0.41", "size": "50"}, {"price": "0.44", "size": "10"}],
    "asks": [{"price": "0.47", "size": "30"}, {"price": "0.46", "size": "5"}],
}


def test_best_bid_ask_picks_extremes():
    bid, ask = best_bid_ask(BOOK)
    assert bid == 0.44
    assert ask == 0.46


def test_empty_side_returns_none():
    bid, ask = best_bid_ask({"bids": [], "asks": []})
    assert bid is None and ask is None


def test_midpoint():
    assert midpoint(0.44, 0.46) == pytest.approx(0.45)
    assert midpoint(None, 0.46) is None


def test_spread_cents():
    assert spread_cents(0.44, 0.46) == pytest.approx(2.0)
    assert spread_cents(None, 0.46) is None
