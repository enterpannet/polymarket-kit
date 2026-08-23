import pytest

from src import journal
from src.paper_broker import PaperBroker

CFG = {"slippage_bps": 50, "paper_starting_balance": 10.0}


@pytest.fixture()
def broker():
    conn = journal.connect(":memory:")
    journal.init_db(conn)
    b = PaperBroker(conn, "paper", CFG)
    yield b
    conn.close()


def BUYKW(**over):
    kw = dict(condition_id="0xc1", question="Q?", token_id="111",
              outcome="YES", usd=1.0, ask=0.50)
    kw.update(over)
    return kw


def test_buy_slips_price_and_records(broker):
    pos, why = broker.buy(**BUYKW())
    assert why == "ok" and pos is not None
    assert pos["avg_price"] == pytest.approx(0.5025)
    assert pos["shares"] == pytest.approx(1.99)
    assert broker.cash() == pytest.approx(9.0)


def test_buy_clamps_to_cash(broker):
    pos, why = broker.buy(**BUYKW(usd=50.0))
    assert why == "ok"
    assert broker.cash() == pytest.approx(0.0, abs=1e-6)
    assert pos["shares"] * pos["avg_price"] <= 10.0 + 1e-6


def test_sell_realizes_pnl_restores_cash(broker):
    pos, _ = broker.buy(**BUYKW())
    pnl = broker.sell(pos, bid=0.55, reason="tp", ts="T")
    assert pnl == pytest.approx(round(1.99 * (0.54725 - 0.5025), 2))
    assert broker.cash() == pytest.approx(10.09)
    assert journal.count_open(broker.conn, "paper") == 0


def test_sell_missing_bid_refuses(broker):
    pos, _ = broker.buy(**BUYKW())
    with pytest.raises(ValueError):
        broker.sell(pos, bid=None, reason="x")


def test_insufficient_cash_no_trade(broker):
    broker.set_cash(0.0)
    pos, why = broker.buy(**BUYKW())
    assert pos is None and why == "insufficient_cash"
