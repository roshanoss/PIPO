"""Test doubles for the SEC client; no network is used by the default test suite."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional


class FakeFetcher:
    def __init__(
        self,
        json_map: Optional[dict[str, Any]] = None,
        text_map: Optional[dict[str, str]] = None,
    ) -> None:
        self.json_map = json_map or {}
        self.text_map = text_map or {}
        self.calls: list[tuple[str, str]] = []

    def get_json(self, url: str, *, refresh: bool = False) -> Any:
        self.calls.append(("json", url))
        if url not in self.json_map:
            raise AssertionError(f"unexpected JSON URL: {url}")
        return self.json_map[url]

    def get_text(self, url: str, *, refresh: bool = False) -> str:
        self.calls.append(("text", url))
        if url not in self.text_map:
            raise AssertionError(f"unexpected text URL: {url}")
        return self.text_map[url]


class BoomFetcher:
    """Fails loudly if touched; proves a warm cache made no network calls."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def get_json(self, url: str, *, refresh: bool = False) -> Any:
        self.calls.append(("json", url))
        raise AssertionError(f"network JSON call on a warm cache: {url}")

    def get_text(self, url: str, *, refresh: bool = False) -> str:
        self.calls.append(("text", url))
        raise AssertionError(f"network text call on a warm cache: {url}")


def load_json(name: str) -> Any:
    path = Path(__file__).resolve().parent / "fixtures" / name
    return json.loads(path.read_text(encoding="utf-8"))


def load_text(name: str) -> str:
    path = Path(__file__).resolve().parent / "fixtures" / name
    return path.read_text(encoding="utf-8")
