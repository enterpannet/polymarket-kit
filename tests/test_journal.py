import sqlite3

import pytest

from src import journal


@pytest.fixture()
def conn():
    c = journal.connect(":memory:")
    journal.init_db(c)
    yield c
    c.close()


def test_cash_roundtrip(conn):
    assert journal.get_cash(conn, "paper") is None
    journal.set_cash(conn, "paper", 10.0)
    assert journal.get_cash(conn, "paper") == 10.0
    journal.set_cash(conn, "paper", 7.25)
    assert journal.get_cash(conn, "paper") == 7.25


def test_open_list_close_position(conn):
    pid = journal.open_position(conn, {
        "mode": "paper", "condition_id": "0xc1", "question": "Q?",
        "token_id": "111", "outcome": "YES", "shares": 2.0, "avg_price": 0.50,
    })
    rows = journal.list_open(conn, "paper")
    assert len(rows) == 1
    assert rows[0]["status"] == "open"
    assert journal.count_open(conn, "paper") == 1

    pnl = journal.close_position(conn, pid, exit_price=0.58,
                                 reason="tp", ts="2026-08-24T00:00:00+00:00")
    assert abs(pnl - 0.16) < 1e-9
    assert journal.count_open(conn, "paper") == 0
    closed = conn.execute("SELECT * FROM positions WHERE id=?",
                          (pid,)).fetchone()
    assert closed["status"] == "closed"
    assert closed["realized_pnl"] == pytest.approx(0.16)


def test_close_missing_position_raises(conn):
    with pytest.raises(sqlite3.OperationalError):
        journal.close_position(conn, 999, 0.5, "x", "ts")


def test_trades_recorded(conn):
    journal.record_trade(conn, {
        "ts": "t1", "mode": "paper", "condition_id": "0xc1", "question": "Q?",
        "outcome": "YES", "action": "BUY", "shares": 2.0, "price": 0.5,
        "usd": 1.0, "realized_pnl": 0.0, "reason": "momentum_up",
    })
    n = conn.execute("SELECT COUNT(*) c FROM trades").fetchone()["c"]
    assert n == 1


def test_day_anchor(conn):
    assert journal.get_day_anchor(conn, "paper", "2026-08-24") is None
    journal.set_day_anchor(conn, "paper", "2026-08-24", 10.0)
    journal.set_day_anchor(conn, "paper", "2026-08-24", 10.0)
    assert journal.get_day_anchor(conn, "paper", "2026-08-24") == 10.0
