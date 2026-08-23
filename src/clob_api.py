import requests

CLOB_URL = "https://clob.polymarket.com"


def get_book(token_id: str) -> dict:
    resp = requests.get(f"{CLOB_URL}/book",
                        params={"token_id": token_id}, timeout=20)
    resp.raise_for_status()
    return resp.json()


def best_bid_ask(book: dict):
    bids = book.get("bids") or []
    asks = book.get("asks") or []
    best_bid = max((float(b["price"]) for b in bids), default=None)
    best_ask = min((float(a["price"]) for a in asks), default=None)
    return best_bid, best_ask


def midpoint(bid, ask):
    if bid is None or ask is None:
        return None
    return (bid + ask) / 2.0


def spread_cents(bid, ask):
    if bid is None or ask is None:
        return None
    return round((ask - bid) * 100.0, 6)


def get_prices_history(token_id: str, interval: str = "6h",
                       fidelity: int = 5) -> list:
    params = {"market": token_id, "interval": interval, "fidelity": fidelity}
    resp = requests.get(f"{CLOB_URL}/prices-history", params=params,
                        timeout=20)
    resp.raise_for_status()
    history = resp.json().get("history", [])
    points = [{"t": int(point["t"]), "p": float(point["p"])}
              for point in history]
    points.sort(key=lambda x: x["t"])
    return points
