"""Rate-limited ChEMBL and UniProt HTTP client with bounded retries."""

from __future__ import annotations

import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


CHEMBL_API = "https://www.ebi.ac.uk/chembl/api/data"
USER_AGENT = "DTI-Screening-Platform/1.0"


class ChEMBLRequestError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class ChEMBLApiClient:
    def __init__(
        self,
        delay_seconds: float = 0.2,
        retries: int = 5,
        timeout_seconds: int = 60,
        opener=None,
        sleeper=None,
        clock=None,
    ):
        if delay_seconds < 0:
            raise ValueError("Request delay cannot be negative.")
        if retries < 1:
            raise ValueError("Retry count must be at least one.")
        self.delay_seconds = delay_seconds
        self.retries = retries
        self.timeout_seconds = timeout_seconds
        self._opener = opener or urlopen
        self._sleep = sleeper or time.sleep
        self._clock = clock or time.monotonic
        self._last_request_at: float | None = None

    def _wait_for_rate_limit(self) -> None:
        now = self._clock()
        if self._last_request_at is not None:
            remaining = self.delay_seconds - (now - self._last_request_at)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request_at = self._clock()

    def _read(self, url: str, accept: str) -> bytes:
        request = Request(
            url,
            headers={"Accept": accept, "User-Agent": USER_AGENT},
        )
        for attempt in range(self.retries):
            self._wait_for_rate_limit()
            try:
                with self._opener(request, timeout=self.timeout_seconds) as response:
                    return response.read()
            except HTTPError as error:
                retryable = error.code == 429 or 500 <= error.code < 600
                if not retryable or attempt + 1 == self.retries:
                    raise ChEMBLRequestError(
                        f"HTTP {error.code} while requesting {url}",
                        status_code=error.code,
                    ) from error
                retry_after = error.headers.get("Retry-After") if error.headers else None
                try:
                    retry_after_seconds = float(retry_after) if retry_after else 0
                except ValueError:
                    retry_after_seconds = 0
                backoff = min(0.5 * (2**attempt), 30)
                self._sleep(max(backoff, retry_after_seconds))
            except (URLError, TimeoutError, OSError) as error:
                if attempt + 1 == self.retries:
                    raise ChEMBLRequestError(
                        f"Network failure while requesting {url}: {error}"
                    ) from error
                self._sleep(min(0.5 * (2**attempt), 30))
        raise ChEMBLRequestError(f"Request failed after {self.retries} attempts: {url}")

    def get_json(self, path: str, params: dict | None = None) -> dict:
        query = urlencode(params or {})
        url = f"{CHEMBL_API}/{path}" + (f"?{query}" if query else "")
        try:
            return json.loads(self._read(url, "application/json").decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ChEMBLRequestError(f"Invalid JSON response from {url}") from error

    def get_text(self, url: str) -> str:
        try:
            return self._read(url, "text/plain").decode("utf-8")
        except UnicodeDecodeError as error:
            raise ChEMBLRequestError(f"Invalid text response from {url}") from error
