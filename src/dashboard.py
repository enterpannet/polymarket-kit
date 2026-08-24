import json
import time
from datetime import datetime

from src import journal
from src.bankroll import Bankroll


_MARKS_CACHE = {}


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
