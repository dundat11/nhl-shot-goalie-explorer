from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import requests

from nhl_api import fetch_with_retry, _retry_after_seconds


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


def test_fetch_with_retry_retries_on_429_with_http_date_retry_after(monkeypatch):
    retry_at = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=0))
    responses = [FakeResponse(429, headers={"Retry-After": retry_at}), FakeResponse(200, json_data={"ok": True})]
    monkeypatch.setattr("nhl_api.requests.get", lambda url, timeout: responses.pop(0))
    monkeypatch.setattr("nhl_api.time.sleep", lambda seconds: None)

    response = fetch_with_retry("http://example.com", max_retries=3)
    assert response.json() == {"ok": True}


def test_retry_after_seconds_parses_numeric_string():
    assert _retry_after_seconds("5", attempt=0) == 5.0


def test_retry_after_seconds_parses_http_date():
    retry_at = datetime.now(timezone.utc) + timedelta(seconds=30)
    seconds = _retry_after_seconds(format_datetime(retry_at), attempt=0)
    assert 25 <= seconds <= 30


def test_retry_after_seconds_falls_back_to_backoff_when_unparseable():
    assert _retry_after_seconds("not-a-valid-value", attempt=2) == 2 ** 2


def test_retry_after_seconds_falls_back_to_backoff_when_absent():
    assert _retry_after_seconds(None, attempt=1) == 2 ** 1
