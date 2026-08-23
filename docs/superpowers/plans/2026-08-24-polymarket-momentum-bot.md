# Polymarket Momentum Bot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** สร้างบอทเทรด Momentum บน Polymarket ที่บริหารทุนแบบ % ของ equity รันโหมด paper เป็นค่าเริ่มต้น และมี risk rails บังคับทุกโหมด

**Architecture:** Python CLI polling Gamma/CLOB REST API ทุก 60 วินาที, คำนวณสัญญาณจาก price-history, จัดการไม้ผ่าน PaperBroker (default) หรือ LiveBroker (ล็อคด้วย env + typed confirm), persist ทุกอย่างใน SQLite เดียว

**Tech Stack:** Python 3.10+, requests, python-dotenv, py-clob-client (live เท่านั้น), pytest, sqlite3 (stdlib)

**Spec:** `docs/superpowers/specs/2026-08-24-polymarket-momentum-bot-design.md`

## Global Constraints

- Python 3.10+ เท่านั้น (ใช้ `datetime.fromisoformat` กับ ISO ที่แทน `Z` ด้วย `+00:00`)
- Dependencies อนุญาตเฉพาะ: requests, python-dotenv, py-clob-client, pytest — ที่เหลือใช้ stdlib
- **ห้ามมี emoji** ใน code/log/console output ทั้งหมด (README เป็นภาษาไทยได้)
- ห้าม print/log secret (private key, API secret) เด็ดขาด
- เงินทุกตัวเลขปัด 2 ตำเศษตอน persist; เปรียบเทียบ float ใช้ epsilon `1e-9`
- วันใหม่นิยามที่ 00:00 UTC (`datetime.now(timezone.utc).date().isoformat()`)
- Order ขั้นต่ำ Polymarket = `$1`; ราคา tick = `0.01`
- Live mode ต้องผ่าน 2 ชั้น: `.env` `ALLOW_LIVE=true` **และ** พิมพ์ `LIVE` ยืนยันตอน startup
- ไฟล์ `STOP` ใน project root = kill switch ทันที ทุกโหมด

---

### Task 1: Project scaffold + config loader

**Files:**
- Create: `requirements.txt`, `.gitignore`, `.env.example`, `config.json`, `src/__init__.py`, `src/config.py`
- Test: `tests/__init__.py`, `tests/test_config.py`

**Interfaces:**
- Produces: `load_config(path: str = "config.json") -> dict` — merge DEFAULTS กับ JSON file; ที่เหลือทุก task consume dict นี้

- [ ] **Step 1: Init project + git + install deps**

Run:
```powershell
git init
python --version          # ต้อง >= 3.10
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

`requirements.txt`:
```
requests>=2.31
python-dotenv>=1.0
py-clob-client>=0.20
pytest>=8.0
```

`.gitignore`:
```
.venv/
__pycache__/
.pytest_cache/
bot.db
.env
STOP
```

`.env.example`:
```
# กรอกเฉพาะเมื่อพร้อมเทรดจริงเท่านั้น (ดู README หัวข้อ Go-Live)
PK=
FUNDER=
ALLOW_LIVE=false
DB_PATH=bot.db
```

`config.json`:
```json
{
  "mode": "paper",
  "poll_interval_seconds": 60,
  "universe_refresh_cycles": 15,
  "paper_starting_balance": 10.0,
  "max_position_pct": 0.10,
  "max_open_positions": 3,
  "daily_loss_cap_pct": 0.20,
  "daily_profit_lock_pct": 0.30,
  "lookback_minutes": 10,
  "entry_threshold_cents": 3.0,
  "max_entry_price_cents": 90.0,
  "max_spread_cents": 2.0,
  "stop_loss_cents": 3.0,
  "take_profit_cents": 4.0,
  "max_hold_hours": 6,
  "min_order_usd": 1.0,
  "slippage_bps": 50,
  "min_volume_24hr": 10000,
  "min_liquidity": 5000,
  "universe_size": 40,
  "scan_limit_per_cycle": 12,
  "stale_history_seconds": 900,
  "tick_size": 0.01
}
```

- [ ] **Step 2: Write failing test**

`tests/test_config.py`:
```python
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
        "tick_size",
    }
    assert required == set(DEFAULTS.keys())
```

- [ ] **Step 3: Run test verify FAIL**

Run: `python -m pytest tests/test_config.py -v`
Expected: FAIL (`ModuleNotFoundError: src`)

- [ ] **Step 4: Implement**

`src/__init__.py` — empty file. `tests/__init__.py` — empty file.

`src/config.py`:
```python
import json

DEFAULTS = {
    "mode": "paper",
    "poll_interval_seconds": 60,
    "universe_refresh_cycles": 15,
    "paper_starting_balance": 10.0,
    "max_position_pct": 0.10,
    "max_open_positions": 3,
    "daily_loss_cap_pct": 0.20,
    "daily_profit_lock_pct": 0.30,
    "lookback_minutes": 10,
    "entry_threshold_cents": 3.0,
    "max_entry_price_cents": 90.0,
    "max_spread_cents": 2.0,
    "stop_loss_cents": 3.0,
    "take_profit_cents": 4.0,
    "max_hold_hours": 6,
    "min_order_usd": 1.0,
    "slippage_bps": 50,
    "min_volume_24hr": 10000,
    "min_liquidity": 5000,
    "universe_size": 40,
    "scan_limit_per_cycle": 12,
    "stale_history_seconds": 900,
    "tick_size": 0.01,
}


def load_config(path: str = "config.json") -> dict:
    cfg = dict(DEFAULTS)
    try:
        with open(path, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        pass
    return cfg
```

- [ ] **Step 5: Run test verify PASS**

Run: `python -m pytest tests/test_config.py -v`
Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "chore: scaffold polymarket momentum bot + config loader"
```

---

### Task 2: SQLite journal (persistence layer)

**Files:**
- Create: `src/journal.py`
- Test: `tests/test_journal.py`

**Interfaces:**
- Produces:
  - `connect(path: str) -> sqlite3.Connection` (row_factory=Row; path รับ `:memory:` ได้)
  - `init_db(conn) -> None`
  - `get_cash(conn, mode: str) -> float | None`, `set_cash(conn, mode, balance: float) -> None`
  - `open_position(conn, p: dict) -> int` — p keys: `mode, condition_id, question, token_id, outcome, shares, avg_price`; status='open', opened_at=utcnow iso
  - `close_position(conn, position_id: int, exit_price: float, reason: str, ts: str) -> float` — returns realized pnl
  - `list_open(conn, mode) -> list[sqlite3.Row]`, `count_open(conn, mode) -> int`
  - `record_trade(conn, t: dict) -> None` — t keys: `ts, mode, condition_id, question, outcome, action, shares, price, usd, realized_pnl, reason`
  - `get_day_anchor(conn, mode, day: str) -> float | None`, `set_day_anchor(conn, mode, day, equity: float) -> None`

- [ ] **Step 1: Write failing tests**

`tests/test_journal.py`:
```python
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

    pnl = journal.close_position(conn, pid, exit_price=0.58, reason="tp", ts="2026-08-24T00:00:00+00:00")
    assert abs(pnl - 0.16) < 1e-9
    assert journal.count_open(conn, "paper") == 0
    closed = conn.execute("SELECT * FROM positions WHERE id=?", (pid,)).fetchone()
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
    journal.set_day_anchor(conn, "paper", "2026-08-24", 10.0)  # upsert ซ้ำได้
    assert journal.get_day_anchor(conn, "paper", "2026-08-24") == 10.0
```

- [ ] **Step 2: Run verify FAIL**

Run: `python -m pytest tests/test_journal.py -v`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implement**

`src/journal.py`:
```python
import sqlite3
from datetime import datetime, timezone


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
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
    cur = conn.execute(
        "INSERT INTO positions(opened_at, closed_at, mode, condition_id, question,"
        " token_id, outcome, shares, avg_price, status, exit_price, realized_pnl)"
        " VALUES(?, NULL, ?, ?, ?, ?, ?, ?, ?, 'open', NULL, NULL)",
        (_utcnow_iso(), p["mode"], p["condition_id"], p["question"],
         p["token_id"], p["outcome"], p["shares"], p["avg_price"]),
    )
    conn.commit()
    return cur.lastrowid


def close_position(conn, position_id: int, exit_price: float, reason: str, ts: str) -> float:
    row = conn.execute("SELECT * FROM positions WHERE id=?", (position_id,)).fetchone()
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
        "SELECT * FROM positions WHERE mode=? AND status='open' ORDER BY id", (mode,)
    ).fetchall()


def count_open(conn, mode: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) c FROM positions WHERE mode=? AND status='open'", (mode,)
    ).fetchone()
    return row["c"]


def record_trade(conn, t: dict) -> None:
    conn.execute(
        "INSERT INTO trades(ts, mode, condition_id, question, outcome, action,"
        " shares, price, usd, realized_pnl, reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (t["ts"], t["mode"], t["condition_id"], t["question"], t["outcome"],
         t["action"], t["shares"], t["price"], t["usd"], t["realized_pnl"], t["reason"]),
    )
    conn.commit()


def get_day_anchor(conn, mode: str, day: str):
    row = conn.execute(
        "SELECT equity FROM day_anchor WHERE mode=? AND day=?", (mode, day)
    ).fetchone()
    return None if row is None else row["equity"]


def set_day_anchor(conn, mode: str, day: str, equity: float) -> None:
    conn.execute(
        "INSERT INTO day_anchor(day, mode, equity) VALUES(?, ?) "
        "ON CONFLICT(day, mode) DO NOTHING",
        (day, mode, equity),
    )
    conn.commit()
```

- [ ] **Step 4: Run verify PASS**

Run: `python -m pytest tests/test_journal.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add src/journal.py tests/test_journal.py
git commit -m "feat: sqlite journal for positions/trades/cash/day-anchor"
```

---

### Task 3: Gamma API client (market discovery)

**Files:**
- Create: `src/gamma_api.py`
- Test: `tests/test_gamma_api.py`

**Interfaces:**
- Produces:
  - `fetch_markets(limit: int = 100) -> list[dict]` (network; raw rows)
  - `parse_market(raw: dict) -> dict | None` — keys: `condition_id, question, end_date(datetime|None), volume24hr(float), liquidity(float), tokens:[{outcome, token_id}]`; None ถ้าไม่ binary/unparseable
  - `filter_universe(raws: list, cfg: dict, now: datetime) -> list[dict]` — filter ตาม volume/liquidity/end-date แล้วเรียง volume24hr มาก→น้อย, ตัดให้เหลือ `universe_size`

- [ ] **Step 1: Write failing tests**

`tests/test_gamma_api.py`:
```python
from datetime import datetime, timezone

from src.gamma_api import filter_universe, parse_market


def mk_raw(cid="0xc1", vol=20000.0, liq=8000.0, end="2026-12-31T00:00:00Z"):
    return {
        "conditionId": cid,
        "question": f"Will {cid} happen?",
        "outcomes": "[\"YES\", \"NO\"]",
        "clobTokenIds": "[\"111\", \"222\"]",
        "volume24hr": vol,
        "liquidityNum": liq,
        "endDate": end,
    }


CFG = {"min_volume_24hr": 10000, "min_liquidity": 5000,
       "universe_size": 40, "max_hold_hours": 6}
NOW = datetime(2026, 8, 24, tzinfo=timezone.utc)


def test_parse_market_ok():
    m = parse_market(mk_raw())
    assert m is not None
    assert m["condition_id"] == "0xc1"
    assert m["tokens"][0] == {"outcome": "YES", "token_id": "111"}
    assert m["volume24hr"] == 20000.0
    assert m["end_date"].year == 2026


def test_parse_market_rejects_non_binary():
    raw = mk_raw()
    raw["outcomes"] = "[\"A\", \"B\", \"C\"]"
    assert parse_market(raw) is None


def test_parse_market_rejects_garbage():
    assert parse_market({"question": "x"}) is None


def test_filter_keeps_good_drops_small():
    out = filter_universe([mk_raw(vol=500), mk_raw(liq=100), mk_raw()], CFG, NOW)
    assert [m["condition_id"] for m in out] == ["0xc1"]


def test_filter_drops_soon_expiring():
    soon = mk_raw(end="2026-08-24T06:00:00Z")  # 6h จาก now = ไม่ผ่าน (>6h เท่านั้น)
    out = filter_universe([soon], CFG, NOW)
    assert out == []


def test_filter_sorts_by_volume_and_caps_size():
    raws = [mk_raw(cid=f"0x{i}", vol=float(i)) for i in range(1, 51)]
    cfg = dict(CFG, universe_size=5, min_volume_24hr=0, min_liquidity=0)
    out = filter_universe(raws, cfg, NOW)
    assert len(out) == 5
    assert out[0]["condition_id"] == "0x49"
```

- [ ] **Step 2: Run verify FAIL**

Run: `python -m pytest tests/test_gamma_api.py -v`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implement**

`src/gamma_api.py`:
```python
import json
from datetime import datetime, timedelta, timezone

import requests

GAMMA_URL = "https://gamma-api.polymarket.com/markets"


def _loads(value):
    if isinstance(value, str):
        return json.loads(value)
    return value


def _parse_end(end_str):
    if not end_str:
        return None
    try:
        return datetime.fromisoformat(end_str.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch_markets(limit: int = 100) -> list:
    params = {
        "active": "true",
        "closed": "false",
        "order": "volume24hr",
        "ascending": "false",
        "limit": limit,
    }
    resp = requests.get(GAMMA_URL, params=params, timeout=20)
    resp.raise_for_status()
    return resp.json()


def parse_market(raw: dict):
    try:
        outcomes = _loads(raw.get("outcomes"))
        token_ids = _loads(raw.get("clobTokenIds"))
        if not isinstance(outcomes, list) or not isinstance(token_ids, list):
            return None
        if len(outcomes) != 2 or len(token_ids) != 2:
            return None
        return {
            "condition_id": raw["conditionId"],
            "question": raw["question"],
            "end_date": _parse_end(raw.get("endDate")),
            "volume24hr": float(raw.get("volume24hr") or 0),
            "liquidity": float(raw.get("liquidityNum") or raw.get("liquidity") or 0),
            "tokens": [
                {"outcome": outcomes[i], "token_id": str(token_ids[i])}
                for i in range(2)
            ],
        }
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


def filter_universe(raws: list, cfg: dict, now: datetime) -> list:
    parsed = []
    for raw in raws:
        m = parse_market(raw)
        if m is None:
            continue
        if m["volume24hr"] < cfg["min_volume_24hr"]:
            continue
        if m["liquidity"] < cfg["min_liquidity"]:
            continue
        if m["end_date"] is None:
            continue
        if m["end_date"] <= now + timedelta(hours=cfg["max_hold_hours"]):
            continue
        parsed.append(m)
    parsed.sort(key=lambda m: m["volume24hr"], reverse=True)
    return parsed[: cfg["universe_size"]]
```

- [ ] **Step 4: Run verify PASS**

Run: `python -m pytest tests/test_gamma_api.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add src/gamma_api.py tests/test_gamma_api.py
git commit -m "feat: gamma api market discovery + universe filters"
```

---

### Task 4: CLOB API client (book + price history)

**Files:**
- Create: `src/clob_api.py`
- Test: `tests/test_clob_api.py`

**Interfaces:**
- Produces:
  - `get_book(token_id: str) -> dict` (network)
  - `best_bid_ask(book: dict) -> tuple[float | None, float | None]` — (bid, ask); คืน (None, None) ถ้าฝั่งนั้นว่าง
  - `midpoint(bid, ask) -> float | None`
  - `get_prices_history(token_id: str, interval: str = "6h", fidelity: int = 5) -> list` — คืน `[{t:int, p:float}, ...]` เรียงเวลา asc (unwrap key `history`)
  - `spread_cents(bid, ask) -> float | None`

- [ ] **Step 1: Write failing tests**

`tests/test_clob_api.py`:
```python
import pytest

from src.clob_api import best_bid_ask, midpoint, spread_cents


BOOK = {
    "bids": [{"price": "0.41", "size": "50"}, {"price": "0.44", "size": "10"}],
    "asks": [{"price": "0.47", "size": "30"}, {"price": "0.46", "size": "5"}],
}


def test_best_bid_ask_picks_extremes():
    bid, ask = best_bid_ask(BOOK)
    assert bid == 0.44
    assert ask == 0.46


def test_empty_side_returns_none():
    bid, ask = best_bid_ask({"bids": [], "asks": []})
    assert bid is None and ask is None


def test_midpoint():
    assert midpoint(0.44, 0.46) == pytest.approx(0.45)
    assert midpoint(None, 0.46) is None


def test_spread_cents():
    assert spread_cents(0.44, 0.46) == pytest.approx(2.0)
    assert spread_cents(None, 0.46) is None
```

- [ ] **Step 2: Run verify FAIL**

Run: `python -m pytest tests/test_clob_api.py -v`
Expected: FAIL

- [ ] **Step 3: Implement**

`src/clob_api.py`:
```python
import requests

CLOB_URL = "https://clob.polymarket.com"


def get_book(token_id: str) -> dict:
    resp = requests.get(f"{CLOB_URL}/book", params={"token_id": token_id}, timeout=20)
    resp.raise_for_status()
    return resp.json()


def best_bid_ask(book: dict):
    bids = book.get("bids") or []
    asks = book.get("asks") or []
    best_bid = max((float(b["price"]) for b in bids), default=None)
    best_ask = min((float(a["price"]) for a in asks), default=None)
    return best_bid, best_ask


def midpoint(bid, ask):
    if bid is None or ask is None:
        return None
    return (bid + ask) / 2.0


def spread_cents(bid, ask):
    if bid is None or ask is None:
        return None
    return (ask - bid) * 100.0


def get_prices_history(token_id: str, interval: str = "6h", fidelity: int = 5) -> list:
    params = {"market": token_id, "interval": interval, "fidelity": fidelity}
    resp = requests.get(f"{CLOB_URL}/prices-history", params=params, timeout=20)
    resp.raise_for_status()
    history = resp.json().get("history", [])
    points = [
        {"t": int(point["t"]), "p": float(point["p"])} for point in history
    ]
    points.sort(key=lambda x: x["t"])
    return points
```

- [ ] **Step 4: Run verify PASS**

Run: `python -m pytest tests/test_clob_api.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/clob_api.py tests/test_clob_api.py
git commit -m "feat: clob api book/price-history helpers"
```

---

### Task 5: Momentum signals

**Files:**
- Create: `src/signals.py`
- Test: `tests/test_signals.py`

**Interfaces:**
- Consumes: cfg keys `lookback_minutes, entry_threshold_cents, max_entry_price_cents, max_spread_cents, stale_history_seconds`
- Produces:
  - `price_change_cents(history: list, lookback_seconds: int, now_ts: int | None = None) -> float` — 0.0 ถ้า history สั้นกว่า 2 จุด
  - `evaluate(history: list, yes_price: float | None, spread: float | None, cfg: dict, now_ts: int | None = None) -> dict` — `{"action": "buy"|"hold", "buy_outcome": "YES"|"NO"|None, "delta_cents": float, "reason": str}`; rule: ΔP(YES) ≥ +threshold → buy YES, ≤ −threshold → buy NO; guards: stale history, spread เกิน, ราคา token ที่จะซื้อ > max_entry_price_cents

- [ ] **Step 1: Write failing tests**

`tests/test_signals.py`:
```python
import pytest

from src.signals import evaluate, price_change_cents

CFG = {
    "lookback_minutes": 10,
    "entry_threshold_cents": 3.0,
    "max_entry_price_cents": 90.0,
    "max_spread_cents": 2.0,
    "stale_history_seconds": 900,
}

NOW = 1_756_000_000


def hist(pairs):
    return [{"t": NOW - 60 * i, "p": p} for i, p in pairs][::-1]


def rising_history():
    return hist([(0.50, 9), (0.50, 8), (0.51, 7), (0.52, 6),
                 (0.54, 5), (0.55, 4), (0.55, 3), (0.55, 2), (0.56, 1), (0.57, 0)])


def test_rising_history_delta_positive():
    h = hist([(0.50, 10), (0.52, 5), (0.55, 0)])
    assert price_change_cents(h, 600, now_ts=NOW) == pytest.approx(5.0)


def test_flat_history_holds():
    flat = hist([(0.50, 10), (0.50, 5), (0.50, 0)])
    sig = evaluate(flat, 0.50, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"


def test_rising_triggers_buy_yes():
    sig = evaluate(rising_history(), 0.57, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "buy"
    assert sig["buy_outcome"] == "YES"


def test_falling_triggers_buy_no():
    falling = hist([(0.57, 10), (0.55, 5), (0.53, 0)])
    sig = evaluate(falling, 0.47, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "buy"
    assert sig["buy_outcome"] == "NO"


def test_too_thin_move_holds():
    small = hist([(0.55, 10), (0.56, 5), (0.57, 0)])
    sig = evaluate(small, 0.57, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"


def test_wide_spread_blocks():
    sig = evaluate(rising_history(), 0.57, 3.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"
    assert "spread" in sig["reason"]


def test_high_entry_price_blocks_yes():
    sig = evaluate(rising_history(), 0.95, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"


def test_stale_history_blocks():
    old = [{"t": NOW - 3600, "p": 0.50}, {"t": NOW - 3000, "p": 0.57}]
    sig = evaluate(old, 0.57, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"
    assert "stale" in sig["reason"]


def test_short_history_holds():
    sig = evaluate([{"t": NOW, "p": 0.5}], 0.5, 1.0, CFG, now_ts=NOW)
    assert sig["action"] == "hold"


def test_no_price_data_holds():
    sig = evaluate(rising_history(), None, None, CFG, now_ts=NOW)
    assert sig["action"] == "hold"
```

- [ ] **Step 2: Run verify FAIL**

Run: `python -m pytest tests/test_signals.py -v`
Expected: FAIL

- [ ] **Step 3: Implement**

`src/signals.py`:
```python
def price_change_cents(history: list, lookback_seconds: int, now_ts=None) -> float:
    if len(history) < 2:
        return 0.0
    now_ts = now_ts if now_ts is not None else history[-1]["t"]
    target = now_ts - lookback_seconds
    base = min(history, key=lambda h: abs(h["t"] - target))
    return (history[-1]["p"] - base["p"]) * 100.0


def evaluate(history: list, yes_price, spread, cfg: dict, now_ts=None) -> dict:
    result = {"action": "hold", "buy_outcome": None, "delta_cents": 0.0,
              "reason": ""}

    def hold(reason):
        result["reason"] = reason
        return result

    if yes_price is None or spread is None:
        return hold("no_quote")

    if len(history) < 2:
        return hold("short_history")

    last_t = now_ts if now_ts is not None else history[-1]["t"]
    if last_t - history[-1]["t"] > cfg["stale_history_seconds"]:
        return hold("stale_history")

    delta = price_change_cents(history, cfg["lookback_minutes"] * 60, now_ts=last_t)
    result["delta_cents"] = round(delta, 2)

    if abs(delta) < cfg["entry_threshold_cents"]:
        return hold("thin_move")

    if spread > cfg["max_spread_cents"]:
        return hold("spread_too_wide")

    if delta > 0:
        if yes_price * 100.0 > cfg["max_entry_price_cents"]:
            return hold("entry_price_too_high")
        result.update(action="buy", buy_outcome="YES", reason="momentum_up")
    else:
        no_price = (1.0 - yes_price) * 100.0
        if no_price > cfg["max_entry_price_cents"]:
            return hold("entry_price_too_high")
        result.update(action="buy", buy_outcome="NO", reason="momentum_down")
    return result
```

- [ ] **Step 4: Run verify PASS**

Run: `python -m pytest tests/test_signals.py -v`
Expected: 10 passed

- [ ] **Step 5: Commit**

```bash
git add src/signals.py tests/test_signals.py
git commit -m "feat: momentum signal engine"
```

---

### Task 6: Bankroll manager (%-based sizing)

**Files:**
- Create: `src/bankroll.py`
- Test: `tests/test_bankroll.py`

**Interfaces:**
- Consumes: journal functions, cfg keys `max_position_pct, min_order_usd, tick_size, daily_loss_cap_pct, daily_profit_lock_pct`
- Produces: `class Bankroll(conn, mode, cfg)`:
  - `.cash() -> float` (seed `paper_starting_balance` ครั้งแรกเมื่อ mode=paper และยังไม่มีแถว)
  - `.set_cash(v)` 
  - `.equity(mark_value: float) -> float` = cash + mark_value
  - `.position_size(equity: float) -> float` — floor ที่ tick, clamp `[0, equity]`, คืน 0 ถ้า < min_order_usd
  - `.ensure_anchor(day: str, equity: float) -> float` — คืน anchor equity ของวันนั้น (set ครั้งแรกด้วย equity ปัจจุบัน)
  - `.daily_pnl_pct(equity: float, anchor: float) -> float` (anchor ≤ 0 → -1.0 = halted)
  - `.is_halted(pnl_pct) -> bool` — pnl_pct ≤ −daily_loss_cap_pct
  - `.is_locked(pnl_pct) -> bool` — pnl_pct ≥ +daily_profit_lock_pct

- [ ] **Step 1: Write failing tests**

`tests/test_bankroll.py`:
```python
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


def test_no_reseed_after_set(br):
    br.set_cash(4.0)
    br2 = Bankroll(br.conn, "paper", CFG)
    assert br2.cash() == pytest.approx(4.0)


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
    assert b.position_size(1.05) == pytest.approx(0.94)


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
```

- [ ] **Step 2: Run verify FAIL**

Run: `python -m pytest tests/test_bankroll.py -v`
Expected: FAIL

- [ ] **Step 3: Implement**

`src/bankroll.py`:
```python
import math

from src import journal


class Bankroll:
    def __init__(self, conn, mode: str, cfg: dict):
        self.conn = conn
        self.mode = mode
        self.cfg = cfg

    def cash(self) -> float:
        balance = journal.get_cash(self.conn, self.mode)
        if balance is None:
            balance = float(self.cfg.get("paper_starting_balance", 0.0)) \
                if self.mode == "paper" else 0.0
            journal.set_cash(self.conn, self.mode, balance)
        return balance

    def set_cash(self, value: float) -> None:
        journal.set_cash(self.conn, self.mode, value)

    def equity(self, mark_value: float) -> float:
        return round(self.cash() + mark_value, 2)

    def position_size(self, equity: float) -> float:
        raw = equity * float(self.cfg["max_position_pct"])
        tick = float(self.cfg["tick_size"])
        sized = math.floor(raw / tick) * tick
        sized = min(max(sized, 0.0), equity)
        if sized < float(self.cfg["min_order_usd"]):
            return 0.0
        return round(sized, 2)

    def ensure_anchor(self, day: str, equity: float) -> float:
        anchor = journal.get_day_anchor(self.conn, self.mode, day)
        if anchor is None:
            journal.set_day_anchor(self.conn, self.mode, day, equity)
            return equity
        return anchor

    def daily_pnl_pct(self, equity: float, anchor: float) -> float:
        if anchor <= 1e-9:
            return -1.0
        return (equity - anchor) / anchor

    def is_halted(self, pnl_pct: float) -> bool:
        return pnl_pct <= -float(self.cfg["daily_loss_cap_pct"])

    def is_locked(self, pnl_pct: float) -> bool:
        return pnl_pct >= float(self.cfg["daily_profit_lock_pct"])
```

- [ ] **Step 4: Run verify PASS**

Run: `python -m pytest tests/test_bankroll.py -v`
Expected: 11 passed

- [ ] **Step 5: Commit**

```bash
git add src/bankroll.py tests/test_bankroll.py
git commit -m "feat: percent-based bankroll sizing + daily halt/lock"
```

---

### Task 7: Risk manager (pre-trade gates + kill switch)

**Files:**
- Create: `src/risk.py`
- Test: `tests/test_risk.py`

**Interfaces:**
- Consumes: cfg keys `max_open_positions, min_order_usd, max_entry_price_cents, max_spread_cents`
- Produces: `class RiskManager(cfg, root)`:
  - `.stop_file_exists() -> bool` — เช็ค `<root>/STOP`
  - `.check(*, size: float, open_count: int, spread_cents: float | None, entry_price_cents: float, halted: bool, locked: bool) -> tuple[bool, str]` — คืน `(ok, reason)`; reason = `"ok"` เมื่อผ่าน

- [ ] **Step 1: Write failing tests**

`tests/test_risk.py`:
```python
from src.risk import RiskManager

CFG = {
    "max_open_positions": 3,
    "min_order_usd": 1.0,
    "max_entry_price_cents": 90.0,
    "max_spread_cents": 2.0,
}

BASE = {"size": 1.0, "open_count": 0, "spread_cents": 1.0,
        "entry_price_cents": 55.0, "halted": False, "locked": False}


def rm(tmp_path):
    return RiskManager(CFG, root=tmp_path)


def test_passes_normal_case(tmp_path):
    ok, why = rm(tmp_path).check(**BASE)
    assert ok is True and why == "ok"


def test_stop_file_blocks_everything(tmp_path):
    (tmp_path / "STOP").write_text("", encoding="utf-8")
    r = rm(tmp_path)
    assert r.stop_file_exists() is True
    ok, why = r.check(**BASE)
    assert ok is False and why == "stop_file"


def test_halted_blocks(tmp_path):
    ok, why = rm(tmp_path).check(**dict(BASE, halted=True))
    assert not ok and why == "daily_loss_halt"


def test_locked_blocks(tmp_path):
    ok, why = rm(tmp_path).check(**dict(BASE, locked=True))
    assert not ok and why == "profit_locked"


def test_max_positions_blocks(tmp_path):
    ok, why = rm(tmp_path).check(**dict(BASE, open_count=3))
    assert not ok and why == "max_open_positions"


def test_small_size_blocks(tmp_path):
    ok, why = rm(tmp_path).check(**dict(BASE, size=0.5))
    assert not ok and why == "size_below_min"


def test_high_price_blocks(tmp_path):
    ok, why = rm(tmp_path).check(**dict(BASE, entry_price_cents=91.0))
    assert not ok and why == "entry_price_too_high"


def test_wide_spread_blocks(tmp_path):
    ok, why = rm(tmp_path).check(**dict(BASE, spread_cents=2.5))
    assert not ok and why == "spread_too_wide"


def test_missing_quote_blocks(tmp_path):
    ok, why = rm(tmp_path).check(**dict(BASE, spread_cents=None))
    assert not ok and why == "no_quote"
```

- [ ] **Step 2: Run verify FAIL**

Run: `python -m pytest tests/test_risk.py -v`
Expected: FAIL

- [ ] **Step 3: Implement**

`src/risk.py`:
```python
from pathlib import Path


class RiskManager:
    def __init__(self, cfg: dict, root=Path(".")):
        self.cfg = cfg
        self.root = Path(root)

    def stop_file_exists(self) -> bool:
        return (self.root / "STOP").exists()

    def check(self, *, size, open_count, spread_cents, entry_price_cents,
              halted, locked):
        if self.stop_file_exists():
            return False, "stop_file"
        if halted:
            return False, "daily_loss_halt"
        if locked:
            return False, "profit_locked"
        if open_count >= int(self.cfg["max_open_positions"]):
            return False, "max_open_positions"
        if size < float(self.cfg["min_order_usd"]):
            return False, "size_below_min"
        if spread_cents is None:
            return False, "no_quote"
        if spread_cents > float(self.cfg["max_spread_cents"]):
            return False, "spread_too_wide"
        if entry_price_cents > float(self.cfg["max_entry_price_cents"]):
            return False, "entry_price_too_high"
        return True, "ok"
```

- [ ] **Step 4: Run verify PASS**

Run: `python -m pytest tests/test_risk.py -v`
Expected: 9 passed

- [ ] **Step 5: Commit**

```bash
git add src/risk.py tests/test_risk.py
git commit -m "feat: pre-trade risk gates + STOP kill switch"
```

---

### Task 8: Paper broker (simulated fills)

**Files:**
- Create: `src/paper_broker.py`
- Test: `tests/test_paper_broker.py`

**Interfaces:**
- Consumes: journal, cfg keys `slippage_bps`
- Produces: `class PaperBroker(conn, mode, cfg)`:
  - `.buy(*, condition_id, question, token_id, outcome, usd, ask) -> tuple[sqlite3.Row | None, str]` — fill = `ask*(1+slippage_bps/1e4)`; shares = `floor(usd/fill*100)/100`; ลด shares อัตโนมัติถ้าเงินไม่พอ; คืน `(position_row, "ok")` หรือ `(None, reason)`
  - `.sell(position_row, bid: float, reason: str, ts: str | None = None) -> float` — fill = `bid*(1-slippage_bps/1e4)`; realized pnl; อัพเดต cash; คืน realized
  - `.cash() -> float`

- [ ] **Step 1: Write failing tests**

`tests/test_paper_broker.py`:
```python
import pytest

from src import journal
from src.paper_broker import PaperBroker

CFG = {"slippage_bps": 50, "paper_starting_balance": 10.0}


@pytest.fixture()
def broker():
    conn = journal.connect(":memory:")
    journal.init_db(conn)
    b = PaperBroker(conn, "paper", CFG)
    yield b
    conn.close()


def BUYKW(**over):
    kw = dict(condition_id="0xc1", question="Q?", token_id="111",
              outcome="YES", usd=1.0, ask=0.50)
    kw.update(over)
    return kw


def test_buy_slips_price_and_records(broker):
    pos, why = broker.buy(**BUYKW())
    assert why == "ok" and pos is not None
    assert pos["avg_price"] == pytest.approx(0.5025)
    assert pos["shares"] == pytest.approx(1.99)
    assert broker.cash() == pytest.approx(9.0)


def test_buy_clamps_to_cash(broker):
    pos, why = broker.buy(**BUYKW(usd=50.0))
    assert why == "ok"
    assert broker.cash() == pytest.approx(0.0, abs=1e-6)
    assert pos["shares"] * pos["avg_price"] <= 10.0 + 1e-6


def test_sell_realizes_pnl_restores_cash(broker):
    pos, _ = broker.buy(**BUYKW())
    pnl = broker.sell(pos, bid=0.55, reason="tp", ts="T")
    assert pnl == pytest.approx(round(1.99 * (0.54725 - 0.5025), 2))
    assert broker.cash() == pytest.approx(9.0 + 1.99 * 0.54725)
    assert journal.count_open(broker.conn, "paper") == 0


def test_sell_missing_bid_refuses(broker):
    pos, _ = broker.buy(**BUYKW())
    with pytest.raises(ValueError):
        broker.sell(pos, bid=None, reason="x")


def test_insufficient_cash_no_trade(broker):
    broker.set_cash(0.0)
    pos, why = broker.buy(**BUYKW())
    assert pos is None and why == "insufficient_cash"
```

- [ ] **Step 2: Run verify FAIL**

Run: `python -m pytest tests/test_paper_broker.py -v`
Expected: FAIL

- [ ] **Step 3: Implement**

`src/paper_broker.py`:
```python
import math

from src import journal
from src.bankroll import Bankroll


class PaperBroker(Bankroll):
    def __init__(self, conn, mode, cfg):
        super().__init__(conn, mode, cfg)
        self.slippage = float(cfg.get("slippage_bps", 0)) / 10000.0

    def _record(self, pos_row, action, price, reason, realized=0.0):
        journal.record_trade(self.conn, {
            "ts": journal._utcnow_iso(), "mode": self.mode,
            "condition_id": pos_row["condition_id"],
            "question": pos_row["question"], "outcome": pos_row["outcome"],
            "action": action, "shares": pos_row["shares"], "price": price,
            "usd": round(pos_row["shares"] * price, 2),
            "realized_pnl": realized, "reason": reason,
        })

    def buy(self, *, condition_id, question, token_id, outcome, usd, ask):
        if ask is None or ask <= 0:
            return None, "no_quote"
        fill = round(ask * (1.0 + self.slippage), 6)
        shares = math.floor((usd / fill) * 100.0) / 100.0
        cost = shares * fill
        cash = self.cash()
        if cash < float(self.cfg["min_order_usd"]):
            return None, "insufficient_cash"
        if cost > cash + 1e-9:
            shares = math.floor((cash / fill) * 100.0) / 100.0
            cost = shares * fill
        if shares <= 0:
            return None, "zero_shares"
        pos_id = journal.open_position(self.conn, {
            "mode": self.mode, "condition_id": condition_id,
            "question": question, "token_id": token_id, "outcome": outcome,
            "shares": shares, "avg_price": fill,
        })
        self.set_cash(cash - cost)
        pos_row = self.conn.execute(
            "SELECT * FROM positions WHERE id=?", (pos_id,)).fetchone()
        self._record(pos_row, "BUY", fill, "entry")
        return pos_row, "ok"

    def sell(self, position_row, bid, reason, ts=None):
        if bid is None or bid <= 0:
            raise ValueError("sell requires a positive bid")
        fill = round(bid * (1.0 - self.slippage), 6)
        ts = ts or journal._utcnow_iso()
        realized = journal.close_position(
            self.conn, position_row["id"], fill, reason, ts)
        self.set_cash(self.cash() + position_row["shares"] * fill)
        self._record(position_row, "SELL", fill, reason, realized)
        return realized
```

- [ ] **Step 4: Run verify PASS**

Run: `python -m pytest tests/test_paper_broker.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add src/paper_broker.py tests/test_paper_broker.py
git commit -m "feat: paper broker with slippage model"
```

---

### Task 9: Runner (loop logic: exits, halt, entries)

**Files:**
- Create: `src/apis.py`, `src/runner.py`
- Test: `tests/test_runner.py`

**Interfaces:**
- Consumes: ทุก module ก่อนหน้า; `apis` object duck-typed: `fetch_markets(limit)->raws`, `get_book(token_id)->dict`, `get_prices_history(token_id)->list`
- Produces:
  - `class ApiClient` (src/apis.py) — wrap ฟังก์ชัน network จริง
  - `class Runner(cfg, conn, broker, apis, risk, bankroll)`:
    - `.refresh_universe(now) -> int`
    - `.cycle_once(now: datetime) -> list[str]` — log lines; sequence: STOP file → flatten+sentinel; refresh universe ตามรอบ; ensure day anchor; exits (SL/TP/time); halt → flatten; profit lock → ข้าม entry; entries
    - `.flatten_all(reason, now) -> int`
    - `.status_lines() -> list[str]` (offline: cash + positions ที่ราคาเฉลี่ย)
  - Exit rules: mid ≤ avg−SL หรือ mid ≥ avg+TP หรือถือเกิน max_hold_hours → sell ที่ best_bid; ถ้า book ว่างใช้ last history price

- [ ] **Step 1: Write failing tests**

`tests/test_runner.py`:
```python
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
}


class FakeApis:
    def __init__(self, price=0.55):
        self.price = price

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
        base = NOW.timestamp()
        return [
            {"t": int(base - 600), "p": 0.50},
            {"t": int(base), "p": self.price},
        ]


@pytest.fixture()
def env(tmp_path):
    conn = journal.connect(str(tmp_path / "t.db"))
    journal.init_db(conn)
    broker = PaperBroker(conn, "paper", CFG)
    parts = {
        "conn": conn, "broker": broker, "apis": FakeApis(),
        "risk": RiskManager(CFG, root=tmp_path),
        "bankroll": Bankroll(conn, "paper", CFG),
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
    pos = journal.list_open(parts["conn"], "paper")[0]
    parts["apis"].price = 0.62  # mid 0.615 ≥ avg 0.55 + 0.04
    logs = r.cycle_once(NOW + timedelta(minutes=1))
    assert journal.count_open(parts["conn"], "paper") == 0
    assert any("tp" in ln for ln in logs)
    cash = parts["broker"].cash()
    assert cash > 10.0


def test_stop_loss_closes_position(parts):
    r = make_runner(parts)
    r.cycle_once(NOW)
    parts["apis"].price = 0.49  # mid 0.485 ≤ avg 0.55 - 0.03 แต่ SL เช็คที่ mid ของ token เดิม
    logs = r.cycle_once(NOW + timedelta(minutes=1))
    assert journal.count_open(parts["conn"], "paper") == 0
    assert any("sl" in ln or "time_stop" in ln for ln in logs)


def test_time_stop_closes_old_position(parts):
    r = make_runner(parts)
    r.cycle_once(NOW)
    later = NOW + timedelta(hours=7)
    logs = r.cycle_once(later)
    assert journal.count_open(parts["conn"], "paper") == 0
    assert any("time_stop" in ln for ln in logs)


def test_stop_file_flattens_and_skips(parts, tmp_path):
    r = make_runner(parts)
    r.cycle_once(NOW)
    (tmp_path / "STOP").write_text("", encoding="utf-8")
    parts["risk"] = RiskManager(CFG, root=tmp_path)
    r2 = Runner(CFG, parts["conn"], parts["broker"], parts["apis"],
                parts["risk"], parts["bankroll"])
    logs = r2.cycle_once(NOW + timedelta(minutes=1))
    assert journal.count_open(parts["conn"], "paper") == 0
    assert any("STOP" in ln for ln in logs)


def test_daily_loss_halt_flattens(parts):
    r = make_runner(parts)
    r.cycle_once(NOW)
    parts["apis"].price = 0.40  # mid 0.395: pnl = 2x(0.395-0.55)= -0.31 บน equity 10 => -3.1%
    conn = parts["conn"]
    journal.set_cash(conn, "paper", 1.0)  # บังคับ equity ต่ำกว่า anchor -20%
    logs = r.cycle_once(NOW + timedelta(minutes=1))
    assert journal.count_open(conn, "paper") == 0
    assert any("halt" in ln.lower() for ln in logs)


def test_status_lines_offline(parts):
    r = make_runner(parts)
    r.cycle_once(NOW)
    lines = r.status_lines()
    assert any("equity" in ln.lower() for ln in lines)
```

- [ ] **Step 2: Run verify FAIL**

Run: `python -m pytest tests/test_runner.py -v`
Expected: FAIL

- [ ] **Step 3: Implement**

`src/apis.py`:
```python
from src import clob_api, gamma_api


class ApiClient:
    def fetch_markets(self, limit: int = 100) -> list:
        return gamma_api.fetch_markets(limit=limit)

    def get_book(self, token_id: str) -> dict:
        return clob_api.get_book(token_id)

    def get_prices_history(self, token_id: str) -> list:
        return clob_api.get_prices_history(token_id)
```

`src/runner.py`:
```python
from datetime import datetime, timedelta, timezone

from src import journal
from src.clob_api import best_bid_ask, midpoint, spread_cents
from src.gamma_api import filter_universe
from src.signals import evaluate


class Runner:
    def __init__(self, cfg, conn, broker, apis, risk, bankroll):
        self.cfg = cfg
        self.conn = conn
        self.broker = broker
        self.apis = apis
        self.risk = risk
        self.bankroll = bankroll
        self.mode = cfg["mode"]
        self.universe = []
        self.cycles_since_refresh = 10 ** 9

    def _utcnow(self) -> datetime:
        return datetime.now(timezone.utc)

    def refresh_universe(self, now) -> int:
        raws = self.apis.fetch_markets(limit=100)
        self.universe = filter_universe(raws, self.cfg, now)
        self.cycles_since_refresh = 0
        return len(self.universe)

    def _quote(self, token_id):
        book = self.apis.get_book(token_id)
        bid, ask = best_bid_ask(book)
        mid = midpoint(bid, ask)
        return bid, ask, mid, spread_cents(bid, ask)

    def _last_price(self, token_id):
        try:
            history = self.apis.get_prices_history(token_id)
            return history[-1]["p"] if history else None
        except Exception:
            return None

    def _exit_reason(self, pos, mid, now):
        held = now - datetime.fromisoformat(pos["opened_at"])
        if held > timedelta(hours=float(self.cfg["max_hold_hours"])):
            return "time_stop"
        if mid <= pos["avg_price"] - self.cfg["stop_loss_cents"] / 100.0:
            return "sl"
        if mid >= pos["avg_price"] + self.cfg["take_profit_cents"] / 100.0:
            return "tp"
        return None

    def manage_exits(self, now):
        logs = []
        for pos in journal.list_open(self.conn, self.mode):
            bid, ask, mid, _ = self._quote(pos["token_id"])
            if mid is None:
                mid = self._last_price(pos["token_id"])
                bid = mid
            if mid is None:
                continue
            reason = self._exit_reason(pos, mid, now)
            if reason:
                realized = self.broker.sell(pos, bid=bid, reason=reason,
                                            ts=now.isoformat())
                logs.append(
                    f"SELL {pos['outcome']} {pos['question'][:40]} "
                    f"@{bid:.2f} reason={reason} pnl={realized:+.2f}")
        return logs

    def flatten_all(self, reason, now) -> int:
        count = 0
        for pos in journal.list_open(self.conn, self.mode):
            bid, _, _, _ = self._quote(pos["token_id"])
            if bid is None:
                bid = self._last_price(pos["token_id"])
            if bid is None:
                continue
            self.broker.sell(pos, bid=bid, reason=reason, ts=now.isoformat())
            count += 1
        return count

    def _marks_value(self):
        total = 0.0
        for pos in journal.list_open(self.conn, self.mode):
            _, _, mid, _ = self._quote(pos["token_id"])
            if mid is None:
                mid = pos["avg_price"]
            total += pos["shares"] * mid
        return total

    def scan_entries(self, now):
        logs = []
        mark_value = self._marks_value()
        equity = self.bankroll.equity(mark_value)
        day = now.astimezone(timezone.utc).date().isoformat()
        anchor = self.bankroll.ensure_anchor(day, equity)
        pnl_pct = self.bankroll.daily_pnl_pct(equity, anchor)
        halted = self.bankroll.is_halted(pnl_pct)
        locked = self.bankroll.is_locked(pnl_pct)

        if halted:
            closed = self.flatten_all("daily_loss_halt", now)
            if closed:
                logs.append(f"HALT: flattened {closed} position(s)")
            logs.append("HALT: daily loss cap reached, no new entries today")
            return logs

        for market in self.universe[: int(self.cfg["scan_limit_per_cycle"])]:
            if journal.count_open(self.conn, self.mode) >= \
                    int(self.cfg["max_open_positions"]):
                break
            yes = market["tokens"][0]
            no = market["tokens"][1]
            bid, ask, mid, spread = self._quote(yes["token_id"])
            if mid is None:
                continue
            history = self.apis.get_prices_history(yes["token_id"])
            signal = evaluate(history, yes_price=mid, spread=spread,
                              cfg=self.cfg,
                              now_ts=int(now.timestamp()))
            if signal["action"] != "buy":
                continue
            token = yes if signal["buy_outcome"] == "YES" else no
            if token is no:
                book_no = self._quote(no["token_id"])
                entry_price_cents = (book_no[1] or (1.0 - mid)) * 100.0
                spread_no = book_no[3]
            else:
                entry_price_cents = ask * 100.0
                spread_no = spread
            size = self.bankroll.position_size(equity)
            ok, why = self.risk.check(
                size=size,
                open_count=journal.count_open(self.conn, self.mode),
                spread_cents=spread_no,
                entry_price_cents=entry_price_cents,
                halted=False, locked=locked)
            if not ok:
                logs.append(f"SKIP {signal['buy_outcome']} "
                            f"{market['question'][:40]} reason={why}")
                continue
            entry_ask = self._quote(token["token_id"])[1]
            if entry_ask is None:
                continue
            pos, why = self.broker.buy(
                condition_id=market["condition_id"],
                question=market["question"],
                token_id=token["token_id"], outcome=token["outcome"],
                usd=size, ask=entry_ask)
            if pos is None:
                logs.append(f"SKIP entry reason={why}")
                break
            logs.append(f"BUY {token['outcome']} {market['question'][:40]} "
                        f"${size:.2f} @{entry_ask:.2f} "
                        f"delta={signal['delta_cents']:+.1f}c")
            break
        return logs

    def cycle_once(self, now) -> list:
        logs = []
        if self.risk.stop_file_exists():
            closed = self.flatten_all("kill_switch", now)
            logs.append(f"STOP file detected: flattened {closed} position(s)")
            return logs
        if not self.universe or self.cycles_since_refresh >= \
                int(self.cfg["universe_refresh_cycles"]):
            n = self.refresh_universe(now)
            logs.append(f"universe refreshed: {n} markets")
        logs.extend(self.manage_exits(now))
        logs.extend(self.scan_entries(now))
        self.cycles_since_refresh += 1
        return logs

    def status_lines(self) -> list:
        cash = self.broker.cash()
        positions = journal.list_open(self.conn, self.mode)
        est = sum(pos["shares"] * pos["avg_price"] for pos in positions)
        lines = [
            f"mode={self.mode} cash={cash:.2f} open_positions={len(positions)}",
            f"equity~={cash + est:.2f} (mark at avg price, offline estimate)",
        ]
        for pos in positions:
            lines.append(
                f"  #{pos['id']} {pos['outcome']} {pos['question'][:44]} "
                f"shares={pos['shares']:.2f} avg={pos['avg_price']:.2f}")
        return lines
```

- [ ] **Step 4: Run ALL tests**

Run: `python -m pytest -v`
Expected: ทุก file passed (รวม test_runner 8 cases)

- [ ] **Step 5: Commit**

```bash
git add src/apis.py src/runner.py tests/test_runner.py
git commit -m "feat: runner loop with exits, halt flatten, momentum entries"
```

---

### Task 10: CLI entrypoint + live broker (gated)

**Files:**
- Create: `main.py`, `src/live_broker.py`, `scripts/smoke_api.py`
- Modify: none

**Interfaces:**
- Produces:
  - `python main.py run [--config config.json]` — loop; live ต้องผ่าน `assert_live_allowed`
  - `python main.py status` — พิมพ์ status offline
  - `python main.py reset` — ลบ DB (paper เท่านั้น)
  - `live.assert_live_allowed(prompt=input) -> None` — raise RuntimeError ถ้าไม่ผ่าน 2 ชั้น
  - `live.build_client()` — py-clob-client (lazy import)
  - `live.place_fok(client, token_id, shares, price, side) -> dict`
  - `scripts/smoke_api.py` — read-only เช็ค API จริง

- [ ] **Step 1: Implement live broker**

`src/live_broker.py`:
```python
import os

CHAIN_ID_POLYGON = 137
HOST = "https://clob.polymarket.com"


def assert_live_allowed(prompt=input) -> None:
    if os.getenv("ALLOW_LIVE", "").strip().lower() != "true":
        raise RuntimeError(
            "LIVE blocked: set ALLOW_LIVE=true in .env first")
    if prompt("This places REAL orders. Type LIVE to confirm: ").strip() != "LIVE":
        raise RuntimeError("LIVE blocked: confirmation not typed")


def build_client():
    from py_clob_client.client import ClobClient

    pk = os.environ.get("PK")
    if not pk:
        raise RuntimeError("PK missing in environment (.env)")
    funder = os.getenv("FUNDER")
    if funder:
        client = ClobClient(HOST, key=pk, chain_id=CHAIN_ID_POLYGON,
                            signature_type=1, funder=funder)
    else:
        client = ClobClient(HOST, key=pk, chain_id=CHAIN_ID_POLYGON)
    client.set_api_creds(client.create_or_derive_api_creds())
    return client


def place_fok(client, token_id: str, shares: float, price: float,
              side: str) -> dict:
    from py_clob_client.order_builder.constants import BUY, SELL

    from py_clob_client.clob_types import OrderArgs, OrderType

    order = client.create_order(OrderArgs(
        token_id=token_id, price=round(price, 2),
        size=round(shares, 2), side=BUY if side == "BUY" else SELL))
    return client.post_order(order, OrderType.FOK)
```

- [ ] **Step 2: Implement CLI**

`main.py`:
```python
import argparse
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from src.apis import ApiClient
from src.bankroll import Bankroll
from src.config import load_config
from src.journal import connect, init_db
from src.live_broker import assert_live_allowed
from src.paper_broker import PaperBroker
from src.risk import RiskManager
from src.runner import Runner

ROOT = Path(__file__).resolve().parent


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
    conn, runner = build_components(cfg, os.getenv("DB_PATH", "bot.db"))
    print(f"[start] mode={cfg['mode']} poll={cfg['poll_interval_seconds']}s")
    print("[warn] trading involves risk; losses can reach the daily cap")
    try:
        while True:
            started = time.time()
            try:
                for line in runner.cycle_once(runner._utcnow()):
                    print(f"[{time.strftime('%H:%M:%S')}] {line}", flush=True)
            except Exception as exc:
                print(f"[error] cycle failed: {exc!r}", flush=True)
            elapsed = time.time() - started
            time.sleep(max(1.0, cfg["poll_interval_seconds"] - elapsed))
    except KeyboardInterrupt:
        print("\n[stop] saved state; bye")
    finally:
        conn.close()


def cmd_status(cfg):
    conn, runner = build_components(cfg, os.getenv("DB_PATH", "bot.db"))
    for line in runner.status_lines():
        print(line)
    conn.close()


def cmd_reset(cfg):
    if cfg["mode"] != "paper":
        print("refuse: reset allowed in paper mode only")
        sys.exit(1)
    db = Path(os.getenv("DB_PATH", "bot.db"))
    if db.exists():
        db.unlink()
        print(f"removed {db}")
    print("paper state cleared")


def main():
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Polymarket momentum bot")
    parser.add_argument("command", nargs="?", default="run",
                        choices=["run", "status", "reset"])
    parser.add_argument("--config", default=str(ROOT / "config.json"))
    args = parser.parse_args()
    cfg = load_config(args.config)
    if args.command == "run":
        cmd_run(cfg)
    elif args.command == "status":
        cmd_status(cfg)
    else:
        cmd_reset(cfg)


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Smoke script**

`scripts/smoke_api.py`:
```python
from src.apis import ApiClient
from src.clob_api import best_bid_ask, midpoint, spread_cents
from src.config import load_config
from src.gamma_api import filter_universe
from datetime import datetime, timezone


def main():
    apis = ApiClient()
    cfg = load_config()
    raws = apis.fetch_markets(limit=100)
    universe = filter_universe(raws, cfg, datetime.now(timezone.utc))
    print(f"universe: {len(universe)} markets")
    for market in universe[:5]:
        yes = market["tokens"][0]
        bid, ask = best_bid_ask(apis.get_book(yes["token_id"]))
        history = apis.get_prices_history(yes["token_id"])
        last = history[-1]["p"] if history else float("nan")
        print(f"- {market['question'][:60]}")
        print(f"  vol24h={market['volume24hr']:.0f} "
              f"bid={bid} ask={ask} spread={spread_cents(bid, ask)} "
              f"mid={midpoint(bid, ask)} last_hist={last}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Manual verify**

Run: `python -m pytest -v` → all pass
Run: `python main.py status` → พิมพ์ mode=cash/equity ไม่ crash
Run: `python scripts/smoke_api.py` (ต้องต่อ net) → พิมพ์ 5 market พร้อมราคา

- [ ] **Step 5: Commit**

```bash
git add main.py src/live_broker.py scripts/smoke_api.py
git commit -m "feat: CLI entrypoint, gated live broker, api smoke script"
```

---

### Task 11: README (Thai) + final verification

**Files:**
- Create: `README.md`

- [ ] **Step 1: Write README**

`README.md`: ภาษาไทย ประกอบด้วยหัวข้อ:
1. **คำเตือน** — ไม่ใช่คำแนะนำการลงทุน; บอทไม่การันตีกำไร; เงิน $10 คือทุนเรียนรู้; เช็คข้อกำหนด Polymarket + กฎหมายในประเทศผู้ใช้ก่อนเทรดจริง
2. **ติดตั้ง** — Python 3.10+, `python -m venv .venv`, pip install -r requirements.txt, copy `.env.example` → `.env`
3. **เริ่มแบบไม่มีบัญชี (paper)** — `python main.py run`; เงินสมมุติ $10; ดูสถานะ `python main.py status`; เริ่มใหม่ `python main.py reset`
4. **เปิดบัญชี Polymarket จริง** — สมัครด้วย email → ระบบสร้าง Magic wallet; deposit USDC (Polygon); วิธี export private key จาก wallet settings แล้วเก็บใน `.env` (`PK`, `FUNDER` = address wallet ในหน้า settings); ห้าม commit `.env`
5. **Go-live checklist** — paper ≥ 7 วันและ positive/acceptable drawdown; ตั้ง `ALLOW_LIVE=true`; รันแล้วพิมพ์ `LIVE`; เริ่ม config `max_position_pct` ต่ำ; ตรวจสอบด้วยเงินจริง $1 ก่อนครั้งแรก
6. **Kill switch** — สร้างไฟล์ `STOP` ในโฟลเดอร์ → บอทปิดทุกไม้และหยุด
7. **พารามิเตอร์ config.json** — ตารางอธิบายทุก key
8. **กลยุทธ์** — สรุป entry/exit/halt จาก spec
9. **Known limitations** — paper fill เต็มจำนวน, slippage คงที่, live broker ต้องทดสอบด้วยเงินน้อยก่อน

- [ ] **Step 2: Final full verification**

Run: `python -m pytest -v` → all pass
Run: `python main.py status` → OK
Run: `python scripts/smoke_api.py` → OK (มีเน็ต)
Run: `python main.py run` 30 วินาที → เห็น log universe refreshed + cycle; Ctrl+C สุภาพ

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: thai readme with setup, go-live checklist, kill switch"
```
