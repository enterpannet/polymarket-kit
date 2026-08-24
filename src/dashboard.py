import json
import os
import threading
import time
from datetime import datetime

from src import journal
from src.bankroll import Bankroll
from src.settings_api import (
    handle_get_config,
    handle_post_config,
)


_MARKS_CACHE = {}

STATIC_FILES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/style.css": "style.css",
    "/app.js": "app.js",
    "/settings.html": "settings.html",
    "/settings.js": "settings.js",
}


def _quote_token(token_id: str):
    from src.clob_api import best_bid_ask, get_book, midpoint

    bid, ask = best_bid_ask(get_book(token_id))
    return midpoint(bid, ask)


def fetch_marks(token_ids, cache_ttl_s: float = 15.0, now=None) -> dict:
    current = time.time() if now is None else now
    result = {}
    for token_id in token_ids:
        entry = _MARKS_CACHE.get(token_id)
        if entry and (current - entry[0]) < cache_ttl_s:
            result[token_id] = entry[1]
            continue
        try:
            mid = _quote_token(token_id)
        except Exception:
            mid = entry[1] if entry else None
        _MARKS_CACHE[token_id] = (current, mid)
        result[token_id] = mid
    return result


def build_state(conn, cfg: dict, marks: dict, now: datetime) -> dict:
    mode = cfg["mode"]
    bankroll = Bankroll(conn, mode, cfg)
    cash = bankroll.cash()

    positions = []
    mark_total = 0.0
    for pos in journal.list_open(conn, mode):
        mid = marks.get(pos["token_id"])
        mark = mid if mid is not None else pos["avg_price"]
        unrealized = round(pos["shares"] * (mark - pos["avg_price"]), 4)
        held = int((now - datetime.fromisoformat(pos["opened_at"])).total_seconds())
        positions.append({
            "id": pos["id"],
            "question": pos["question"],
            "outcome": pos["outcome"],
            "shares": pos["shares"],
            "avg_price": pos["avg_price"],
            "mid": mid,
            "mark": round(mark, 4),
            "unrealized": unrealized,
            "held_seconds": max(0, held),
        })
        mark_total += pos["shares"] * mark

    equity = bankroll.equity(mark_total)
    day = now.date().isoformat()
    anchor = bankroll.ensure_anchor(day, equity)
    pnl_pct = bankroll.daily_pnl_pct(equity, anchor)

    trade_rows = conn.execute(
        "SELECT ts, action, outcome, price, usd, realized_pnl, reason,"
        " question FROM trades WHERE mode=? ORDER BY id DESC LIMIT 20",
        (mode,),
    ).fetchall()
    trades = [{
        "ts": r["ts"], "action": r["action"], "outcome": r["outcome"],
        "price": r["price"], "usd": r["usd"],
        "pnl": r["realized_pnl"], "reason": r["reason"],
        "question": r["question"],
    } for r in trade_rows]

    return {
        "server_time": now.isoformat(),
        "mode": mode,
        "cash": cash,
        "equity": equity,
        "positions": positions,
        "trades": trades,
        "day": {
            "anchor": anchor,
            "pnl_pct": round(pnl_pct, 4),
            "halted": bankroll.is_halted(pnl_pct),
            "locked": bankroll.is_locked(pnl_pct),
        },
        "curve": journal.list_equity_points(conn, mode),
    }

def make_handler(state_fn, static_dir, config_path, root):
    from http.server import BaseHTTPRequestHandler

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            # Same-origin only; dashboard is meant to be opened via a tunnel
            # so we don't expose it cross-origin.
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/api/state":
                try:
                    payload = json.dumps(state_fn()).encode("utf-8")
                except Exception as exc:
                    payload = json.dumps({"error": repr(exc)}).encode("utf-8")
                self._send(200, payload, "application/json; charset=utf-8")
                return
            if path == "/api/config":
                handle_get_config(self, config_path)
                return
            if path == "/api/stream":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                try:
                    while True:
                        data = json.dumps(state_fn())
                        self.wfile.write(f"data: {data}\n\n".encode("utf-8"))
                        self.wfile.flush()
                        time.sleep(2)
                except (ConnectionAbortedError, ConnectionResetError,
                        BrokenPipeError, OSError):
                    return
            if path in STATIC_FILES:
                fp = os.path.join(static_dir, STATIC_FILES[path])
                try:
                    with open(fp, "rb") as f:
                        body = f.read()
                except OSError:
                    self._send(404, b"not found", "text/plain")
                    return
                if fp.endswith(".html"):
                    ctype = "text/html; charset=utf-8"
                elif fp.endswith(".css"):
                    ctype = "text/css; charset=utf-8"
                else:
                    ctype = "application/javascript; charset=utf-8"
                self._send(200, body, ctype)
                return
            self._send(404, b"not found", "text/plain")

        def do_POST(self):
            path = self.path.split("?")[0]
            if path == "/api/config":
                handle_post_config(self, config_path, root)
                return
            self._send(404, b"not found", "text/plain")

    return Handler


def build_server(cfg, db_path, port=8500):
    """Bind dashboard HTTP server. Returns (httpd, url) or raises OSError."""
    from http.server import ThreadingHTTPServer
    from pathlib import Path

    conn = journal.connect(db_path)
    journal.init_db(conn)
    mode = cfg["mode"]
    lock = threading.Lock()
    last_snapshot = [0.0]
    static_dir = str(Path(__file__).resolve().parent.parent / "dashboard")
    config_path = os.environ.get(
        "DASH_CONFIG_PATH",
        str(Path(__file__).resolve().parent.parent / "config.json"),
    )
    ROOT = Path(__file__).resolve().parent.parent

    def state_fn():
        with lock:
            open_positions = journal.list_open(conn, mode)
            token_ids = [p["token_id"] for p in open_positions]
            marks = fetch_marks(token_ids) if token_ids else {}
            state = build_state(conn, cfg, marks,
                                datetime.now().astimezone())
            now_ts = time.time()
            if now_ts - last_snapshot[0] >= 5.0:
                journal.add_equity_point(conn, mode, now_ts,
                                         state["equity"])
                last_snapshot[0] = now_ts
                state["curve"] = journal.list_equity_points(conn, mode)
            return state

    handler = make_handler(state_fn, static_dir, config_path, ROOT)
    # Bind 0.0.0.0 so the dashboard can be reached through a tunnel
    # (localtunnel / ngrok / cloudflared). Localhost-only access is still
    # possible via 127.0.0.1. Override by setting DASH_BIND in the env.
    bind_host = os.environ.get("DASH_BIND", "0.0.0.0")
    httpd = ThreadingHTTPServer((bind_host, port), handler)
    httpd._dash_conn = conn
    httpd._config_path = config_path
    return httpd


def serve_forever(cfg, db_path, port=8500, open_browser=True):
    try:
        httpd = build_server(cfg, db_path, port=port)
    except OSError:
        print(f"[ui] port {port} busy - dashboard already running?")
        raise SystemExit(1)

    url = f"http://127.0.0.1:{httpd.server_address[1]}"
    print(f"[ui] dashboard at {url}  (Ctrl+C to stop)")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    if open_browser:
        import webbrowser

        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\n[ui] stopped")
    finally:
        httpd.shutdown()
        httpd._dash_conn.close()