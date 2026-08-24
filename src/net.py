import time

import requests

SESSION = requests.Session()
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
BASE_DELAY_S = 1.0


class TransientError(Exception):
    pass


def get_json(url, params=None, timeout=20, attempts=MAX_ATTEMPTS,
             sleep=time.sleep):
    delay = BASE_DELAY_S
    last = None
    for attempt in range(attempts):
        try:
            resp = SESSION.get(url, params=params, timeout=(5, timeout))
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in RETRYABLE_STATUS:
                raise TransientError(f"HTTP {resp.status_code}")
            resp.raise_for_status()
        except (requests.ConnectionError, requests.Timeout,
                TransientError) as exc:
            last = exc
            if attempt < attempts - 1:
                sleep(delay)
                delay *= 2
    raise last


def backoff_seconds(base_interval: float, offline: bool) -> float:
    if offline:
        return min(max(base_interval * 4.0, 30.0), 120.0)
    return base_interval
