"""Settings API endpoints for the dashboard.

GET  /api/config  -> returns current config (no secrets), live-allowed flag,
                     passphrase-required flag, and the current mode.
POST /api/config  -> accepts a partial patch; on success the new config is
                     written to disk atomically and the bot is restarted by
                     touching the STOP sentinel + clearing the lock, so the
                     supervisor picks it back up within ~5 minutes.

Live mode requires the caller to send ``passphrase``, which must match the
env var ``DASHBOARD_PASSPHRASE``. There is intentionally NO default — the
endpoint refuses the live-mode change unless the env var is set, to avoid
hard-coding a fallback that could end up in version control.
"""

import json
import os
import secrets
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler

# ---- schema -----------------------------------------------------------------

# Every key the UI is allowed to edit. Anything not in here is silently ignored.
EDITABLE_KEYS = [
    "mode",
    "poll_interval_seconds",
    "max_position_pct",
    "max_open_positions",
    "daily_loss_cap_pct",
    "daily_profit_lock_pct",
    "lookback_minutes",
    "entry_threshold_cents",
    "max_entry_price_cents",
    "max_spread_cents",
    "stop_loss_cents",
    "take_profit_cents",
    "max_hold_hours",
    "min_order_usd",
    "slippage_bps",
    "min_volume_24hr",
    "min_liquidity",
    "scan_limit_per_cycle",
    "tick_size",
]

# Light per-key validation: (key, type, allowed values or min/max)
VALIDATORS = {
    "mode":                lambda v: v in ("paper", "live"),
    "poll_interval_seconds": lambda v: isinstance(v, (int, float)) and 5 <= v <= 600,
    "max_position_pct":    lambda v: isinstance(v, (int, float)) and 0.01 <= v <= 1.0,
    "max_open_positions":  lambda v: isinstance(v, int) and 1 <= v <= 50,
    "daily_loss_cap_pct":  lambda v: isinstance(v, (int, float)) and 0.01 <= v <= 1.0,
    "daily_profit_lock_pct": lambda v: isinstance(v, (int, float)) and 0.01 <= v <= 5.0,
    "lookback_minutes":    lambda v: isinstance(v, int) and 1 <= v <= 240,
    "entry_threshold_cents": lambda v: isinstance(v, (int, float)) and 0.1 <= v <= 50,
    "max_entry_price_cents": lambda v: isinstance(v, (int, float)) and 0.5 <= v <= 0.99,
    "max_spread_cents":    lambda v: isinstance(v, (int, float)) and 0.01 <= v <= 20,
    "stop_loss_cents":     lambda v: isinstance(v, (int, float)) and 0.1 <= v <= 50,
    "take_profit_cents":   lambda v: isinstance(v, (int, float)) and 0.1 <= v <= 50,
    "max_hold_hours":      lambda v: isinstance(v, (int, float)) and 0.1 <= v <= 168,
    "min_order_usd":       lambda v: isinstance(v, (int, float)) and 0.5 <= v <= 1000,
    "slippage_bps":        lambda v: isinstance(v, int) and 0 <= v <= 2000,
    "min_volume_24hr":     lambda v: isinstance(v, (int, float)) and 0 <= v <= 1e9,
    "min_liquidity":       lambda v: isinstance(v, (int, float)) and 0 <= v <= 1e9,
    "scan_limit_per_cycle": lambda v: isinstance(v, int) and 1 <= v <= 500,
    "tick_size":           lambda v: isinstance(v, (int, float)) and 0.001 <= v <= 1,
}


# ---- helpers ----------------------------------------------------------------

def _default_passphrase() -> str | None:
    """Return the configured passphrase, or None if not set.

    No fallback is provided: callers must require an explicit env var so a
    misconfigured deployment never accepts a hard-coded password.
    """
    return os.environ.get("DASHBOARD_PASSPHRASE")


def _live_allowed_via_env() -> bool:
    """ALLOW_LIVE=true in the .env file must be present for live mode."""
    env_path = os.environ.get("POLYMARKET_ENV_PATH", "bot/.env")
    if not os.path.isabs(env_path):
        env_path = os.path.join(os.getcwd(), env_path)
    try:
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("ALLOW_LIVE="):
                    return line.split("=", 1)[1].strip().lower() == "true"
    except OSError:
        pass
    return False


def read_config(path: str) -> dict:
    """Read JSON config from disk (fallback to defaults if missing)."""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def write_config_atomic(path: str, cfg: dict) -> None:
    """Write config to a temp file then rename — survives crashes mid-write."""
    tmp = f"{path}.{secrets.token_hex(4)}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def request_restart(root) -> None:
    """Tell the supervisor to restart the bot on its next tick.

    Strategy: clear bot.lock so the supervisor doesn't think the bot is alive,
    and write STOP so the bot's main loop (if it's still up) will exit cleanly
    within ~30s. The supervisor detects the missing bot within one cycle (5m).
    """
    try:
        lock = os.path.join(str(root), "bot.lock")
        if os.path.exists(lock):
            os.unlink(lock)
    except OSError:
        pass
    try:
        stop = os.path.join(str(root), "STOP")
        with open(stop, "w", encoding="utf-8") as f:
            f.write("settings-saved " + datetime.utcnow().isoformat() + "Z\n")
    except OSError:
        pass


# ---- request handlers -------------------------------------------------------

def handle_get_config(handler: BaseHTTPRequestHandler, config_path: str) -> None:
    """GET /api/config — returns current config + safety metadata."""
    cfg = read_config(config_path)
    payload = {
        "config": {k: cfg.get(k) for k in EDITABLE_KEYS if k in cfg},
        "mode":   cfg.get("mode", "paper"),
        "live_allowed": _live_allowed_via_env(),
        "passphrase_required": True,
        "restart_on_save":   True,
        "saved_at":          cfg.get("_saved_at"),
    }
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(200)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def handle_post_config(handler: BaseHTTPRequestHandler, config_path: str, root) -> None:
    """POST /api/config — apply partial patch.

    Body JSON:
      {
        "patch":    { "key": value, ... },
        "passphrase": "...",   # required iff mode flips to "live"
      }
    """
    try:
        length = int(handler.headers.get("Content-Length", "0"))
        body_raw = handler.rfile.read(length) if length > 0 else b"{}"
        body = json.loads(body_raw.decode("utf-8"))
    except (ValueError, json.JSONDecodeError) as exc:
        _json(handler, 400, {"error": f"bad json: {exc!r}"})
        return

    patch = body.get("patch") or {}
    passphrase = (body.get("passphrase") or "").strip()
    if not isinstance(patch, dict):
        _json(handler, 400, {"error": "patch must be an object"})
        return

    current = read_config(config_path)
    wants_live = patch.get("mode", current.get("mode")) == "live"

    # ---- safety checks --------------------------------------------------
    errors = []
    applied = {}

    for key, value in patch.items():
        if key not in EDITABLE_KEYS:
            errors.append(f"unknown key: {key}")
            continue
        validator = VALIDATORS.get(key)
        if validator and not validator(value):
            errors.append(f"invalid value for {key}: {value!r}")
            continue
        applied[key] = value

    if wants_live:
        if not _live_allowed_via_env():
            errors.append("ALLOW_LIVE=false in .env — set ALLOW_LIVE=true first")
        expected = _default_passphrase()
        if not expected:
            errors.append(
                "server has no DASHBOARD_PASSPHRASE configured — "
                "set it before enabling live mode"
            )
        elif not passphrase or passphrase != expected:
            errors.append("passphrase required (and incorrect) for live mode")

    if errors:
        _json(handler, 400, {"error": "validation failed", "details": errors})
        return

    # ---- apply ----------------------------------------------------------
    current.update(applied)
    current["_saved_at"] = datetime.utcnow().isoformat() + "Z"
    try:
        write_config_atomic(config_path, current)
    except OSError as exc:
        _json(handler, 500, {"error": f"write failed: {exc!r}"})
        return

    # Restart off the main thread — handler must return promptly.
    threading.Thread(
        target=request_restart, args=(root,), daemon=True,
    ).start()

    _json(handler, 200, {
        "ok": True,
        "applied": applied,
        "restart_in": "up to 5 minutes (supervisor detects within ~30s)"
    })


def _json(handler: BaseHTTPRequestHandler, code: int, payload: dict) -> None:
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)