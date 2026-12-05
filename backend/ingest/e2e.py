"""Live end-to-end run: EDGAR -> peers -> extraction -> valuation.

Usage:
    python -m backend.ingest.e2e
    python -m backend.ingest.e2e --company FIG --limit 5 --refresh

Requires network access and GEMINI_API_KEY in the environment or the repo-root .env.
No key is ever printed. The JSON report goes to stdout; progress goes to stderr.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Optional

from backend.agents.extract import extract_peer_inputs, has_api_key, load_env
from backend.ingest import passages
from backend.peers.discover import discover_peers
from backend.valuation.run import value_from_metrics

DEFAULT_CACHE = Path(__file__).resolve().parent / ".cache" / "e2e"


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _metric_summary(metrics) -> list[dict[str, Any]]:
    return [
        {
            "name": metric.name,
            "value": metric.value,
            "unit": metric.unit,
            "period": metric.period,
            "verified": metric.verified,
            "status": metric.status,
        }
        for metric in metrics
    ]


def _extract(client: Any, filing, entity: str):
    chunks = passages.ingest_filing(filing, root=DEFAULT_CACHE)
    selected = passages.cover_and_summary_passages(chunks, max_chars=60_000)
    log(f"  extracting {entity} from {filing.form} {filing.id} ({len(selected)} passages)")
    return extract_peer_inputs(selected, entity, client=client)


def run(company: str, limit: int, as_of: Optional[str], refresh: bool) -> int:
    load_env()
    if not has_api_key():
        log("GEMINI_API_KEY is not set. Add it to the repo-root .env or the environment.")
        return 2

    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    started = time.monotonic()

    log(f"1/4 ingesting {company}")
    ingest = passages.ingest_company(company, as_of=as_of, refresh=refresh, root=DEFAULT_CACHE)
    if not ingest.ok:
        log(f"ingest failed: {ingest.reason}")
        return 2
    target_company = ingest.company
    log(
        f"    {target_company['name']} CIK {target_company['cik']} "
        f"({len(ingest.filings)} filings, {len(ingest.passages)} passages)"
    )

    b4 = next((filing for filing in ingest.filings if filing.form == "424B4"), None)
    if b4 is None:
        log("no 424B4 found; cannot extract an IPO price")
        return 2
    try:
        target_metrics = _extract(client, b4, target_company["name"])
    except Exception as exc:  # noqa: BLE001 - report a blocked extraction plainly
        log(f"target extraction failed: {str(exc)[:300]}")
        return 2
    target_names = {metric.name for metric in target_metrics if metric.verified}
    log(f"    target metrics: {sorted(target_names)}")
    if not target_names:
        log("no verified target metrics were extracted")
        return 1

    log(f"2/4 discovering peers as of {target_company.get('first_s1_date')}")
    try:
        peers = discover_peers(
            target_company,
            limit=limit,
            as_of=as_of,
            refresh=refresh,
        )
    except Exception as exc:  # noqa: BLE001 - network or EDGAR failure
        log(f"peer discovery failed: {str(exc)[:300]}")
        return 2
    log(f"    {len(peers['peers'])} peers proposed; {len(peers['warnings'])} warning(s)")
    if not peers["peers"]:
        log("peer discovery returned no usable peers")
        return 1

    log("3/4 extracting peer metrics")
    metrics_by_peer: dict[str, list] = {}
    peer_report: list[dict[str, Any]] = []
    for peer, filing in zip(peers["peers"], peers["filings"]):
        try:
            metrics = _extract(client, filing, peer.company)
            metrics_by_peer[peer.id] = metrics
            peer_report.append(
                {
                    "id": peer.id,
                    "company": peer.company,
                    "cik": peer.cik,
                    "ipoDate": peer.ipoDate,
                    "metrics": _metric_summary(metrics),
                }
            )
        except Exception as exc:  # noqa: BLE001 - one peer must not kill the run
            log(f"    {peer.company}: extraction failed: {str(exc)[:200]}")
            peer_report.append(
                {"id": peer.id, "company": peer.company, "cik": peer.cik, "error": str(exc)[:200]}
            )

    actual = next(
        (
            metric.value
            for metric in target_metrics
            if metric.verified and metric.name == "ipo_price"
        ),
        None,
    )
    log("4/4 valuing")
    valuation, diagnostics = value_from_metrics(
        target_company,
        target_metrics,
        peers["peers"],
        metrics_by_peer,
        actual_ipo_price=actual,
    )

    report = {
        "ok": valuation.method != "unsupported",
        "elapsedSeconds": round(time.monotonic() - started, 1),
        "asOf": target_company.get("first_s1_date"),
        "target": {
            "company": target_company.get("name"),
            "cik": target_company.get("cik"),
            "sic": target_company.get("sic"),
            "filings": [filing.form for filing in ingest.filings],
            "passages": len(ingest.passages),
            "metrics": _metric_summary(target_metrics),
            "warnings": ingest.warnings,
        },
        "peers": peer_report,
        "peerWarnings": peers["warnings"],
        "excluded": peers["excluded"],
        "valuation": valuation.model_dump(),
        "valuationDiagnostics": diagnostics,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["ok"] else 1


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run the live PIPO pipeline end to end.")
    parser.add_argument("--company", default="FIG", help="ticker, name or CIK")
    parser.add_argument("--limit", type=int, default=5, help="maximum peers (3-8)")
    parser.add_argument("--as-of", default=None, help="YYYY-MM-DD peer cutoff")
    parser.add_argument("--refresh", action="store_true", help="ignore cached EDGAR documents")
    args = parser.parse_args(argv)
    return run(args.company, max(3, min(8, args.limit)), args.as_of, args.refresh)


if __name__ == "__main__":
    raise SystemExit(main())
