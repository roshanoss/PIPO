"""One whitespace normalizer and quote locator for the whole backend.

`backend/agents/verify.py` already normalizes whitespace before checking a quote. Ingest
and the UI must use the *same* rule, otherwise a passage can be "traceable" in one place
and not in another. This module re-exports that normalizer and adds an offset-preserving
locator for the source drawer.
"""

from __future__ import annotations

import re
from typing import Optional

try:  # The canonical implementation lives with the verifier.
    from backend.agents.verify import normalize_ws as _normalize_ws
except ImportError:  # pragma: no cover - allows running from inside backend/
    from agents.verify import normalize_ws as _normalize_ws  # type: ignore


def normalize_ws(text: str) -> str:
    """Collapse runs of whitespace to one space and trim, preserving every other character."""
    return _normalize_ws(text or "")


def _normalized_with_map(text: str) -> tuple[str, list[int]]:
    """Return the normalized string plus the original index of every normalized char."""
    chars: list[str] = []
    origin: list[int] = []
    previous_space = False
    for index, char in enumerate(text or ""):
        if char.isspace():
            if previous_space:
                continue
            chars.append(" ")
            origin.append(index)
            previous_space = True
        else:
            chars.append(char)
            origin.append(index)
            previous_space = False
    return "".join(chars), origin


def find_quote(text: str, quote: str) -> Optional[tuple[int, int]]:
    """Locate ``quote`` in ``text`` using the verifier's whitespace rule.

    Returns ``(start, end)`` offsets into the original ``text`` so the source drawer can
    highlight the exact span, or ``None`` when the quote is absent.
    """
    needle = normalize_ws(quote)
    if not needle:
        return None
    haystack, origin = _normalized_with_map(text)
    index = haystack.find(needle)
    if index < 0:
        return None
    end_index = index + len(needle) - 1
    if end_index >= len(origin):  # pragma: no cover - defensive
        return None
    return origin[index], origin[end_index] + 1


def quote_in_text(text: str, quote: str) -> bool:
    return find_quote(text, quote) is not None


__all__ = ["find_quote", "normalize_ws", "quote_in_text"]
