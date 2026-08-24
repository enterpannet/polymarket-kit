import json
from datetime import datetime, timedelta, timezone

import pytest

from src import journal
from src.bankroll import Bankroll
from src.paper_broker import PaperBroker
from src.risk import RiskManager
from src.runner import Runner

NOW = datetime(2026, 8, 24, 12, 0, tzinfo=timezone.utc)

CFG = {
    "mode": "paper", "paper_starting_balance": 10.0,
    "max_position_pct": 0.50, "max_open_positions": 3,
    "min_order_usd": 1.0, "tick_size": 0.01,
    "daily_loss_cap_pct": 0.20, "daily_profit_lock_pct": 0.30,
    "lookback_minutes": 10, "entry_threshold_cents": 3.0,
    "max_entry_price_cents": 90.0, "max_spread_cents": 2.0,
    "stop_loss_cents": 3.0, "take_profit_cents": 4.0, "max_hold_hours": 6,
    "slippage_bps": 0, "universe_size": 5, "scan_limit_per_cycle": 5,
    "stale_history_seconds": 900, "universe_refresh_cycles": 15,
    "poll_interval_seconds": 60,
    "min_volume_24hr": 10000, "min_liquidity": 5000,
}


class FakeApis:
    def __init__(self, price=0.55):
        self.price = price
        self.flat = False

    def fetch_markets(self, limit=100):
        return [{
            "conditionId": "0xc1", "question": "Up?",
            "outcomes": json.dumps(["YES", "NO"]),
            "clobTokenIds": json.dumps(["111", "222"]),
            "volume24hr": 50000.0, "liquidityNum": 9000.0,
            "endDate": "2026-12-31T00:00:00Z",
        }]

    def get_book(self, token_id):
        p = self.price
        return {
            "bids": [{"price": f"{p - 0.01:.2f}", "size": "100"}],
            "asks": [{"price": f"{p:.2f}", "size": "100"}],
        }

    def get_prices_history(self, token_id):
        base = int(NOW.timestamp())
        if self.flat:
            return [{"t": base - 600, "p": 0.55}, {"t": base, "p": 0.55}]
        return [
            {"t": base - 600, "p": 0.50},
            {"t": base, "p": self.price},
        ]


@pytest.fixture()
def parts(tmp_path):
    conn = journal.connect(str(tmp_path / "t.db"))
    journal.init_db(conn)
    parts = {
        "conn": conn, "broker": PaperBroker(conn, "paper", CFG),
        "apis": FakeApis(), "risk": RiskManager(CFG, root=tmp_path),
        "bankroll": Bankroll(conn, "paper", CFG), "tmp_path": tmp_path,
    }
    yield parts
    conn.close()


def make_runner(parts):
    return Runner(CFG, parts["conn"], parts["broker"], parts["apis"],
                  parts["risk"], parts["bankroll"])


def test_first_cycle_opens_momentum_position(parts):
    logs = make_runner(parts).cycle_once(NOW)
    assert journal.count_open(parts["conn"], "paper") == 1
    assert any("BUY" in ln for ln in logs)


def test_take_profit_closes_position(parts):
    r = make_runner(parts)
    r.cycle_once(NOW)
    parts["apis"].flat = True
    parts["apis"].price = 0.62
    logs = r.cycle_once(NOW + timedelta(minutes=1))
    assert journal.count_open(parts["conn"], "paper") == 0
    assert any("tp" in ln for ln in logs)
    assert parts["broker"].cash() > 10.0


def test_stop_loss_closes_position(parts):
    r = make_runner(parts)
    r.cycle_once(NOW)
    parts["apis"].flat = True
    parts["apis"].price = 0.49
    logs = r.cycle_once(NOW + timedelta(minutes=1))
    assert journal.count_open(parts["conn"], "paper") == 0
    assert any("sl" in ln for ln in logs)


def test_time_stop_closes_old_position(parts):
    r = make_runner(parts)
    r.cycle_once(NOW)
    logs = r.cycle_once(NOW + timedelta(hours=7))
    assert journal.count_open(parts["conn"], "paper") == 0
    assert any("time_stop" in ln for ln in logs)


def test_stop_file_flattens_and_skips(parts):
    r = make_runner(parts)
    r.cycle_once(NOW)
    (parts["tmp_path"] / "STOP").write_text("", encoding="utf-8")
    parts["risk"] = RiskManager(CFG, root=parts["tmp_path"])
    r2 = Runner(CFG, parts["conn"], parts["broker"], parts["apis"],
                parts["risk"], parts["bankroll"])
    logs = r2.cycle_once(NOW + timedelta(minutes=1))
    assert journal.count_open(parts["conn"], "paper") == 0
    assert any("STOP" in ln for ln in logs)


def test_daily_loss_halt_flattens(parts):
    r = make_runner(parts)
    r.cycle_once(NOW)
    journal.set_cash(parts["conn"], "paper", 1.0)
    parts["apis"].price = 0.40
    logs = r.cycle_once(NOW + timedelta(minutes=1))
    assert journal.count_open(parts["conn"], "paper") == 0
    assert any("halt" in ln.lower() for ln in logs)


def test_scan_window_rotates_through_universe(parts):
    r = make_runner(parts)
    r.refresh_universe(NOW)
    r.universe = [{"condition_id": f"c{i}"} for i in range(5)]
    r.cfg = dict(r.cfg, scan_limit_per_cycle=2)
    seen = []
    for _ in range(3):
        window = r._scan_window()
        seen.extend(m["condition_id"] for m in window)
    assert seen[:5] == ["c0", "c1", "c2", "c3", "c4"]
    assert len(seen) == 6
    assert seen[5] == "c0"


def test_cycle_log_has_summary_line(parts):
    logs = make_runner(parts).cycle_once(NOW)
    summary = [ln for ln in logs if ln.startswith("cycle 1 |")]
    assert len(summary) == 1
    assert "eq $10.00" in summary[0]
    assert "day +0.0%" in summary[0]
    assert "scanned" in summary[0]


def test_status_lines_offline(parts):
    r = make_runner(parts)
    r.cycle_once(NOW)
    lines = r.status_lines()
    assert any("equity" in ln.lower() for ln in lines)
