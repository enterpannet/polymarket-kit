import pytest
import requests

from src import net


class FakeResp:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def patch_session(monkeypatch, outcomes, sleeps):
    calls = {"n": 0}

    def fake_get(url, params=None, timeout=None):
        idx = min(calls["n"], len(outcomes) - 1)
        item = outcomes[idx]
        calls["n"] += 1
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(net.SESSION, "get", fake_get)
    monkeypatch.setattr(net.time, "sleep", lambda s: sleeps.append(s))
    return calls


def test_retries_on_503_then_succeeds(monkeypatch):
    sleeps = []
    calls = patch_session(
        monkeypatch,
        [FakeResp(503), FakeResp(200, {"ok": True})],
        sleeps)
    data = net.get_json("http://x", attempts=3, sleep=lambda s: sleeps.append(s))
    assert data == {"ok": True}
    assert calls["n"] == 2
    assert sleeps == [1.0]


def test_gives_up_after_attempts(monkeypatch):
    sleeps = []
    calls = patch_session(monkeypatch, [FakeResp(503)], sleeps)
    with pytest.raises(net.TransientError):
        net.get_json("http://x", attempts=3, sleep=lambda s: sleeps.append(s))
    assert calls["n"] == 3
    assert sleeps == [1.0, 2.0]


def test_connection_error_retries_then_succeeds(monkeypatch):
    sleeps = []
    calls = patch_session(
        monkeypatch,
        [requests.ConnectionError("dns"), FakeResp(200, {"a": 1})],
        sleeps)
    assert net.get_json("http://x", attempts=3,
                        sleep=lambda s: sleeps.append(s)) == {"a": 1}
    assert calls["n"] == 2


def test_non_retryable_status_fails_fast(monkeypatch):
    sleeps = []
    calls = patch_session(monkeypatch, [FakeResp(404)], sleeps)
    with pytest.raises(requests.HTTPError):
        net.get_json("http://x", attempts=3, sleep=lambda s: sleeps.append(s))
    assert calls["n"] == 1
    assert sleeps == []


def test_backoff_seconds():
    assert net.backoff_seconds(30, offline=False) == 30
    assert net.backoff_seconds(30, offline=True) == 120
    assert net.backoff_seconds(10, offline=True) == 40
