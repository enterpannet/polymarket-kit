import sqlite3
from datetime import datetime, timezone


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS trades(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT, mode TEXT, condition_id TEXT, question TEXT,
            outcome TEXT, action TEXT, shares REAL, price REAL,
            usd REAL, realized_pnl REAL, reason TEXT
        );
        CREATE TABLE IF NOT EXISTS positions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            opened_at TEXT, closed_at TEXT, mode TEXT,
            condition_id TEXT, question TEXT, token_id TEXT, outcome TEXT,
            shares REAL, avg_price REAL, status TEXT,
            exit_price REAL, realized_pnl REAL
        );
        CREATE TABLE IF NOT EXISTS cash(
            mode TEXT PRIMARY KEY, balance REAL
        );
        CREATE TABLE IF NOT EXISTS day_anchor(
            day TEXT, mode TEXT, equity REAL, PRIMARY KEY(day, mode)
        );
        CREATE TABLE IF NOT EXISTS equity_points(
            mode TEXT, ts REAL, equity REAL, PRIMARY KEY(mode, ts)
        );
        """
    )
    conn.commit()


def get_cash(conn, mode: str):
    row = conn.execute("SELECT balance FROM cash WHERE mode=?", (mode,)).fetchone()
    return None if row is None else row["balance"]


def set_cash(conn, mode: str, balance: float) -> None:
    conn.execute(
        "INSERT INTO cash(mode, balance) VALUES(?, ?) "
        "ON CONFLICT(mode) DO UPDATE SET balance=excluded.balance",
        (mode, round(balance, 2)),
    )
    conn.commit()


def open_position(conn, p: dict) -> int:
    opened_at = p.get("opened_at") or _utcnow_iso()
    cur = conn.execute(
        "INSERT INTO positions(opened_at, closed_at, mode, condition_id, question,"
        " token_id, outcome, shares, avg_price, status, exit_price, realized_pnl)"
        " VALUES(?, NULL, ?, ?, ?, ?, ?, ?, ?, 'open', NULL, NULL)",
        (opened_at, p["mode"], p["condition_id"], p["question"],
         p["token_id"], p["outcome"], p["shares"], p["avg_price"]),
    )
    conn.commit()
    return cur.lastrowid


def close_position(conn, position_id: int, exit_price: float, reason: str,
                   ts: str) -> float:
    row = conn.execute("SELECT * FROM positions WHERE id=?",
                       (position_id,)).fetchone()
    if row is None:
        raise sqlite3.OperationalError(f"position {position_id} not found")
    realized = round(row["shares"] * (exit_price - row["avg_price"]), 2)
    conn.execute(
        "UPDATE positions SET status='closed', closed_at=?, exit_price=?,"
        " realized_pnl=? WHERE id=?",
        (ts, exit_price, realized, position_id),
    )
    conn.commit()
    return realized


def list_open(conn, mode: str) -> list:
    return conn.execute(
        "SELECT * FROM positions WHERE mode=? AND status='open' ORDER BY id",
        (mode,),
    ).fetchall()


def count_open(conn, mode: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) c FROM positions WHERE mode=? AND status='open'",
        (mode,),
    ).fetchone()
    return row["c"]


def record_trade(conn, t: dict) -> None:
    conn.execute(
        "INSERT INTO trades(ts, mode, condition_id, question, outcome, action,"
        " shares, price, usd, realized_pnl, reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (t["ts"], t["mode"], t["condition_id"], t["question"], t["outcome"],
         t["action"], t["shares"], t["price"], t["usd"], t["realized_pnl"],
         t["reason"]),
    )
    conn.commit()


def get_day_anchor(conn, mode: str, day: str):
    row = conn.execute(
        "SELECT equity FROM day_anchor WHERE mode=? AND day=?", (mode, day)
    ).fetchone()
    return None if row is None else row["equity"]


def set_day_anchor(conn, mode: str, day: str, equity: float) -> None:
    conn.execute(
        "INSERT INTO day_anchor(day, mode, equity) VALUES(?, ?, ?) "
        "ON CONFLICT(day, mode) DO NOTHING",
        (day, mode, round(equity, 2)),
    )
    conn.commit()


EQUITY_POINTS_LIMIT = 3000


def add_equity_point(conn, mode: str, ts: float, equity: float) -> None:
    conn.execute(
        "INSERT INTO equity_points(mode, ts, equity) VALUES(?, ?, ?) "
        "ON CONFLICT(mode, ts) DO UPDATE SET equity=excluded.equity",
        (mode, round(ts, 3), round(equity, 4)),
    )
    conn.execute(
        "DELETE FROM equity_points WHERE mode=? AND ts IN ("
        " SELECT ts FROM equity_points WHERE mode=?"
        " ORDER BY ts DESC LIMIT -1 OFFSET ?)",
        (mode, mode, EQUITY_POINTS_LIMIT),
    )
    conn.commit()


def list_equity_points(conn, mode: str) -> list:
    rows = conn.execute(
        "SELECT ts, equity FROM equity_points WHERE mode=? ORDER BY ts ASC",
        (mode,),
    ).fetchall()
    return [{"ts": r["ts"], "equity": r["equity"]} for r in rows]
