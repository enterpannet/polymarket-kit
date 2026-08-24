import json
from datetime import datetime, timedelta

import requests

GAMMA_URL = "https://gamma-api.polymarket.com/markets"


def _loads(value):
    if isinstance(value, str):
        return json.loads(value)
    return value


def _parse_end(end_str):
    if not end_str:
        return None
    try:
        return datetime.fromisoformat(end_str.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch_markets(limit: int = 200) -> list:
    params = {
        "active": "true",
        "closed": "false",
        "order": "volume24hr",
        "ascending": "false",
        "limit": min(limit, 500),
    }
    resp = requests.get(GAMMA_URL, params=params, timeout=20)
    resp.raise_for_status()
    return resp.json()


def parse_market(raw: dict):
    try:
        outcomes = _loads(raw.get("outcomes"))
        token_ids = _loads(raw.get("clobTokenIds"))
        if not isinstance(outcomes, list) or not isinstance(token_ids, list):
            return None
        if len(outcomes) != 2 or len(token_ids) != 2:
            return None
        return {
            "condition_id": raw["conditionId"],
            "question": raw["question"],
            "end_date": _parse_end(raw.get("endDate")),
            "volume24hr": float(raw.get("volume24hr") or 0),
            "liquidity": float(raw.get("liquidityNum")
                               or raw.get("liquidity") or 0),
            "tokens": [
                {"outcome": outcomes[i], "token_id": str(token_ids[i])}
                for i in range(2)
            ],
        }
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


def filter_universe(raws: list, cfg: dict, now: datetime) -> list:
    parsed = []
    for raw in raws:
        m = parse_market(raw)
        if m is None:
            continue
        if m["volume24hr"] < cfg["min_volume_24hr"]:
            continue
        if m["liquidity"] < cfg["min_liquidity"]:
            continue
        if m["end_date"] is None:
            continue
        if m["end_date"] <= now + timedelta(hours=cfg["max_hold_hours"]):
            continue
        parsed.append(m)
    parsed.sort(key=lambda m: m["volume24hr"], reverse=True)
    return parsed[: cfg["universe_size"]]
