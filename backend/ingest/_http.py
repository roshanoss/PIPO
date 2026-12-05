"""Small, polite HTTP client for SEC endpoints.

SEC asks automated clients to send a descriptive User-Agent with a contact address and
to stay below roughly ten requests per second. Every response is cached on disk so a
demo re-run never re-downloads a filing.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

DEFAULT_USER_AGENT = "PIPO Hackathon dev@example.com"
DEFAULT_CACHE_DIR = Path(__file__).resolve().parent / ".cache" / "edgar"
MAX_REQUESTS_PER_SECOND = 8.0


class EdgarError(RuntimeError):
    """Base error for EDGAR work; messages are safe to show to an analyst."""


class HttpError(EdgarError):
    def __init__(self, url: str, status: int, detail: str = "") -> None:
        self.url = url
        self.status = status
        self.detail = detail
        suffix = f" (HTTP {status})" if status else ""
        detail_part = f": {detail[:240]}" if detail else ""
        super().__init__(f"request to {url} failed{suffix}{detail_part}")


@dataclass
class HttpStats:
    """Observed network work, used by the offline tests and the verify gates."""

    calls: int = 0
    cache_hits: int = 0
    bytes: int = 0
    urls: list[str] = field(default_factory=list)

    def reset(self) -> None:
        self.calls = 0
        self.cache_hits = 0
        self.bytes = 0
        self.urls.clear()


class HttpFetcher:
    """Rate-limited, cached GET client.

    ``opener`` and the clock/sleep hooks are injectable so tests stay offline and fast.
    """

    def __init__(
        self,
        *,
        user_agent: Optional[str] = None,
        cache_dir: Optional[Path | str] = None,
        min_interval: Optional[float] = None,
        timeout: float = 45.0,
        retries: int = 3,
        opener: Any = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.user_agent = (
            user_agent
            or os.environ.get("SEC_USER_AGENT")
            or DEFAULT_USER_AGENT
        )
        self.cache_dir = Path(cache_dir or os.environ.get("PIPO_CACHE_DIR") or DEFAULT_CACHE_DIR)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_interval = (
            1.0 / MAX_REQUESTS_PER_SECOND if min_interval is None else float(min_interval)
        )
        self.timeout = timeout
        self.retries = max(1, int(retries))
        self.stats = HttpStats()
        self._clock = clock
        self._sleep = sleep
        self._last_request = -1e9
        self._lock = threading.Lock()
        self._opener = opener or urllib.request.build_opener()

    def _throttle(self) -> None:
        with self._lock:
            now = self._clock()
            wait = self._last_request + self.min_interval - now
            if wait > 0:
                self._sleep(wait)
            self._last_request = self._clock()

    def _cache_path(self, url: str, suffix: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
        return self.cache_dir / "http" / f"{digest}{suffix}"

    def get_bytes(self, url: str, *, refresh: bool = False, suffix: str = ".bin") -> bytes:
        path = self._cache_path(url, suffix)
        if path.exists() and not refresh:
            self.stats.cache_hits += 1
            return path.read_bytes()

        path.parent.mkdir(parents=True, exist_ok=True)
        last_error: Optional[BaseException] = None
        for attempt in range(self.retries):
            self._throttle()
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": self.user_agent,
                    "Accept-Encoding": "gzip, deflate",
                    "Accept": "*/*",
                },
            )
            try:
                with self._opener.open(request, timeout=self.timeout) as response:
                    data = response.read()
                    if response.headers.get("Content-Encoding") == "gzip":
                        data = gzip.decompress(data)
                    self.stats.calls += 1
                    self.stats.bytes += len(data)
                    self.stats.urls.append(url)
                    tmp = path.with_name(path.name + ".tmp")
                    tmp.write_bytes(data)
                    os.replace(tmp, path)
                    return data
            except urllib.error.HTTPError as exc:
                last_error = exc
                if exc.code == 429 or 500 <= exc.code < 600:
                    self._sleep(0.4 * (2**attempt))
                    continue
                detail = ""
                try:
                    detail = exc.read().decode("utf-8", "replace")
                except Exception:  # pragma: no cover - defensive
                    pass
                raise HttpError(url, exc.code, detail) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = exc
                self._sleep(0.4 * (2**attempt))
        raise HttpError(url, 0, f"failed after {self.retries} attempts: {last_error}")

    def get_text(self, url: str, *, refresh: bool = False) -> str:
        return self.get_bytes(url, refresh=refresh, suffix=".txt").decode("utf-8", "replace")

    def get_json(self, url: str, *, refresh: bool = False) -> Any:
        return json.loads(self.get_text(url, refresh=refresh))
