import json

from src.config import DEFAULTS, load_config


def test_defaults_when_no_file(tmp_path):
    cfg = load_config(str(tmp_path / "missing.json"))
    assert cfg["mode"] == "paper"
    assert cfg["max_position_pct"] == 0.10


def test_file_overrides_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"max_position_pct": 0.25}), encoding="utf-8")
    cfg = load_config(str(p))
    assert cfg["max_position_pct"] == 0.25
    assert cfg["mode"] == "paper"


def test_defaults_are_complete():
    required = {
        "mode", "poll_interval_seconds", "universe_refresh_cycles",
        "paper_starting_balance", "max_position_pct", "max_open_positions",
        "daily_loss_cap_pct", "daily_profit_lock_pct", "lookback_minutes",
        "entry_threshold_cents", "max_entry_price_cents", "max_spread_cents",
        "stop_loss_cents", "take_profit_cents", "max_hold_hours",
        "min_order_usd", "slippage_bps", "min_volume_24hr", "min_liquidity",
        "universe_size", "scan_limit_per_cycle", "stale_history_seconds",
        "tick_size", "ui_port", "ui_autostart",
    }
    assert required == set(DEFAULTS.keys())
