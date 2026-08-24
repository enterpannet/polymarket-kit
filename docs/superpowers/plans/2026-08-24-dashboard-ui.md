# Dashboard UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox syntax.

**Goal:** หน้าเว็บ realtime dashboard (`python main.py ui`) แสดง equity/positions/trades พร้อม animation โดยไม่เพิ่ม dependency

**Architecture:** stdlib ThreadingHTTPServer + SSE, state builder เป็น pure function ทดสอบได้, frontend static 3 ไฟล์ใน `dashboard/`

**Spec:** docs/superpowers/specs/2026-08-24-polymarket-momentum-bot-design.md §11

## Global Constraints

- ห้ามเพิ่ม dependency ใหม่ (stdlib เท่านั้น)
- ไม่มี CDN/external fetch ใน frontend
- Static serve เฉพาะ 3 ไฟล์ที่รู้จัก (กัน path traversal)
- SSE interval 2s; equity snapshot write throttle ≥5s; marks cache TTL 15s
- ทุก endpoint error → JSON {"error": ...} ไม่ crash server

---

### Task 1: config ui_port

- Modify: `src/config.py` (DEFAULTS += `"ui_port": 8500`), `tests/test_config.py` required set += ui_port
- Steps: update test → red → impl → green → commit `feat: ui_port config`

### Task 2: journal equity_points

- Modify: `src/journal.py`, `tests/test_journal.py`
- Interfaces:
  - `add_equity_point(conn, mode, ts: float, equity: float) -> None` — INSERT OR REPLACE + prune เกิน 3000 จุด (เก็บล่าสุด)
  - `list_equity_points(conn, mode) -> list[dict]` [{ts, equity}] เรียง asc
- Tests: roundtrip, ordering, prune limit, upsert same-ts replaces
- Commit `feat: equity points persistence`

### Task 3: build_state pure logic

- Create: `src/dashboard.py`, `tests/test_dashboard.py`
- Interfaces:
  - `build_state(conn, cfg: dict, marks: dict[str, float | None], now: datetime) -> dict`
    keys: `server_time, mode, cash, equity, positions[{id,question,outcome,shares,avg_price,mid,mark,unrealized,held_seconds}], trades[<=20 desc {ts,action,outcome,price,usd,pnl,reason,question}], day{anchor,pnl_pct,halted,locked}, curve[{ts,equity}]`
    - mark = mid ?? avg_price; unrealized = shares*(mark-avg); equity = cash+Σmark; day flags ผ่าน Bankroll.ensure_anchor/daily_pnl_pct/is_halted/is_locked; curve = list_equity_points
  - `fetch_marks(token_ids: list[str], cache_ttl_s: float = 15, now: float | None = None) -> dict[str, float | None]` — module cache `_MARKS_CACHE`; ใช้ clob_api.best_bid_ask/midpoint, exception → None; injectable quote_fn for tests
- Tests: equity math w/ mixed marks(None), halted flag, trades order/limit, held_seconds, fetch_marks cache hit/miss/expiry via fake quote_fn counter
- Commit `feat: dashboard state builder + marks cache`

### Task 4: HTTP server + SSE

- Modify: `src/dashboard.py`
- Interfaces:
  - `make_handler(state_fn, static_dir)` -> BaseHTTPRequestHandler subclass; routes `/`,`/style.css`,`/app.js`,`/api/state`,`/api/stream`
  - `serve_forever(cfg, db_path, port=8500, open_browser=True) -> None` — ThreadingHTTPServer; stream loop push every 2s, record equity point throttled ≥5s, marks refresh ตาม TTL; KeyboardInterrupt → graceful shutdown; port busy → exit พร้อมข้อความ
- Verify manual: run server, `curl /api/state`, `curl -N /api/stream` เห็น event ไหล, browser เปิดได้
- Commit `feat: dashboard http server with sse`

### Task 5: Frontend (index/style/app)

- Create: `dashboard/index.html`, `dashboard/style.css`, `dashboard/app.js`
- Sections/animations ตาม spec §11; EventSource reconnect; count-up helper; flash up/down; gauge scale [-25%,+35%] clamp; SVG polyline curve normalize min/max; banner slide-down on halted/locked
- Commit `feat: dashboard frontend with live animations`

### Task 6: CLI wiring + README + verify

- Modify: `main.py` (choices += "ui"; cmd_ui), `README.md` (section Dashboard)
- Verify: full pytest; start bot paper + `python main.py ui`; curl checks; Playwright screenshot (webapp-testing skill) เช็ค element ครบ
- Commit `feat: ui command + docs`
