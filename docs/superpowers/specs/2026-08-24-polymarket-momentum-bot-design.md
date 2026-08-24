# Polymarket Momentum Bot — Design Doc

- Date: 2026-08-24
- Status: Approved by user (design level)
- Capital context: เริ่มจากทุน ~$10 แต่ทุกการคำนวณใช้ **เปอร์เซ็นต์ของ equity** ไม่ผูกกับตัวเลข $10

## 1. เป้าหมาย / ไม่อยู่ในขอบเขต

**เป้าหมาย:** บอทเทรดกลยุทธ์ Momentum บน Polymarket พร้อมระบบบริหารทุนแบบสัดส่วน, paper trading เป็นค่าเริ่มต้น, มี risk rails บังคับทุกโหมด

**Non-goals:** arbitrage scanner, HFT/WebSocket realtime, copy-whale, UI dashboard, multi-exchange

**ข้อจำกัดที่ยอมรับ:** ทุนน้อย, order ขั้นต่ำ Polymarket คือ $1, ผลลัพธ์ทางการเงินไม่การันตี อาจขาดทุนถึงเพดานที่ตั้งไว้ได้

## 2. สถาปัตยกรรม

```
polymarket-bot/
├── config.json           # พารามิเตอร์ทั้งหมด (กลยุทธ์ + ความเสี่ยง)
├── .env.example          # template key สำหรับ live mode
├── requirements.txt      # requests, python-dotenv, py-clob-client, pytest
├── main.py               # CLI: python main.py run|status|reset
├── src/
│   ├── gamma_api.py      # ค้นหา market (Gamma API)
│   ├── clob_api.py       # ราคา/orderbook/prices-history (CLOB API)
│   ├── signals.py        # คำนวณสัญญาณ momentum
│   ├── bankroll.py       # equity, ขนาดไม้, เพดานรายวัน
│   ├── risk.py           # pre-trade gates + kill switch
│   ├── paper_broker.py   # จำลอง fills + portfolio (default)
│   ├── live_broker.py    # ส่งออเดอร์จริง (py-clob-client, ล็อคไว้)
│   ├── journal.py        # SQLite: trades, positions, snapshots, price cache
│   └── state.py          # shared state helpers
└── README.md             # คู่มือภาษาไทยครบวงจร
```

## 3. Data sources (public, ไม่ต้อง auth)

- **Gamma API** `GET https://gamma-api.polymarket.com/markets` — ค้น market: `active=true&closed=false&order=volume24hr&ascending=false&limit=100`
  - ใช้ฟิลด์: `question`, `clobTokenIds`, `outcomes`, `volume24hr`, `liquidityNum`, `endDate`
  - Filter: binary (2 outcomes), `volume24hr ≥ min_volume_24hr`, `liquidityNum ≥ min_liquidity`, `endDate` ห่างจากนี้ > `max_hold_hours`
- **CLOB API** `GET https://clob.polymarket.com/book?token_id=` — best bid/ask, spread
- **CLOB API** `GET https://clob.polymarket.com/prices-history?market=<tokenId>&interval=6h&fidelity=5` — series ราคาย้อนหลังสำหรับคำนวณ momentum ทันที (ไม่ต้องรอ warmup)

Polling interval default: 60 วินาที (config ได้)

## 4. กลยุทธ์ Momentum

**Entry (ซื้อฝั่งที่กำลังเคลื่อน):**
1. `ΔP = P(ตอนนี้) − P(lookback_minutes ago)` จาก prices-history
2. `ΔP ≥ entry_threshold_cents` (default 3¢) → ซื้อ token นั้นที่ ask
3. Guards: `spread ≤ max_spread_cents` (default 2¢), ราคาปัจจุบันของ token ≤ `max_entry_price_cents` (default 90¢ — ไม่ไล่ฝั่งใกล้ตัดสินแล้ว), ผ่าน risk gate ทุกข้อ

**Exit (อะไรถึงก่อนเด้งก่อน):**
- Take-profit: `take_profit_cents` (default +4¢)
- Stop-loss: `stop_loss_cents` (default −3¢)
- Time-stop: ถือเกิน `max_hold_hours` (default 6 ชม.) → ปิดที่ market
- ปิดทั้งหมดเมื่อ kill switch ทำงาน

## 5. Bankroll Manager (src/bankroll.py)

- `equity_now = cash + Σ(mark value ของไม้ที่ถือ)` — mark-to-market ที่ mid ทุกรอบ
- `position_size = round_to_tick(equity_now × max_position_pct)` clamp `[min_order_usd, equity]`
  - ทุน $10, 10% → ไม้ละ $1 · ทุน $100 → ไม้ละ $10
- เริ่ม "วัน" ใหม่ที่ 00:00 UTC: snapshot `day_start_equity`
- **Daily loss halt:** `(equity_now − day_start_equity) / day_start_equity ≤ −daily_loss_cap_pct` → ปิดทุกไม้ + ห้ามเปิดไม้ใหม่จนวันถัดไป
- **Daily profit lock:** บวกเกิน `+daily_profit_lock_pct` (default 30%) → ห้ามเปิดไม้ใหม่ในวันนั้น (ปล่อยให้ไม้เก่าวิ่งตาม SL/TP)

## 6. Risk Gates (src/risk.py) — บังคับทุกโหมด

1. `size ≥ min_order_usd` ($1) และ `size ≤ equity × max_position_pct`
2. จำนวนไม้เปิด `< max_open_positions` (default 3)
3. ยังไม่ trigger daily loss halt / profit lock
4. ไฟล์ `STOP` อยู่ใน root → flatten + หยุดทันที (kill switch แบบ manual)
5. Market ต้องผ่าน liquidity/spread/end-date filters ทุกครั้งก่อนส่งคำสั่ง

## 7. Brokers

- **PaperBroker (default):** fill ที่ `ask × (1 + slippage_bps)` (default 50 bps); SL/TP ตรวจทุกรอบด้วย bid/ask ปัจจุบัน; balance เป็นตัวเลขใน SQLite
- **LiveBroker:** ใช้ `py-clob-client`; สร้าง/derive API key จาก private key อัตโนมัติครั้งแรก; ส่ง FOK limit order ที่ราคา ask; ตรวจ balance USDC จริงจาก chain
  - **ล็อค 2 ชั้น:** `.env` ต้องมี `ALLOW_LIVE=true` **และ** ยืนยันด้วย typing `LIVE` ตอน startup ทุกครั้ง

## 8. Persistence & Error handling

- SQLite เดียว `bot.db`: trades, open positions, equity snapshots, day anchors, price cache → รีสตาร์ทแล้ว resume ได้ ไม่หายไม้
- API error → retry exponential backoff (max 3) แล้วข้าม market นั้นรอบเดียว ไม่ crash
- Loop หลัก try/except รอบตัว พิมพ์ error แล้วทำงานต่อ; Ctrl+C → บันทึก state แล้วออกสุภาพ

## 9. Testing

- **Unit tests (pytest):**
  - bankroll: สูตร sizing/clamp/equity/day-anchor/halt-trigger จากตัวเลข synthetic
  - signals: คำนวณ ΔP จาก series ปลอม (ขึ้น/ลง/flat/noise)
  - risk: ทุก gate reject/allow ถูกต้อง รวม STOP file
  - paper broker: fill/slippage/SL/TP ครบ
- **Smoke test (read-only):** สคริปต์ยิง Gamma+CLOB จริง 1 รอบ พิมพ์ top markets + ราคา พิสูจน์ว่า API layer ใช้งานได้

## 10. README (ไทย)

1. เปิดบัญชี Polymarket + wallet, วิธีเติม USDC ฝั่ง Polygon
2. ติดตั้ง Python + deps, รัน paper mode
3. Checklist ก่อนเปิด live (ทดลอง paper ≥ 1 สัปดาห์, เข้าใจว่าขาดทุนได้, export private key ปลอดภัย)
4. Disclaimer: ไม่ใช่คำแนะนำการลงทุน, ตรวจข้อกำหนด/กฎหมายในเขตอำนาจศาลของผู้ใช้

## Known limitations (บันทึกตรงไปตรงมา)

- Paper fill เป็นแบบ "เต็มจำนวนทันที" — ไม่จำลอง queue/partial fill จริง
- Slippage เป็นค่าคงที่ ไม่ใช่ depth-aware (v2 อาจอ่าน book depth)
- Momentum บน prediction market มัก mean-revert ใกล้ 0/100% — จึง filter เฉพาะ market ที่ endDate ไกลและราคากลาง ๆ (ไม่เข้าไม้เมื่อราคา >90¢)

## 11. Dashboard UI (เพิ่มเมื่อ 2026-08-24, ผู้ใช้อนุมัติทางเลือก A Stdlib Offline)

**เป้าหมาย:** หน้าเว็บ localhost ดูการทำงาน/การเปลี่ยนแปลงของบอทแบบ realtime พร้อม animation — รันเป็น process แยกจากบอท (`python main.py ui`) เปิดดูขณะบอทเทรดได้

**Tech:** stdlib `ThreadingHTTPServer` + SSE push ทุก 2 วินาที (ไม่เพิ่ม dependency), frontend vanilla JS/CSS ไฟล์สถิตใน `dashboard/`, กราฟ SVG/canvas เขียนเอง ไม่ใช้ CDN

**Endpoints:** `/`, `/style.css`, `/app.js` (static จากโฟลเดอร์ dashboard/ เท่านั้น) · `/api/state` (JSON snapshot) · `/api/stream` (SSE event `state`)

**Data flow:** อ่าน `bot.db` (cash/positions/trades/day anchor) + ดึง best bid/ask จริงจาก CLOB เฉพาะ token ที่ถือ (cache TTL 15s, พลาด → fallback avg price) · บันทึก equity snapshot ลง table `equity_points` ทุก ≥5s ขณะเปิด dashboard (prune เกิน 3000 จุด) — กราฟคือประวัติช่วง session ที่เปิดดู

**UI sections + animation:** status dot pulse · equity count-up + curve · Day P&L gauge พร้อมเส้น halt(-20%)/lock(+30%) · position cards flash เขียว/แดงเมื่อ mid เปลี่ยน + countdown เวลาถือ · trade feed slide-in ใหม่บนสุด · banner HALT/LOCK slide-down
