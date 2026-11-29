from fetch_goalie_meta import fetch_catches, missing_goalie_ids


def test_missing_goalie_ids_filters_out_cached():
    ids = [111, 222, 333]
    cache = {"111": "L"}
    assert missing_goalie_ids(ids, cache) == [222, 333]


def test_missing_goalie_ids_empty_cache_returns_all():
    assert missing_goalie_ids([1, 2], {}) == [1, 2]


class FakeResponse:
    def __init__(self, status_code=200, json_data=None):
        self.status_code = status_code
        self.headers = {}
        self._json_data = json_data or {}

    def json(self):
        return self._json_data

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.exceptions.HTTPError(f"{self.status_code} error")


def test_fetch_catches_retries_on_transient_error_via_shared_wrapper(monkeypatch):
    responses = [FakeResponse(502), FakeResponse(200, json_data={"shootsCatches": "L"})]
    monkeypatch.setattr("nhl_api.requests.get", lambda url, timeout: responses.pop(0))
    monkeypatch.setattr("nhl_api.time.sleep", lambda seconds: None)
    monkeypatch.setattr("fetch_goalie_meta.time.sleep", lambda seconds: None)

    assert fetch_catches(8478872) == "L"
