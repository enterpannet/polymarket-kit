import json

DEFAULTS = {
    "mode": "paper",
    "poll_interval_seconds": 30,
    "universe_refresh_cycles": 15,
    "paper_starting_balance": 10.0,
    "max_position_pct": 0.10,
    "max_open_positions": 3,
    "daily_loss_cap_pct": 0.20,
    "daily_profit_lock_pct": 0.30,
    "lookback_minutes": 10,
    "entry_threshold_cents": 2.0,
    "max_entry_price_cents": 90.0,
    "max_spread_cents": 3.0,
    "stop_loss_cents": 3.0,
    "take_profit_cents": 4.0,
    "max_hold_hours": 6,
    "min_order_usd": 1.0,
    "slippage_bps": 50,
    "min_volume_24hr": 10000,
    "min_liquidity": 5000,
    "universe_size": 120,
    "scan_limit_per_cycle": 20,
    "stale_history_seconds": 900,
    "tick_size": 0.01,
    "ui_port": 8500,
    "ui_autostart": True,
}


def load_config(path: str = "config.json") -> dict:
    cfg = dict(DEFAULTS)
    try:
        with open(path, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        pass
    return cfg
