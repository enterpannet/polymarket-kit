import os

CHAIN_ID_POLYGON = 137
HOST = "https://clob.polymarket.com"


def assert_live_allowed(prompt=input) -> None:
    if os.getenv("ALLOW_LIVE", "").strip().lower() != "true":
        raise RuntimeError("LIVE blocked: set ALLOW_LIVE=true in .env first")
    if prompt("This places REAL orders. Type LIVE to confirm: ").strip() != "LIVE":
        raise RuntimeError("LIVE blocked: confirmation not typed")


def build_client():
    from py_clob_client.client import ClobClient

    pk = os.environ.get("PK")
    if not pk:
        raise RuntimeError("PK missing in environment (.env)")
    funder = os.getenv("FUNDER")
    if funder:
        client = ClobClient(HOST, key=pk, chain_id=CHAIN_ID_POLYGON,
                            signature_type=1, funder=funder)
    else:
        client = ClobClient(HOST, key=pk, chain_id=CHAIN_ID_POLYGON)
    client.set_api_creds(client.create_or_derive_api_creds())
    return client


def place_fok(client, token_id: str, shares: float, price: float,
              side: str) -> dict:
    from py_clob_client.clob_types import OrderArgs, OrderType
    from py_clob_client.order_builder.constants import BUY, SELL

    order = client.create_order(OrderArgs(
        token_id=token_id, price=round(price, 2),
        size=round(shares, 2), side=BUY if side == "BUY" else SELL))
    return client.post_order(order, OrderType.FOK)
