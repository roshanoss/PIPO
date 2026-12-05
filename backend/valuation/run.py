"""Schema-aware valuation wrapper around the pure math in ``math.py``."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from typing import Any, Optional, Sequence

from shared.schemas import Metric, Peer, PeerMultiple, Range, Valuation

from . import math as valuation_math
from .inputs import (
    InputError,
    PeerInput,
    TargetInput,
    build_peer_set,
    try_build_target_input,
)


log = logging.getLogger(__name__)


def _compute(payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Run the math in-process, or in the Archil microVM when VALUATION_SANDBOX=archil.

    The same math.py runs either way. If Archil fails, the run continues on the local
    math and the diagnostics say so.
    """
    if (os.environ.get("VALUATION_SANDBOX") or "local").strip().lower() != "archil":
        return valuation_math.compute(payload), "local"
    from .sandbox import SandboxError, run_valuation

    try:
        return run_valuation(payload, mode="archil"), "archil"
    except SandboxError as exc:
        log.warning("Archil valuation failed, using local math: %s", exc)
        return valuation_math.compute(payload), f"local (Archil failed: {str(exc)[:200]})"


def unsupported_valuation(
    reason: str, actual_ipo_price: Optional[float] = None
) -> Valuation:
    """A schema-valid 'cannot value reliably' result with a plain reason."""
    return Valuation(
        method="unsupported",
        unsupportedReason=reason,
        multiples=None,
        impliedPricePerShare=None,
        peerMultiples=[],
        actualIpoPrice=actual_ipo_price,
    )


def _target_payload(target: TargetInput) -> dict[str, Any]:
    return {
        "revenue": target.revenue,
        "cash": target.cash,
        "debt": target.debt,
        "shares": target.shares,
        "ebitda": target.ebitda,
        "bookEquity": target.book_equity,
    }


def _peer_payload(peer_input: PeerInput) -> dict[str, Any]:
    return {
        "peerId": peer_input.peer.id,
        "ipoPrice": peer_input.ipo_price,
        "shares": peer_input.shares,
        "cash": peer_input.cash,
        "debt": peer_input.debt,
        "revenue": peer_input.revenue,
        "ebitda": peer_input.ebitda,
        "bookEquity": peer_input.book_equity,
    }


def value_with_diagnostics(
    target: TargetInput,
    peers: Sequence[PeerInput],
    *,
    sic: Optional[str] = None,
    method: Optional[str] = None,
    actual_ipo_price: Optional[float] = None,
) -> tuple[Valuation, dict[str, Any]]:
    """Run the math and return both the schema object and per-peer exclusions."""
    payload = {
        "method": method,
        "sic": sic if sic is not None else target.sic,
        "target": _target_payload(target),
        "peers": [_peer_payload(item) for item in peers],
        "actualIpoPrice": actual_ipo_price,
    }
    result, ran_in = _compute(payload)
    diagnostics = {"excluded": list(result.get("excluded") or []), "sandbox": ran_in}

    if result.get("method") == "unsupported":
        return (
            unsupported_valuation(
                str(result.get("unsupportedReason") or "cannot value reliably"),
                actual_ipo_price,
            ),
            diagnostics,
        )

    by_id = {item.peer.id: item for item in peers}
    peer_multiples = [
        PeerMultiple(
            peerId=str(item["peerId"]),
            multiple=float(item["multiple"]),
            inputs=list(by_id[str(item["peerId"])].metrics),
        )
        for item in result.get("peerMultiples") or []
        if str(item.get("peerId")) in by_id
    ]
    multiples = result.get("multiples")
    implied = result.get("impliedPricePerShare")
    valuation = Valuation(
        method=result["method"],  # type: ignore[arg-type]
        unsupportedReason=None,
        multiples=Range(**multiples) if multiples else None,
        impliedPricePerShare=Range(**implied) if implied else None,
        peerMultiples=peer_multiples,
        actualIpoPrice=(
            float(result["actualIpoPrice"])
            if result.get("actualIpoPrice") is not None
            else None
        ),
    )
    return valuation, diagnostics


def value(
    target: TargetInput | Sequence[Metric],
    peers: Sequence[PeerInput] | Sequence[Metric],
    method: Optional[str] = None,
    *,
    sic: Optional[str] = None,
    actual_ipo_price: Optional[float] = None,
) -> Valuation:
    """Schema-valid valuation; call ``value_with_diagnostics`` for exclusion reasons.

    The second list form is the older orchestrator call. It has no peer inputs and
    therefore returns an explicit unsupported result instead of a TypeError or a
    silent fixture fallback.
    """
    if isinstance(target, (list, tuple)):
        return unsupported_valuation(
            "The orchestrator passed a metric list without approved peer inputs; "
            "use value_from_metrics with the discovered peers.",
            actual_ipo_price,
        )
    valuation, _ = value_with_diagnostics(
        target,
        peers,
        sic=sic,
        method=method,
        actual_ipo_price=actual_ipo_price,
    )
    return valuation


def value_from_metrics(
    company: dict[str, Any],
    target_metrics: Sequence[Metric],
    peers: Sequence[Peer],
    metrics_by_peer: dict[str, Sequence[Metric]],
    *,
    sic: Optional[str] = None,
    method: Optional[str] = None,
    actual_ipo_price: Optional[float] = None,
) -> tuple[Valuation, dict[str, Any]]:
    """Build inputs from Metric records, then value. Missing inputs become a reason."""
    target, target_error = try_build_target_input(company, target_metrics, sic=sic)
    peer_inputs, input_excluded = build_peer_set(peers, metrics_by_peer)
    if target_error:
        return unsupported_valuation(target_error, actual_ipo_price), {
            "excluded": input_excluded
        }
    if not peer_inputs:
        # Surface a target problem (for example missing debt) before the peer-count problem.
        probe, _ = value_with_diagnostics(
            target,
            [],
            sic=sic if sic is not None else target.sic,
            method=method,
            actual_ipo_price=actual_ipo_price,
        )
        if probe.method == "unsupported" and probe.unsupportedReason and "Only 0 peers" not in probe.unsupportedReason:
            return probe, {"excluded": input_excluded}
        return unsupported_valuation(
            "No peer has a verified IPO price and post-IPO share count, so no "
            "comparable multiple can be built.",
            actual_ipo_price,
        ), {"excluded": input_excluded}
    valuation, diagnostics = value_with_diagnostics(
        target,
        peer_inputs,
        sic=sic if sic is not None else target.sic,
        method=method,
        actual_ipo_price=actual_ipo_price,
    )
    diagnostics["excluded"] = input_excluded + list(diagnostics.get("excluded") or [])
    return valuation, diagnostics


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the pure valuation math on a JSON payload."
    )
    parser.add_argument(
        "payload",
        nargs="?",
        help="path to a JSON payload; reads stdin when omitted",
    )
    args = parser.parse_args(argv)
    if args.payload:
        with open(args.payload, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    else:
        payload = json.load(sys.stdin)
    print(json.dumps(valuation_math.compute(payload), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "InputError",
    "unsupported_valuation",
    "value",
    "value_from_metrics",
    "value_with_diagnostics",
]
