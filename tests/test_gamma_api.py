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
    out = filter_universe([mk_raw(vol=500), mk_raw(liq=100), mk_raw()],
                          CFG, NOW)
    assert [m["condition_id"] for m in out] == ["0xc1"]


def test_filter_drops_soon_expiring():
    soon = mk_raw(end="2026-08-24T06:00:00Z")
    out = filter_universe([soon], CFG, NOW)
    assert out == []


def test_filter_sorts_by_volume_and_caps_size():
    raws = [mk_raw(cid=f"0x{i}", vol=float(i)) for i in range(1, 51)]
    cfg = dict(CFG, universe_size=5, min_volume_24hr=0, min_liquidity=0)
    out = filter_universe(raws, cfg, NOW)
    assert len(out) == 5
    assert out[0]["condition_id"] == "0x50"
