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

    def buy(self, *, condition_id, question, token_id, outcome, usd, ask,
            opened_at=None):
        if ask is None or ask <= 0:
            return None, "no_quote"
        fill = round(ask * (1.0 + self.slippage), 6)
        shares = math.floor((usd / fill) * 100.0) / 100.0
        cost = shares * fill
        cash = self.cash()
        if cash < float(self.cfg.get("min_order_usd", 1.0)):
            return None, "insufficient_cash"
        if cost > cash + 1e-9:
            shares = math.floor((cash / fill) * 100.0) / 100.0
            cost = shares * fill
        if shares <= 0:
            return None, "zero_shares"
        pos_id = journal.open_position(self.conn, {
            "mode": self.mode, "condition_id": condition_id,
            "question": question, "token_id": token_id, "outcome": outcome,
            "shares": shares, "avg_price": fill, "opened_at": opened_at,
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
