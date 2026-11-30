"""Shared retry/backoff wrapper for calls to the NHL API, used by every fetch script."""

import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests


def _retry_after_seconds(value: str | None, attempt: int) -> float:
    """Retry-After is valid as either a number of seconds or an HTTP-date (RFC 9110).
    Fall back to exponential backoff if the header is absent or unparseable as either."""
    if value is not None:
        try:
            return max(float(value), 0)
        except ValueError:
            pass
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            return max((retry_at - datetime.now(timezone.utc)).total_seconds(), 0)
        except (TypeError, ValueError):
            pass
    return 2 ** attempt


def fetch_with_retry(url: str, timeout: int = 10, max_retries: int = 3) -> requests.Response:
    """GET a URL, retrying on 429s (honoring Retry-After when present), 5xx server
    errors, and transient network errors, all with exponential backoff. 4xx errors
    other than 429 are not transient and raise immediately. Raises the last error
    if every attempt fails."""
    last_exc: Exception | None = None

    for attempt in range(max_retries):
        try:
            response = requests.get(url, timeout=timeout)
        except requests.exceptions.RequestException as e:
            last_exc = e
            time.sleep(2 ** attempt)
            continue

        if response.status_code == 429:
            wait = _retry_after_seconds(response.headers.get("Retry-After"), attempt)
            last_exc = requests.exceptions.HTTPError(f"429 Too Many Requests for url: {url}")
            time.sleep(wait)
            continue

        if response.status_code >= 500:
            last_exc = requests.exceptions.HTTPError(f"{response.status_code} error for url: {url}")
            time.sleep(2 ** attempt)
            continue

        response.raise_for_status()
        return response

    raise last_exc
