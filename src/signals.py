def price_change_cents(history: list, lookback_seconds: int,
                       now_ts=None) -> float:
    if len(history) < 2:
        return 0.0
    now_ts = now_ts if now_ts is not None else history[-1]["t"]
    target = now_ts - lookback_seconds
    base = min(history, key=lambda h: abs(h["t"] - target))
    return (history[-1]["p"] - base["p"]) * 100.0


def evaluate(history: list, yes_price, spread, cfg: dict,
             now_ts=None) -> dict:
    result = {"action": "hold", "buy_outcome": None, "delta_cents": 0.0,
              "reason": ""}

    def hold(reason):
        result["reason"] = reason
        return result

    if yes_price is None or spread is None:
        return hold("no_quote")

    if len(history) < 2:
        return hold("short_history")

    last_t = now_ts if now_ts is not None else history[-1]["t"]
    if last_t - history[-1]["t"] > cfg["stale_history_seconds"]:
        return hold("stale_history")

    delta = price_change_cents(history, cfg["lookback_minutes"] * 60,
                               now_ts=last_t)
    result["delta_cents"] = round(delta, 2)

    if abs(delta) < cfg["entry_threshold_cents"]:
        return hold("thin_move")

    if spread > cfg["max_spread_cents"]:
        return hold("spread_too_wide")

    if delta > 0:
        if yes_price * 100.0 > cfg["max_entry_price_cents"]:
            return hold("entry_price_too_high")
        result.update(action="buy", buy_outcome="YES", reason="momentum_up")
    else:
        no_price = (1.0 - yes_price) * 100.0
        if no_price > cfg["max_entry_price_cents"]:
            return hold("entry_price_too_high")
        result.update(action="buy", buy_outcome="NO", reason="momentum_down")
    return result
