"""Shared retry/backoff wrapper for calls to the NHL API, used by every fetch script."""

import time
import requests


def fetch_with_retry(url: str, timeout: int = 10, max_retries: int = 3) -> requests.Response:
    """GET a URL, retrying on 429s (honoring Retry-After when present) and
    transient network errors with exponential backoff. Raises the last
    error if every attempt fails."""
    last_exc: Exception | None = None

    for attempt in range(max_retries):
        try:
            response = requests.get(url, timeout=timeout)
        except requests.exceptions.RequestException as e:
            last_exc = e
            time.sleep(2 ** attempt)
            continue

        if response.status_code == 429:
            wait = float(response.headers.get("Retry-After", 2 ** attempt))
            last_exc = requests.exceptions.HTTPError(f"429 Too Many Requests for url: {url}")
            time.sleep(wait)
            continue

        response.raise_for_status()
        return response

    raise last_exc
