"""Deterministic verification: a Metric is verified only if its quote is in the cited passage
and the metric's value parses out of that quote. No LLM involved."""

from __future__ import annotations

import math
import re
from typing import Iterable, Optional

from shared.schemas import Metric, Passage

_SCALE_WORDS = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}

_NUMBER_RE = re.compile(
    r"(?P<open>\()?\s*\$?\s*(?P<open2>\()?\s*\$?\s*"
    r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?P<close>\s*\))?"
    r"(?:\s*(?P<scale>thousand|million|billion|trillion)\b|\s*(?P<pct>%|percent\b))?"
    r"(?P<close2>\s*\))?",
    re.IGNORECASE,
)

# Unit -> multiplier from the metric's stated value to an absolute amount.
# Units not listed here are treated as already absolute (scale 1).
_UNIT_SCALES = {
    "usd_thousands": 1e3,
    "thousands": 1e3,
    "usd_millions": 1e6,
    "millions": 1e6,
    "usd_billions": 1e9,
    "billions": 1e9,
    "shares_thousands": 1e3,
    "shares_millions": 1e6,
}

_REL_TOL = 1e-9


_DECLARED_SCALE_RE = re.compile(r"\bin (thousands|millions|billions)\b", re.IGNORECASE)


def _match_to_value(m: re.Match) -> tuple[float, bool]:
    """(value, is_bare): is_bare is True when the number has no scale word or percent sign."""
    value = float(m.group("num").replace(",", ""))
    scale = m.group("scale")
    if scale:
        value *= _SCALE_WORDS[scale.lower()]
    negative = bool(m.group("open") or m.group("open2")) and bool(m.group("close") or m.group("close2"))
    return (-value if negative else value), not (scale or m.group("pct"))


def parse_numbers(text: str) -> list[float]:
    """All numbers in `text` as absolute values: '$1.2 billion' -> 1.2e9, '(1,234)' -> -1234, '37%' -> 37."""
    return [_match_to_value(m)[0] for m in _NUMBER_RE.finditer(text)]


def declared_scale(text: str) -> Optional[float]:
    """Scale a table declares for its bare numbers, e.g. '(in millions, except per share data)' -> 1e6."""
    m = _DECLARED_SCALE_RE.search(text)
    return _SCALE_WORDS[m.group(1).lower().rstrip("s")] if m else None


def parse_number(text: str) -> Optional[float]:
    """The first number in `text`, or None if there is none."""
    numbers = parse_numbers(text)
    return numbers[0] if numbers else None


def unit_scale(unit: str) -> float:
    """Multiplier that turns a value stated in `unit` into an absolute amount."""
    return _UNIT_SCALES.get(unit.strip().lower(), 1.0)


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=_REL_TOL, abs_tol=1e-9)


def value_in_text(value: float, unit: str, text: str, table_scale: Optional[float] = None) -> bool:
    """True if `value` (in `unit`) equals some number in `text`, comparing absolute amounts.

    Numbers with a scale word ('$412.6 million') must match exactly after scaling. A bare number
    ('410.9') is scaled by `table_scale` (the passage's '(in millions)' header) when one is declared,
    and otherwise taken at face value. Signs are ignored: filings write a loss as 'net loss of
    $58.3 million' or '$(58.3) million', and a metric may store either 58.3 or -58.3.
    """
    scale = unit_scale(unit)
    target = abs(value * scale)
    for m in _NUMBER_RE.finditer(text):
        number, is_bare = _match_to_value(m)
        number = abs(number)
        if not is_bare:
            if _close(number, target):
                return True
            continue
        if table_scale is not None and _close(number * table_scale, target):
            return True
        if scale == 1.0 and _close(number, target):  # per-share, share counts, percents, plain USD
            return True
    return False


def _find_passage(passage_id: str, passages: Iterable[Passage]) -> Optional[Passage]:
    return next((p for p in passages if p.id == passage_id), None)


def check_metric(metric: Metric, passages: Iterable[Passage]) -> Optional[str]:
    """Return None if the metric verifies, else a short reason it does not."""
    source = metric.source
    passage = _find_passage(source.passageId, passages)
    if passage is None:
        return f"passage {source.passageId!r} not found"
    if passage.filingId != source.filingId:
        return f"passage {passage.id!r} belongs to filing {passage.filingId!r}, not {source.filingId!r}"
    quote = normalize_ws(source.quote)
    if not quote:
        return "empty quote"
    if quote not in normalize_ws(passage.text):
        return "quote not found verbatim in passage"
    if not value_in_text(metric.value, metric.unit, quote, declared_scale(passage.text)):
        return f"value {metric.value} {metric.unit} not found in quote"
    return None


def verify_metric(metric: Metric, passages: Iterable[Passage]) -> Metric:
    """Return a copy of `metric` with `verified` and `status` set from the deterministic checks.

    Human decisions win: 'approved' stays approved if it verifies, 'rejected' always stays rejected.
    Anything that fails verification becomes 'needs_review'.
    """
    ok = check_metric(metric, list(passages)) is None
    if metric.status == "rejected":
        status = "rejected"
    elif ok:
        status = "approved" if metric.status == "approved" else "ok"
    else:
        status = "needs_review"
    return metric.model_copy(update={"verified": ok, "status": status})
