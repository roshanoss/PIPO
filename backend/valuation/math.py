"""Pure valuation math. No pydantic, no network, no model calls.

This file is uploaded into the Archil sandbox and executed as a subprocess, so it must
stay importable with the Python standard library alone.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

SUPPORTED_METHODS = ("ev_revenue", "ev_ebitda", "price_book")
METHOD_LABELS = {
    "ev_revenue": "EV / revenue",
    "ev_ebitda": "EV / EBITDA",
    "price_book": "Price / book",
    "unsupported": "Unsupported",
}
MIN_PEERS = 3
MIN_IMPLIED_PRICE = 0.0


class MathError(ValueError):
    """A malformed payload; the caller turns this into a review reason."""


def _number(value: Any) -> Optional[float]:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed):
        return None
    return parsed


def _round(value: float, places: int = 2) -> float:
    quantum = Decimal("1").scaleb(-places)
    return float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))


def select_method(sic: Any, requested: Optional[str] = None) -> tuple[str, Optional[str]]:
    """Pick a method from the SIC code, or honour an explicit analyst method."""
    if requested:
        if requested == "unsupported":
            return "unsupported", "The valuation method was marked unsupported."
        if requested not in SUPPORTED_METHODS:
            return "unsupported", f"Unknown valuation method {requested!r}."
        return requested, None

    digits = "".join(char for char in str(sic or "") if char.isdigit())[:4]
    if not digits:
        return "unsupported", "Sector is unknown, so no valuation method can be chosen."
    code = int(digits)

    if code == 6770:
        return "unsupported", "Blank-check companies have no operating comparables."
    if 6500 <= code <= 6599:
        return "unsupported", "REIT accounting needs funds-from-operations, not EV multiples."
    if 2830 <= code <= 2839:
        return "unsupported", "Pre-revenue biotech has no revenue or EBITDA multiple."
    if 6000 <= code <= 6499:
        return "price_book", None
    if 7370 <= code <= 7379 or 3670 <= code <= 3679:
        return "ev_revenue", None
    if 2000 <= code <= 3999 or 5200 <= code <= 5999:
        return "ev_ebitda", None
    return "unsupported", f"SIC {digits} has no supported comparable-multiple method."


def _require(mapping: dict[str, Any], key: str, *, positive: bool = False, label: str = "") -> float:
    value = _number(mapping.get(key))
    if value is None:
        raise MathError(f"{label or key} is missing")
    if positive and value <= 0:
        raise MathError(f"{label or key} must be positive")
    if not positive and value < 0:
        raise MathError(f"{label or key} cannot be negative")
    return value


def peer_multiple(peer: dict[str, Any], method: str) -> tuple[Optional[float], Optional[str]]:
    """Market-cap-to-metric multiple at the peer's IPO, or a plain exclusion reason."""
    peer_id = peer.get("peerId") or "peer"
    try:
        ipo_price = _require(peer, "ipoPrice", positive=True, label=f"{peer_id} IPO price")
        shares = _require(peer, "shares", positive=True, label=f"{peer_id} post-IPO shares")
    except MathError as exc:
        return None, str(exc)

    market_cap = ipo_price * shares
    if method == "ev_revenue":
        try:
            cash = _require(peer, "cash", label=f"{peer_id} cash")
            debt = _require(peer, "debt", label=f"{peer_id} total debt")
            revenue = _require(peer, "revenue", positive=True, label=f"{peer_id} trailing revenue")
        except MathError as exc:
            return None, str(exc)
        enterprise_value = market_cap + debt - cash
        if enterprise_value <= 0:
            return None, f"{peer_id} enterprise value is not positive"
        multiple = enterprise_value / revenue
    elif method == "ev_ebitda":
        try:
            cash = _require(peer, "cash", label=f"{peer_id} cash")
            debt = _require(peer, "debt", label=f"{peer_id} total debt")
            ebitda = _require(peer, "ebitda", positive=True, label=f"{peer_id} trailing EBITDA")
        except MathError as exc:
            return None, str(exc)
        enterprise_value = market_cap + debt - cash
        if enterprise_value <= 0:
            return None, f"{peer_id} enterprise value is not positive"
        multiple = enterprise_value / ebitda
    elif method == "price_book":
        try:
            book_equity = _require(peer, "bookEquity", positive=True, label=f"{peer_id} book equity")
        except MathError as exc:
            return None, str(exc)
        multiple = market_cap / book_equity
    else:  # pragma: no cover - guarded by select_method
        return None, f"unknown method {method!r}"

    if not math.isfinite(multiple) or multiple <= 0:
        return None, f"{peer_id} produced a non-positive multiple"
    return multiple, None


def _validate_target(target: dict[str, Any], method: str) -> Optional[str]:
    try:
        _require(target, "shares", positive=True, label="target post-IPO shares")
        if method == "ev_revenue":
            _require(target, "cash", label="target cash")
            _require(target, "debt", label="target debt")
            _require(target, "revenue", positive=True, label="target trailing revenue")
        elif method == "ev_ebitda":
            _require(target, "cash", label="target cash")
            _require(target, "debt", label="target debt")
            _require(target, "ebitda", positive=True, label="target trailing EBITDA")
        elif method == "price_book":
            _require(target, "bookEquity", positive=True, label="target book equity")
    except MathError as exc:
        return str(exc)
    return None


def _implied_price(target: dict[str, Any], method: str, multiple: float) -> Optional[float]:
    shares = float(target["shares"])
    if method == "price_book":
        book_equity = float(target["bookEquity"])
        price = multiple * (book_equity / shares)
    else:
        metric = "revenue" if method == "ev_revenue" else "ebitda"
        enterprise_value = multiple * float(target[metric])
        equity_value = enterprise_value + float(target["cash"]) - float(target["debt"])
        price = equity_value / shares
    if not math.isfinite(price) or price <= MIN_IMPLIED_PRICE:
        return None
    return price


def unsupported(reason: str, actual: Optional[float], excluded: Optional[list[dict[str, Any]]] = None) -> dict[str, Any]:
    return {
        "method": "unsupported",
        "unsupportedReason": reason,
        "multiples": None,
        "impliedPricePerShare": None,
        "peerMultiples": [],
        "actualIpoPrice": actual,
        "excluded": excluded or [],
    }


def compute(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a schema-shaped result plus per-peer exclusion diagnostics."""
    if not isinstance(payload, dict):
        raise MathError("payload must be an object")
    target = payload.get("target")
    peers = payload.get("peers")
    if target is None:
        target = {}
    if peers is None:
        peers = []
    if not isinstance(target, dict) or not isinstance(peers, list):
        raise MathError("target must be an object and peers a list")

    actual = _number(payload.get("actualIpoPrice"))
    if payload.get("actualIpoPrice") is not None and actual is None:
        raise MathError("actualIpoPrice must be a finite number or null")

    method, reason = select_method(payload.get("sic"), payload.get("method"))
    if reason:
        return unsupported(reason, actual)

    target_error = _validate_target(target, method)
    if target_error:
        return unsupported(target_error, actual)

    valid: list[tuple[str, float]] = []
    excluded: list[dict[str, Any]] = []
    for peer in peers:
        if not isinstance(peer, dict) or not peer.get("peerId"):
            excluded.append({"peerId": None, "reason": "peer record has no peerId"})
            continue
        multiple, peer_error = peer_multiple(peer, method)
        if peer_error:
            excluded.append({"peerId": peer["peerId"], "reason": peer_error})
            continue
        valid.append((str(peer["peerId"]), float(multiple)))

    if len(valid) < MIN_PEERS:
        return unsupported(
            f"Only {len(valid)} peers have usable {METHOD_LABELS.get(method, method)} inputs; "
            f"at least {MIN_PEERS} are required.",
            actual,
            excluded,
        )

    multiples = sorted(multiple for _, multiple in valid)
    low_multiple = multiples[0]
    median_multiple = statistics.median(multiples)
    high_multiple = multiples[-1]
    low_price = _implied_price(target, method, low_multiple)
    median_price = _implied_price(target, method, median_multiple)
    high_price = _implied_price(target, method, high_multiple)
    if low_price is None or median_price is None or high_price is None:
        return unsupported(
            "The peer range implies a non-positive equity value per share.",
            actual,
            excluded,
        )

    return {
        "method": method,
        "unsupportedReason": None,
        "multiples": {
            "low": _round(low_multiple),
            "median": _round(median_multiple),
            "high": _round(high_multiple),
        },
        "impliedPricePerShare": {
            "low": _round(low_price),
            "median": _round(median_price),
            "high": _round(high_price),
        },
        "peerMultiples": [
            {"peerId": peer_id, "multiple": _round(multiple)}
            for peer_id, multiple in valid
        ],
        "actualIpoPrice": actual,
        "excluded": excluded,
    }


def main(argv: Optional[list[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args:
        with open(args[0], "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    else:
        payload = json.load(sys.stdin)
    print(json.dumps(compute(payload), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
