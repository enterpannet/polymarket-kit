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
