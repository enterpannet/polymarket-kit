import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if (sys.stdout.encoding or "").lower().replace("-", "") != "utf8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from datetime import datetime, timezone

from src.apis import ApiClient
from src.clob_api import best_bid_ask, midpoint, spread_cents
from src.config import load_config
from src.gamma_api import filter_universe


def main():
    apis = ApiClient()
    cfg = load_config()
    raws = apis.fetch_markets(limit=100)
    universe = filter_universe(raws, cfg, datetime.now(timezone.utc))
    print(f"universe: {len(universe)} markets")
    for market in universe[:5]:
        yes = market["tokens"][0]
        bid, ask = best_bid_ask(apis.get_book(yes["token_id"]))
        history = apis.get_prices_history(yes["token_id"])
        last = history[-1]["p"] if history else float("nan")
        print(f"- {market['question'][:60]}")
        print(f"  vol24h={market['volume24hr']:.0f} "
              f"bid={bid} ask={ask} spread={spread_cents(bid, ask)} "
              f"mid={midpoint(bid, ask)} last_hist={last}")


if __name__ == "__main__":
    main()
