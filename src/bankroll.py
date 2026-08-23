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
        sized = math.floor(raw / tick + 1e-9) * tick
        sized = min(max(sized, 0.0), equity)
        if sized < float(self.cfg["min_order_usd"]):
            return 0.0
        return round(sized, 2)

    def ensure_anchor(self, day: str, equity: float) -> float:
        anchor = journal.get_day_anchor(self.conn, self.mode, day)
        if anchor is None:
            journal.set_day_anchor(self.conn, self.mode, day, equity)
            return round(equity, 2)
        return anchor

    def daily_pnl_pct(self, equity: float, anchor: float) -> float:
        if anchor <= 1e-9:
            return -1.0
        return (equity - anchor) / anchor

    def is_halted(self, pnl_pct: float) -> bool:
        return pnl_pct <= -float(self.cfg["daily_loss_cap_pct"])

    def is_locked(self, pnl_pct: float) -> bool:
        return pnl_pct >= float(self.cfg["daily_profit_lock_pct"])
