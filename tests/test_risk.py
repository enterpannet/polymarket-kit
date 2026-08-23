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
