"""Turn verified Metric records into the numeric inputs the pure math consumes.

Selection rules are deliberately explicit and deterministic:

* only ``verified`` metrics with status ``ok`` or ``approved`` are usable;
* IPO price and post-IPO shares prefer period ``IPO``;
* revenue/EBITDA/book equity prefer the latest full fiscal year;
* cash and debt take the latest balance-sheet date;
* missing, unknown-unit or non-positive inputs are a plain exclusion, never a guess.

The builder requires only the two fields every method needs (IPO price and shares).
Cash, debt, revenue, EBITDA and book equity are carried when verified; the math layer
rejects a peer only if the chosen method needs a field that is absent.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

from shared.schemas import Metric, Peer

try:  # One unit table for the whole backend.
    from backend.agents.verify import unit_scale
except ImportError:  # pragma: no cover - allows running from inside backend/
    from agents.verify import unit_scale  # type: ignore

MONEY_UNITS = frozenset({"USD", "USD_thousands", "USD_millions", "USD_billions"})
PER_SHARE_UNITS = frozenset({"USD_per_share", "USD"})
SHARE_UNITS = frozenset({"shares", "shares_thousands", "shares_millions", "count"})

PEER_NAMES = {
    "ipo_price": ("ipo_price",),
    "shares": ("shares_outstanding_post_ipo", "shares_outstanding_after_offering", "shares_outstanding"),
    "cash": ("cash_and_equivalents", "cash_and_cash_equivalents", "cash"),
    "debt": (
        "total_debt",
        "debt",
        "total_borrowings",
        "borrowings",
        "notes_payable",
        "total_notes_payable",
    ),
    "revenue": ("revenue", "total_revenue", "total_net_revenue"),
    "ebitda": ("ebitda", "adjusted_ebitda"),
    "book_equity": ("stockholders_equity", "total_stockholders_equity", "book_equity"),
}

TARGET_NAMES = {
    "revenue": ("revenue", "total_revenue", "total_net_revenue"),
    "cash": ("cash_and_equivalents", "cash_and_cash_equivalents", "cash"),
    "debt": ("total_debt", "debt", "long_term_debt"),
    "shares": (
        "shares_outstanding_post_ipo",
        "shares_outstanding_after_offering",
        "shares_outstanding",
    ),
    "ebitda": ("ebitda", "adjusted_ebitda"),
    "book_equity": (
        "stockholders_equity",
        "total_stockholders_equity",
        "book_equity",
        "total_equity",
    ),
}

USABLE_STATUSES = frozenset({"ok", "approved"})


class InputError(ValueError):
    """A metric needed to build an input record is missing or unusable."""


@dataclass(frozen=True)
class PeerInput:
    peer: Peer
    ipo_price: float
    shares: float
    cash: Optional[float]
    debt: Optional[float]
    revenue: Optional[float]
    ebitda: Optional[float]
    book_equity: Optional[float]
    metrics: tuple[Metric, ...]


@dataclass(frozen=True)
class TargetInput:
    company: str
    cik: str
    sic: Optional[str]
    revenue: Optional[float]
    cash: Optional[float]
    debt: Optional[float]
    shares: float
    ebitda: Optional[float]
    book_equity: Optional[float]
    metrics: tuple[Metric, ...]


def usable(metrics: Iterable[Metric]) -> list[Metric]:
    return [
        metric
        for metric in metrics
        if metric.verified and metric.status in USABLE_STATUSES
    ]


def _period_key(period: str) -> tuple[int, int, int]:
    text = (period or "").strip()
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        return tuple(int(part) for part in match.groups())  # type: ignore[return-value]
    match = re.fullmatch(r"FY\s*(\d{4})", text, re.IGNORECASE)
    if match:
        return (int(match.group(1)), 12, 31)
    match = re.fullmatch(r"(\d{1,2})M\s*(\d{4})", text, re.IGNORECASE)
    if match:
        return (int(match.group(2)), int(match.group(1)), 0)
    match = re.fullmatch(r"Q([1-4])\s*(\d{4})", text, re.IGNORECASE)
    if match:
        return (int(match.group(2)), int(match.group(1)) * 3, 0)
    return (0, 0, 0)


def _pick(
    metrics: Sequence[Metric],
    names: Sequence[str],
    *,
    prefer: Optional[str] = None,
) -> Optional[Metric]:
    candidates = [metric for metric in metrics if metric.name in names]
    if not candidates:
        return None

    def rank(
        metric: Metric,
    ) -> tuple[tuple[int, int, int] | int, tuple[int, int, int] | int, str]:
        period = metric.period or ""
        preference = 0
        if prefer == "ipo" and period.upper() == "IPO":
            preference = 1
        elif prefer == "fy" and re.fullmatch(r"FY\s*\d{4}", period.strip(), re.IGNORECASE):
            preference = 1
        elif prefer == "cash":
            quote = (metric.source.quote or "").casefold()
            # "cash, cash equivalents, and marketable securities" is a broader line.
            if "marketable" not in quote and "restricted" not in quote:
                preference = 1
        elif prefer == "shares":
            quote = (metric.source.quote or "").casefold()
            # The post-IPO share count is an IPO fact, not a dated balance-sheet
            # fact. Keep it ahead of every dated count even when the dated line
            # happens to say "Total shares".
            if period.upper() == "IPO":
                preference = 2
            elif "total" in quote or "class a, class b, and class c" in quote:
                # Within an IPO/dated tie, prefer a total line over a single class.
                preference = 1
        if prefer == "cash":
            # Recency matters more than line-item wording: an older, narrower
            # "cash" line must not outrank the latest balance-sheet cash.
            return _period_key(period), preference, metric.id
        return preference, _period_key(period), metric.id

    return max(candidates, key=rank)


def _value(metric: Metric, kind: str) -> float:
    unit = (metric.unit or "").strip()
    if kind == "money" and unit not in MONEY_UNITS:
        raise InputError(f"{metric.name} uses unsupported unit {unit!r}")
    if kind == "per_share" and unit not in PER_SHARE_UNITS:
        raise InputError(f"{metric.name} uses unsupported unit {unit!r}")
    if kind == "shares" and unit not in SHARE_UNITS:
        raise InputError(f"{metric.name} uses unsupported unit {unit!r}")
    value = float(metric.value) * unit_scale(unit)
    if not math.isfinite(value):
        raise InputError(f"{metric.name} is not a finite number")
    return value


def _positive(metric: Metric, value: float) -> float:
    if value <= 0:
        raise InputError(f"{metric.name} must be positive (got {value:g})")
    return value


def _non_negative(metric: Metric, value: float) -> float:
    if value < 0:
        raise InputError(f"{metric.name} cannot be negative (got {value:g})")
    return value


def _selected(metric: Optional[Metric], kind: str, *, positive: bool) -> Optional[float]:
    if metric is None:
        return None
    value = _value(metric, kind)
    return _positive(metric, value) if positive else _non_negative(metric, value)


def build_peer_inputs(peer: Peer, metrics: Sequence[Metric]) -> PeerInput:
    usable_metrics = usable(metrics)
    selections = {
        "ipo_price": _pick(usable_metrics, PEER_NAMES["ipo_price"], prefer="ipo"),
        "shares": _pick(usable_metrics, PEER_NAMES["shares"], prefer="shares"),
        "cash": _pick(usable_metrics, PEER_NAMES["cash"], prefer="cash"),
        "debt": _pick(usable_metrics, PEER_NAMES["debt"]),
        "revenue": _pick(usable_metrics, PEER_NAMES["revenue"], prefer="fy"),
        "ebitda": _pick(usable_metrics, PEER_NAMES["ebitda"], prefer="fy"),
        "book_equity": _pick(usable_metrics, PEER_NAMES["book_equity"], prefer="fy"),
    }
    missing = [key for key in ("ipo_price", "shares") if selections[key] is None]
    if missing:
        raise InputError(
            f"{peer.company}: missing verified {', '.join(missing)} in its 424B4"
        )

    ipo_metric = selections["ipo_price"]
    share_metric = selections["shares"]
    assert ipo_metric and share_metric
    ipo_price = _positive(ipo_metric, _value(ipo_metric, "per_share"))
    shares = _positive(share_metric, _value(share_metric, "shares"))

    cash = _selected(selections["cash"], "money", positive=False)
    debt = _selected(selections["debt"], "money", positive=False)
    revenue = _selected(selections["revenue"], "money", positive=True)
    ebitda = _selected(selections["ebitda"], "money", positive=True)
    book_equity = _selected(selections["book_equity"], "money", positive=True)

    chosen = tuple(
        metric
        for metric in (
            ipo_metric,
            share_metric,
            selections["cash"],
            selections["debt"],
            selections["revenue"],
            selections["ebitda"],
            selections["book_equity"],
        )
        if metric is not None
    )
    return PeerInput(
        peer=peer,
        ipo_price=ipo_price,
        shares=shares,
        cash=cash,
        debt=debt,
        revenue=revenue,
        ebitda=ebitda,
        book_equity=book_equity,
        metrics=chosen,
    )


def build_peer_set(
    peers: Sequence[Peer], metrics_by_peer: dict[str, Sequence[Metric]]
) -> tuple[list[PeerInput], list[dict[str, str]]]:
    inputs: list[PeerInput] = []
    excluded: list[dict[str, str]] = []
    for peer in peers:
        metrics = metrics_by_peer.get(peer.id)
        if not metrics:
            excluded.append({"peerId": peer.id, "reason": f"{peer.company}: no extracted metrics"})
            continue
        try:
            inputs.append(build_peer_inputs(peer, metrics))
        except InputError as exc:
            excluded.append({"peerId": peer.id, "reason": str(exc)})
    return inputs, excluded


def build_target_input(
    company: dict[str, object],
    metrics: Sequence[Metric],
    *,
    sic: Optional[str] = None,
) -> TargetInput:
    usable_metrics = usable(metrics)
    selections = {
        "revenue": _pick(usable_metrics, TARGET_NAMES["revenue"], prefer="fy"),
        "cash": _pick(usable_metrics, TARGET_NAMES["cash"], prefer="cash"),
        "debt": _pick(usable_metrics, TARGET_NAMES["debt"]),
        "shares": _pick(usable_metrics, TARGET_NAMES["shares"], prefer="shares"),
        "ebitda": _pick(usable_metrics, TARGET_NAMES["ebitda"], prefer="fy"),
        "book_equity": _pick(usable_metrics, TARGET_NAMES["book_equity"], prefer="fy"),
    }
    share_metric = selections["shares"]
    if share_metric is None:
        raise InputError("target: missing verified post-IPO shares")

    shares = _positive(share_metric, _value(share_metric, "shares"))
    revenue = _selected(selections["revenue"], "money", positive=True)
    cash = _selected(selections["cash"], "money", positive=False)
    debt = _selected(selections["debt"], "money", positive=False)
    ebitda = _selected(selections["ebitda"], "money", positive=True)
    book_equity = _selected(selections["book_equity"], "money", positive=True)

    chosen = tuple(
        metric
        for metric in (
            share_metric,
            selections["revenue"],
            selections["cash"],
            selections["debt"],
            selections["ebitda"],
            selections["book_equity"],
        )
        if metric is not None
    )
    return TargetInput(
        company=str(company.get("name") or company.get("company") or ""),
        cik=str(company.get("cik") or ""),
        sic=sic if sic is not None else (str(company.get("sic")) if company.get("sic") else None),
        revenue=revenue,
        cash=cash,
        debt=debt,
        shares=shares,
        ebitda=ebitda,
        book_equity=book_equity,
        metrics=chosen,
    )


def try_build_target_input(
    company: dict[str, object],
    metrics: Sequence[Metric],
    *,
    sic: Optional[str] = None,
) -> tuple[Optional[TargetInput], Optional[str]]:
    try:
        return build_target_input(company, metrics, sic=sic), None
    except InputError as exc:
        return None, str(exc)


__all__ = [
    "InputError",
    "PeerInput",
    "TargetInput",
    "build_peer_inputs",
    "build_peer_set",
    "build_target_input",
    "try_build_target_input",
    "usable",
]
