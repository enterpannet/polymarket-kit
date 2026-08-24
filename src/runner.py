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
        self.scan_offset = 0
        self.cycles = 0

    def _utcnow(self) -> datetime:
        return datetime.now(timezone.utc)

    def refresh_universe(self, now) -> int:
        raws = self.apis.fetch_markets(
            limit=int(self.cfg["universe_size"]) + 80)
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
            bid, _, mid, _ = self._quote(pos["token_id"])
            if mid is None:
                mid = self._last_price(pos["token_id"])
                bid = mid
            if mid is None or bid is None:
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
            self.broker.sell(pos, bid=bid, reason=reason,
                             ts=now.isoformat())
            count += 1
        return count

    def _marks_value(self) -> float:
        total = 0.0
        for pos in journal.list_open(self.conn, self.mode):
            _, _, mid, _ = self._quote(pos["token_id"])
            if mid is None:
                mid = pos["avg_price"]
            total += pos["shares"] * mid
        return total

    def _scan_window(self) -> list:
        n = len(self.universe)
        if n == 0:
            return []
        limit = min(int(self.cfg["scan_limit_per_cycle"]), n)
        window = [self.universe[(self.scan_offset + i) % n]
                  for i in range(limit)]
        self.scan_offset = (self.scan_offset + limit) % n
        return window

    def scan_entries(self, now):
        from collections import Counter

        logs = []
        reasons = Counter()
        best = None
        evaluated = 0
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
            logs.append(
                f"cycle {self.cycles} | open {journal.count_open(self.conn, self.mode)}"
                f"/{int(self.cfg['max_open_positions'])} | eq ${equity:.2f}"
                f" | day {pnl_pct * 100:+.1f}% | HALT - no scanning today")
            return logs

        for market in self._scan_window():
            open_count = journal.count_open(self.conn, self.mode)
            if open_count >= int(self.cfg["max_open_positions"]):
                break
            yes = market["tokens"][0]
            no = market["tokens"][1]
            _, ask_yes, mid_yes, spread_yes = self._quote(yes["token_id"])
            if mid_yes is None:
                reasons["no_quote"] += 1
                continue
            history = self.apis.get_prices_history(yes["token_id"])
            signal = evaluate(history, yes_price=mid_yes, spread=spread_yes,
                              cfg=self.cfg, now_ts=int(now.timestamp()))
            evaluated += 1
            if signal["action"] != "buy":
                reasons[signal["reason"]] += 1
                d = abs(signal["delta_cents"])
                if best is None or d > best[0]:
                    best = (d, signal["delta_cents"], market["question"])
                continue
            if signal["buy_outcome"] == "YES":
                token = yes
                entry_price_cents = (ask_yes or mid_yes) * 100.0
                spread_for_gate = spread_yes
            else:
                token = no
                bid_no, ask_no, mid_no, spread_no = self._quote(
                    no["token_id"])
                ref = ask_no if ask_no is not None else \
                    (1.0 - mid_yes if mid_no is None else mid_no)
                entry_price_cents = ref * 100.0
                spread_for_gate = spread_no
            size = self.bankroll.position_size(equity)
            ok, why = self.risk.check(
                size=size, open_count=open_count,
                spread_cents=spread_for_gate,
                entry_price_cents=entry_price_cents,
                halted=False, locked=locked)
            if not ok:
                reasons[why] += 1
                logs.append(f"SKIP {signal['buy_outcome']} "
                            f"{market['question'][:40]} reason={why}")
                continue
            entry_ask = self._quote(token["token_id"])[1]
            if entry_ask is None:
                continue
            pos, buy_why = self.broker.buy(
                condition_id=market["condition_id"],
                question=market["question"],
                token_id=token["token_id"], outcome=token["outcome"],
                usd=size, ask=entry_ask, opened_at=now.isoformat())
            if pos is None:
                logs.append(f"SKIP entry reason={buy_why}")
                break
            logs.append(f"BUY {token['outcome']} {market['question'][:40]} "
                        f"${size:.2f} @{entry_ask:.2f} "
                        f"delta={signal['delta_cents']:+.1f}c")
            break

        reason_txt = " ".join(f"{k}x{v}"
                              for k, v in reasons.most_common()) or "clean"
        best_txt = ""
        if best is not None:
            best_txt = f' | best {best[1]:+.1f}c "{best[2][:32]}"'
        logs.append(
            f"cycle {self.cycles} | open "
            f"{journal.count_open(self.conn, self.mode)}"
            f"/{int(self.cfg['max_open_positions'])} | eq ${equity:.2f} | day"
            f" {pnl_pct * 100:+.1f}% | scanned {evaluated}: {reason_txt}"
            f"{best_txt}")
        return logs

    def cycle_once(self, now) -> list:
        self.cycles += 1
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
            f"mode={self.mode} cash={cash:.2f} "
            f"open_positions={len(positions)}",
            f"equity~={cash + est:.2f} (mark at avg price, offline estimate)",
        ]
        for pos in positions:
            lines.append(
                f"  #{pos['id']} {pos['outcome']} {pos['question'][:44]} "
                f"shares={pos['shares']:.2f} avg={pos['avg_price']:.2f}")
        return lines
