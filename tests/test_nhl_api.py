import requests

from nhl_api import fetch_with_retry


class FakeResponse:
    def __init__(self, status_code=200, headers=None, json_data=None):
        self.status_code = status_code
        self.headers = headers or {}
        self._json_data = json_data or {}

    def json(self):
        return self._json_data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code} error")


def test_fetch_with_retry_returns_on_first_success(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "nhl_api.requests.get",
        lambda url, timeout: calls.append(url) or FakeResponse(200, json_data={"ok": True}),
    )
    response = fetch_with_retry("http://example.com", max_retries=3)
    assert response.json() == {"ok": True}
    assert len(calls) == 1


def test_fetch_with_retry_retries_on_429_then_succeeds(monkeypatch):
    responses = [FakeResponse(429, headers={"Retry-After": "0"}), FakeResponse(200, json_data={"ok": True})]
    monkeypatch.setattr("nhl_api.requests.get", lambda url, timeout: responses.pop(0))
    monkeypatch.setattr("nhl_api.time.sleep", lambda seconds: None)

    response = fetch_with_retry("http://example.com", max_retries=3)
    assert response.json() == {"ok": True}


def test_fetch_with_retry_raises_after_exhausting_retries(monkeypatch):
    monkeypatch.setattr("nhl_api.requests.get", lambda url, timeout: FakeResponse(429))
    monkeypatch.setattr("nhl_api.time.sleep", lambda seconds: None)

    try:
        fetch_with_retry("http://example.com", max_retries=2)
        assert False, "expected an exception"
    except requests.exceptions.HTTPError:
        pass


def test_fetch_with_retry_retries_on_502_then_succeeds(monkeypatch):
    responses = [FakeResponse(502), FakeResponse(200, json_data={"ok": True})]
    monkeypatch.setattr("nhl_api.requests.get", lambda url, timeout: responses.pop(0))
    monkeypatch.setattr("nhl_api.time.sleep", lambda seconds: None)

    response = fetch_with_retry("http://example.com", max_retries=3)
    assert response.json() == {"ok": True}


def test_fetch_with_retry_raises_immediately_on_404_without_retrying(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "nhl_api.requests.get",
        lambda url, timeout: calls.append(url) or FakeResponse(404),
    )

    try:
        fetch_with_retry("http://example.com", max_retries=3)
        assert False, "expected an exception"
    except requests.exceptions.HTTPError:
        pass
    assert len(calls) == 1
