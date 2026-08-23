import pytest

from src.signals import evaluate, price_change_cents

CFG = {
    "lookback_minutes": 10,
    "entry_threshold_cents": 3.0,
    "max_entry_price_cents": 90.0,
    "max_spread_cents": 2.0,
    "stale_history_seconds": 900,
}

NOW = 1_756_000_000


def hist(pairs):
    return [{"t": NOW - 60 * i, "p": p} for p, i in pairs]


def rising_history():
    return hist([(0.50, 9), (0.50, 8), (0.51, 7), (0.52, 6),
                 (0.54, 5), (0.55, 4), (0.55, 3), (0.55, 2),
                 (0.56, 1), (0.57, 0)])


def test_rising_history_delta_positive():
    h = hist([(0.50, 10), (0.52, 5), (0.55, 0)])
    assert price_change_cents(h, 600, now_ts=NOW) == pytest.approx(5.0)


def test_flat_history_holds():
    flat = hist([(0.50, 10), (0.50, 5), (0.50, 0)])
    sig = evaluate(flat, 0.50, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"


def test_rising_triggers_buy_yes():
    sig = evaluate(rising_history(), 0.57, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "buy"
    assert sig["buy_outcome"] == "YES"


def test_falling_triggers_buy_no():
    falling = hist([(0.57, 10), (0.55, 5), (0.53, 0)])
    sig = evaluate(falling, 0.47, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "buy"
    assert sig["buy_outcome"] == "NO"


def test_too_thin_move_holds():
    small = hist([(0.55, 10), (0.56, 5), (0.57, 0)])
    sig = evaluate(small, 0.57, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"


def test_wide_spread_blocks():
    sig = evaluate(rising_history(), 0.57, 3.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"
    assert "spread" in sig["reason"]


def test_high_entry_price_blocks_yes():
    sig = evaluate(rising_history(), 0.95, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"


def test_stale_history_blocks():
    old = [{"t": NOW - 3600, "p": 0.50}, {"t": NOW - 3000, "p": 0.57}]
    sig = evaluate(old, 0.57, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"
    assert "stale" in sig["reason"]


def test_short_history_holds():
    sig = evaluate([{"t": NOW, "p": 0.5}], 0.5, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"


def test_no_price_data_holds():
    sig = evaluate(rising_history(), None, None, CFG, now_ts=NOW)
    assert sig["action"] == "hold"
