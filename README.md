# Polymarket Momentum Bot

บอทเทรดกลยุทธ์ Momentum บน [Polymarket](https://polymarket.com) พร้อมระบบบริหารทุนแบบร้อยละของพอร์ต รันโหมด **paper trading** (เงินสมมุติ) เป็นค่าเริ่มต้น

## คำเตือน - อ่านก่อน

- ซอฟต์แวร์นี้ **ไม่ใช่คำแนะนำการลงทุน** และ **ไม่มีการการันตีกำไร**
- การเทรด prediction market ความเสี่ยงสูงมาก บอทสามารถ **ขาดทุนถึงเพดานที่ตั้งไว้ได้ทุกวัน**
- ทุน $10 ควรถือเป็น "ทุนเรียนรู้" ไม่ใช่แหล่งรายได้
- โปรดตรวจสอบ **ข้อกำหนดการใช้งานของ Polymarket** และ **กฎหมายในประเทศของคุณ** ก่อนเทรดจริง (Polymarket ห้ามใช้งานในบางประเทศ)
- ห้าม share private key กับใคร และห้าม commit ไฟล์ `.env`

## ติดตั้ง

ต้องมี Python 3.10+ :

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env   # กรอกภายหลังเมื่อจะเทรดจริงเท่านั้น
```

## เริ่มใช้งานแบบไม่ต้องมีบัญชี (Paper Trading)

```powershell
.\.venv\Scripts\python main.py run      # เริ่มบอท (เงนสมมุติ $10 ตาม config.json)
.\.venv\Scripts\python main.py status   # ดูสถานะ cash/ไม้ที่ถือ
.\.venv\Scripts\python main.py reset    # ล้างสถานะ paper เริ่มใหม่
```

ทุก 60 วินาที บอทจะ: สแกน market → คำนวณ momentum → ซ้้าย/ขายตามกฎ → พิมพ์ log ให้ดู ทดลองรันไว้หลายวันเพื่อดูว่ากลยุทธ์ทำงานจริงแบบไหน โดยไม่เสียเงินจริง

## เปิดบัญชี Polymarket + เติมเงิน (เมื่อพร้อมเทรดจริง)

1. ไปที่ polymarket.com สมัครด้วย email (ระบบจะสร้าง wallet ให้อัตโนมัติ) หรือเชื่อม wallet เอง
2. เติมเงิน: deposit USDC บน network **Polygon** (ดูปุ่ม Deposit ในเว็บ มีหลายช่องทางเช่น card/transfer)
3. หา private key: Settings > Export Private Key (wallet แบบ email ต้องตั้ง password export ก่อน) — key นี้คือ "กุญแจบ้าน" เก็บเฉพาะในไฟล์ `.env` ของเครื่องตัวเอง
4. กรอก `.env`:
   ```
   PK=0x...              # private key ที่ export
   FUNDER=0x...          # address wallet ของคุณบน Polymarket (ดูในหน้า Settings)
   ALLOW_LIVE=true       # ปลดล็อคโหมด live
   ```

## Go-Live Checklist

- [ ] รัน paper mode มาแล้วอย่างน้อย 7 วัน และผลลัพธ์ acceptable (ไม่ติดลบหนัก)
- [ ] เข้าใจว่า `-daily_loss_cap_pct` คือเงินที่ยอมเสียจริง
- [ ] `config.json`: mode = "live", `max_position_pct` เริ่มต่ำ (0.05-0.10)
- [ ] รัน `python main.py run` แล้ว **พิมพ์ LIVE** ยืนยัน
- [ ] ครั้งแรก ๆ ตรวจสอบออเดอร์จริงบนเว็บด้วยตา และเริ่มด้วยเงินน้อย ($1)

## Dashboard UI (ดูบอทแบบ realtime)

รันบอทปกติ (`start-bot.cmd` หรือ `python main.py run`) dashboard จะ **เปิดใน browser ให้อัตโนมัติ** ที่ http://127.0.0.1:8500 — อยู่ใน process เดียวกัน กด Ctrl+C ปิดพร้อมกัน · ปิด auto-start ได้ที่ `config.json` → `"ui_autostart": false` · หรือเปิดแยกต่างหาก: `python main.py ui`

## Kill Switch

สร้างไฟล์ชื่อ `STOP` ในโฟลเดอร์โปรเจกต์:

```powershell
New-Item STOP
```

บอทจะ **ขายไม้ที่ถือทั้งหมดและหยุดทันที** ในรอบถัดไป ลบไฟล์เพื่อใช้งานต่อ

## กลยุทธ์ (Momentum)

- **เข้า**: ราคา YES ขยับ ≥ +3¢ ใน 10 นาที และ volume 24ชม./liquidity ผ่านเกณฑ์ → ซื้อฝั่งที่กำลังวิ่ง (YES ขึ้น = ซื้อ YES, YES ลง = ซื้อ NO) โดยราคาฝั่งที่ซื้อ ≤ 90¢ และ spread ≤ 2¢
- **ออก**: กำไร +4¢ / ขาดทุน -3¢ / ถือครบ 6 ชั่วโมง — อะไรมาก่อนหยุดก่อน
- **เบรก**: ขาดทุนวันละ -20% ของ equity เริ่มวัน → ปิดทุกไม้+หยุดถึงพรุ่งนี้; กำไรวัน +30% → หยุดเข้าไม้ใหม่ (เก็บกำไร)
- **ทุน**: ไม้ละ 10% ของ equity ปัจจุบัน (ทุน $10 = ไม้ละ ~$1, ทุน $100 = ไม้ละ ~$10) — ขยาย/หดอัตโนมัติ

## พารามิเตอร์ config.json

| Key | ค่าเริ่มต้น | ความหมาย |
|---|---|---|
| mode | paper | paper หรือ live |
| poll_interval_seconds | 30 | รอบสแกน |
| paper_starting_balance | 10.0 | เงินสมุติเริ่มต้น |
| max_position_pct | 0.10 | ขนาดไม้ต่อไม้ (% ของ equity) |
| max_open_positions | 3 | จำนวนไม้สูงสุดพร้อมกัน |
| daily_loss_cap_pct | 0.20 | ขาดทุนวันละเท่านี้ → halt |
| daily_profit_lock_pct | 0.30 | กำไรวันละเท่านี้ → lock ไม่เข้าเพิ่ม |
| lookback_minutes | 10 | หน้าต่างวัด momentum |
| entry_threshold_cents | 2.0 | ขยับเท่านี้ถึงเข้า |
| max_entry_price_cents | 90.0 | ไม่ซื้อ token แพงกว่านี้ |
| max_spread_cents | 3.0 | spread กว้างกว่านี้ไม่เข้า |
| stop_loss_cents / take_profit_cents | 3 / 4 | SL/TP |
| max_hold_hours | 6 | ถือนานสุดกี่ชั่วโมง |
| min_order_usd | 1.0 | order ขั้นต่ำ (กติกา Polymarket) |
| slippage_bps | 50 | slippage จำลองใน paper (0.5%) |
| min_volume_24hr / min_liquidity | 10000 / 5000 | ตัวกรองคุณภาพ market |
| scan_limit_per_cycle | 20 | จำนวน market ต่อรอบ (หมุนเวียนครบทุกตัว) |

## ตรวจสอบ API connection

```powershell
.\.venv\Scripts\python scripts\smoke_api.py
```

## Known Limitations

- Paper fill เป็น "เต็มจำนวนทันที" ไม่จำลอง partial fill/queue position จริง
- Slippage เป็นค่าคงที่ ไม่อ่านความลึก order book
- Live broker ใช้ py-clob-client FOK order — **ต้องทดสอบด้วยเงินจริง $1 ก่อนใช้จริงเสมอ**
- Momentum บน prediction market มักสวนทางใกล้จบ event — ระบบกรอง endDate และราคา ≤90¢ แล้ว แต่ความเสี่ยงยังอยู่
