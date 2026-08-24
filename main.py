import argparse
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

import requests
from dotenv import load_dotenv

from src.apis import ApiClient
from src.bankroll import Bankroll
from src.config import load_config
from src.journal import connect, init_db
from src.live_broker import assert_live_allowed
from src import net
from src.paper_broker import PaperBroker
from src.risk import RiskManager
from src.runner import Runner
from src.single_instance import acquire_lock, release_lock

ROOT = Path(__file__).resolve().parent


def force_utf8_stdio():
    for stream in (sys.stdout, sys.stderr):
        enc = getattr(stream, "encoding", "") or ""
        if enc.lower().replace("-", "") not in ("utf8",):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


force_utf8_stdio()


def build_components(cfg, db_path):
    conn = connect(db_path)
    init_db(conn)
    broker = PaperBroker(conn, cfg["mode"], cfg)
    bankroll = Bankroll(conn, cfg["mode"], cfg)
    risk = RiskManager(cfg, root=ROOT)
    runner = Runner(cfg, conn, broker, ApiClient(), risk, bankroll)
    return conn, runner


def cmd_run(cfg):
    if cfg["mode"] == "live":
        assert_live_allowed()
    if not acquire_lock(ROOT):
        print("another bot instance is already running (bot.lock)")
        raise SystemExit(1)
    db_path = os.getenv("DB_PATH", "bot.db")
    conn, runner = build_components(cfg, db_path)
    print(f"[start] mode={cfg['mode']} poll={cfg['poll_interval_seconds']}s")
    print("[warn] trading involves risk; losses can reach the daily cap")
    if cfg.get("ui_autostart", True):
        try:
            from src.dashboard import build_server

            httpd = build_server(cfg, db_path,
                                 port=int(cfg.get("ui_port", 8500)))
            url = f"http://127.0.0.1:{httpd.server_address[1]}"
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            print(f"[ui] dashboard at {url}")
            webbrowser.open(url)
        except OSError:
            print("[ui] port busy - run 'main.py ui' later to view manually")
        except Exception as exc:
            print(f"[ui] disabled ({exc!r})")
    try:
        offline = False
        while True:
            started = time.time()
            try:
                for line in runner.cycle_once(runner._utcnow()):
                    print(f"[{time.strftime('%H:%M:%S')}] {line}", flush=True)
                if offline:
                    print(f"[{time.strftime('%H:%M:%S')}] [net] back online",
                          flush=True)
                    offline = False
            except requests.RequestException as exc:
                if not offline:
                    print(f"[{time.strftime('%H:%M:%S')}] [net] OFFLINE -"
                          f" retrying every cycle ({exc.__class__.__name__})",
                          flush=True)
                    offline = True
            except Exception as exc:
                print(f"[error] cycle failed: {exc!r}", flush=True)
            elapsed = time.time() - started
            wait = net.backoff_seconds(cfg["poll_interval_seconds"], offline)
            time.sleep(max(1.0, wait - elapsed))
    except KeyboardInterrupt:
        print("\n[stop] saved state; bye")
    finally:
        conn.close()
        release_lock(ROOT)


def cmd_status(cfg):
    conn, runner = build_components(cfg, os.getenv("DB_PATH", "bot.db"))
    for line in runner.status_lines():
        print(line)
    conn.close()


def cmd_reset(cfg):
    if cfg["mode"] != "paper":
        print("refuse: reset allowed in paper mode only")
        raise SystemExit(1)
    db = Path(os.getenv("DB_PATH", "bot.db"))
    if db.exists():
        db.unlink()
        print(f"removed {db}")
    print("paper state cleared")


def cmd_ui(cfg):
    from src.dashboard import serve_forever

    serve_forever(cfg, os.getenv("DB_PATH", "bot.db"),
                  port=int(cfg.get("ui_port", 8500)))


def main():
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Polymarket momentum bot")
    parser.add_argument("command", nargs="?", default="run",
                        choices=["run", "status", "reset", "ui"])
    parser.add_argument("--config", default=str(ROOT / "config.json"))
    args = parser.parse_args()
    cfg = load_config(args.config)
    if args.command == "run":
        cmd_run(cfg)
    elif args.command == "status":
        cmd_status(cfg)
    elif args.command == "ui":
        cmd_ui(cfg)
    else:
        cmd_reset(cfg)


if __name__ == "__main__":
    main()
