import pytest

from src import journal
from src.bankroll import Bankroll

CFG = {
    "mode": "paper",
    "paper_starting_balance": 10.0,
    "max_position_pct": 0.10,
    "min_order_usd": 1.0,
    "tick_size": 0.01,
    "daily_loss_cap_pct": 0.20,
    "daily_profit_lock_pct": 0.30,
}


@pytest.fixture()
def br():
    conn = journal.connect(":memory:")
    journal.init_db(conn)
    b = Bankroll(conn, "paper", CFG)
    yield b
    conn.close()


def test_seeds_starting_balance(br):
    assert br.cash() == pytest.approx(10.0)


def test_no_reseed_after_set(br, tmp_path):
    br.set_cash(4.0)
    conn2 = journal.connect(":memory:")
    journal.init_db(conn2)
    b2 = Bankroll(br.conn, "paper", CFG)
    assert b2.cash() == pytest.approx(4.0)
    conn2.close()


def test_equity_includes_marks(br):
    br.set_cash(5.0)
    assert br.equity(2.5) == pytest.approx(7.5)


@pytest.mark.parametrize("equity,expected", [
    (10.0, 1.0),
    (53.27, 5.32),
    (12.0, 1.20),
    (105.0, 10.50),
])
def test_position_size_floor_tick(br, equity, expected):
    assert br.position_size(equity) == pytest.approx(expected)


def test_position_size_zero_below_min(br):
    assert br.position_size(5.0) == 0.0


def test_position_size_never_above_equity(br):
    big_cfg = dict(CFG, max_position_pct=0.9)
    b = Bankroll(br.conn, "paper", big_cfg)
    assert b.position_size(2.00) == pytest.approx(1.80)


def test_ensure_anchor_first_then_keep(br):
    a1 = br.ensure_anchor("2026-08-24", 12.0)
    assert a1 == pytest.approx(12.0)
    a2 = br.ensure_anchor("2026-08-24", 99.0)
    assert a2 == pytest.approx(12.0)


def test_daily_pnl_pct(br):
    assert br.daily_pnl_pct(11.0, 10.0) == pytest.approx(0.10)
    assert br.daily_pnl_pct(8.0, 10.0) == pytest.approx(-0.20)


def test_daily_pnl_bad_anchor_is_halted(br):
    assert br.daily_pnl_pct(5.0, 0.0) == pytest.approx(-1.0)


def test_halt_and_lock_flags(br):
    assert br.is_halted(-0.20) is True
    assert br.is_halted(-0.19) is False
    assert br.is_locked(0.30) is True
    assert br.is_locked(0.29) is False
