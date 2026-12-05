import gzip
import json
import urllib.error

import pytest

from backend.ingest._http import HttpError, HttpFetcher


class Response:
    def __init__(self, body: bytes, headers: dict[str, str] | None = None) -> None:
        self._body = body
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "Response":
        return self

    def __exit__(self, *args: object) -> bool:
        return False


class Opener:
    def __init__(self, items: list[object]) -> None:
        self.items = list(items)
        self.requests = []

    def open(self, request, timeout):  # noqa: ANN001 - urllib signature
        self.requests.append(request)
        item = self.items.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


def make_fetcher(tmp_path, items, **kwargs):
    opener = Opener(items)
    fetcher = HttpFetcher(
        cache_dir=tmp_path,
        opener=opener,
        min_interval=0,
        sleep=lambda _: None,
        retries=kwargs.pop("retries", 3),
        **kwargs,
    )
    return fetcher, opener


def test_cache_avoids_second_network_call(tmp_path):
    body = json.dumps({"ok": True}).encode()
    fetcher, opener = make_fetcher(tmp_path, [Response(body)])
    assert fetcher.get_json("https://example.test/a.json") == {"ok": True}
    assert fetcher.get_json("https://example.test/a.json") == {"ok": True}
    assert len(opener.requests) == 1
    assert fetcher.stats.calls == 1
    assert fetcher.stats.cache_hits == 1


def test_gzip_is_decompressed(tmp_path):
    body = gzip.compress(b'{"value": 33.0}')
    fetcher, _ = make_fetcher(tmp_path, [Response(body, {"Content-Encoding": "gzip"})])
    assert fetcher.get_json("https://example.test/gzip.json") == {"value": 33.0}


def test_rate_limit_is_retried(tmp_path):
    body = b'{"ok": true}'
    error = urllib.error.HTTPError("https://example.test", 429, "too many", None, None)
    fetcher, opener = make_fetcher(tmp_path, [error, Response(body)])
    assert fetcher.get_json("https://example.test/retry.json") == {"ok": True}
    assert len(opener.requests) == 2


def test_forbidden_is_not_retried(tmp_path):
    error = urllib.error.HTTPError("https://example.test", 403, "forbidden", None, None)
    fetcher, opener = make_fetcher(tmp_path, [error])
    with pytest.raises(HttpError) as caught:
        fetcher.get_text("https://example.test/blocked.txt")
    assert caught.value.status == 403
    assert len(opener.requests) == 1


def test_user_agent_and_accept_encoding_are_sent(tmp_path):
    fetcher, opener = make_fetcher(
        tmp_path, [Response(b"x")], user_agent="PIPO Test test@example.com"
    )
    fetcher.get_text("https://example.test/ua.txt")
    request = opener.requests[0]
    assert request.get_header("User-agent") == "PIPO Test test@example.com"
    assert request.get_header("Accept-encoding") == "gzip, deflate"


def test_network_errors_exhaust_retries(tmp_path):
    error = urllib.error.URLError("offline")
    fetcher, opener = make_fetcher(tmp_path, [error, error, error])
    with pytest.raises(HttpError) as caught:
        fetcher.get_text("https://example.test/offline.txt")
    assert caught.value.status == 0
    assert len(opener.requests) == 3
