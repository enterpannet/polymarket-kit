import json
from datetime import datetime, timedelta, timezone

import pytest

from src import journal
from src.dashboard import build_state, fetch_marks
from src.journal import init_db, connect

NOW = datetime(2026, 8, 24, 12, 0, tzinfo=timezone.utc)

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
def conn():
    c = connect(":memory:")
    init_db(c)
    yield c
    c.close()


def seed_position(conn, shares=2.0, avg=0.50, token="111"):
    return journal.open_position(conn, {
        "mode": "paper", "condition_id": "0xc1", "question": "Will X?",
        "token_id": token, "outcome": "YES", "shares": shares,
        "avg_price": avg, "opened_at":
            (NOW - timedelta(minutes=30)).isoformat(),
    })


def test_build_state_equity_and_unrealized(conn):
    journal.set_cash(conn, "paper", 8.0)
    seed_position(conn)
    state = build_state(conn, CFG, {"111": 0.55}, now=NOW)
    assert state["cash"] == pytest.approx(8.0)
    assert state["equity"] == pytest.approx(round(8.0 + 2 * 0.55, 2))
    pos = state["positions"][0]
    assert pos["mid"] == pytest.approx(0.55)
    assert pos["mark"] == pytest.approx(0.55)
    assert pos["unrealized"] == pytest.approx(round(2 * (0.55 - 0.50), 4))
    assert pos["held_seconds"] == 1800


def test_build_state_falls_back_to_avg_when_no_mark(conn):
    journal.set_cash(conn, "paper", 8.0)
    seed_position(conn)
    state = build_state(conn, CFG, {"111": None}, now=NOW)
    pos = state["positions"][0]
    assert pos["mark"] == pytest.approx(0.50)
    assert pos["unrealized"] == 0.0
    assert state["equity"] == pytest.approx(9.0)


def test_build_state_day_flags_halt(conn):
    journal.set_cash(conn, "paper", 1.0)
    anchor_day = NOW.date().isoformat()
    journal.set_day_anchor(conn, "paper", anchor_day, 10.0)
    state = build_state(conn, CFG, {}, now=NOW)
    assert state["day"]["anchor"] == pytest.approx(10.0)
    assert state["day"]["pnl_pct"] <= -0.20
    assert state["day"]["halted"] is True
    assert state["day"]["locked"] is False


def test_build_state_trades_desc_limit20(conn):
    for i in range(25):
        journal.record_trade(conn, {
            "ts": f"t{i}", "mode": "paper", "condition_id": "c",
            "question": f"Q{i}", "outcome": "YES", "action": "BUY",
            "shares": 1.0, "price": 0.5, "usd": 0.5, "realized_pnl": 0.0,
            "reason": "entry",
        })
    state = build_state(conn, CFG, {}, now=NOW)
    assert len(state["trades"]) == 20
    assert state["trades"][0]["question"] == "Q24"
    assert set(state["trades"][0].keys()) == {
        "ts", "action", "outcome", "price", "usd", "pnl", "reason", "question"}


def test_fetch_marks_caches_until_ttl(monkeypatch):
    calls = {"n": 0}

    def fake_quote(token_id):
        calls["n"] += 1
        return 0.43

    import src.dashboard as dash
    monkeypatch.setattr(dash, "_quote_token", fake_quote)
    dash._MARKS_CACHE.clear()

    m1 = fetch_marks(["t1"], cache_ttl_s=15, now=100.0)
    m2 = fetch_marks(["t1"], cache_ttl_s=15, now=110.0)
    assert m1 == m2 == {"t1": 0.43}
    assert calls["n"] == 1

    m3 = fetch_marks(["t1"], cache_ttl_s=15, now=200.0)
    assert m3 == {"t1": 0.43}
    assert calls["n"] == 2


def test_fetch_marks_quote_error_gives_none(monkeypatch):
    def boom(token_id):
        raise RuntimeError("api down")

    import src.dashboard as dash
    monkeypatch.setattr(dash, "_quote_token", boom)
    dash._MARKS_CACHE.clear()
    assert fetch_marks(["bad"], cache_ttl_s=15, now=100.0) == {"bad": None}


def test_build_server_binds_ephemeral_port(tmp_path):
    import threading
    import urllib.request

    from src.dashboard import build_server

    db = tmp_path / "ui.db"
    httpd = build_server(CFG, str(db), port=0)
    port = httpd.server_address[1]
    assert port > 0
    worker = threading.Thread(target=httpd.serve_forever, daemon=True)
    worker.start()
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/state", timeout=10) as r:
            data = json.loads(r.read())
        assert data["cash"] == pytest.approx(10.0)
    finally:
        httpd.shutdown()
