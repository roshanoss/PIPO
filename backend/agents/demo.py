"""Run extract + verify + diff on the demo fixture and print a readable summary.

Usage (from backend/):
    python -m agents.demo            # live Gemini extraction if GEMINI_API_KEY is set (env or .env), else offline
    python -m agents.demo --offline  # replay the fixture's metrics and diff quotes; no API calls
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import defaultdict
from pathlib import Path
from typing import Sequence

from shared.schemas import Filing, Metric, Passage, RunBundle, Source

from .diff import DIFF_METRICS, diff_from_metrics
from .extract import extract_metrics, extract_peer_inputs, has_api_key, model_name
from .verify import verify_metric

FIXTURE = Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "run_demo.json"
REGISTRATION_FORMS = ("S-1", "S-1/A")


def load_bundle(path: Path) -> RunBundle:
    return RunBundle.model_validate(json.loads(path.read_text(encoding="utf-8")))


def passages_by_filing(bundle: RunBundle) -> dict[str, list[Passage]]:
    grouped: dict[str, list[Passage]] = defaultdict(list)
    for p in bundle.passages:
        grouped[p.filingId].append(p)
    return grouped


def offline_metrics(bundle: RunBundle, filing: Filing) -> list[Metric]:
    """Stand-in for the LLM: the fixture's metrics plus every diff version, re-verified from scratch."""
    units = {m.name: m.unit for m in bundle.metrics}
    rows = [m for m in bundle.metrics if m.source.filingId == filing.id]
    for d in bundle.diffItems:
        for i, v in enumerate(d.versions):
            if v.filingId == filing.id:
                rows.append(Metric(
                    id=f"met_{d.id}_{i}", entity=bundle.run.company, name=d.metricName, value=v.value,
                    unit=units.get(d.metricName, "USD_millions"), period=_period(bundle, d.metricName),
                    source=Source(**v.source.model_dump()), verified=False, status="ok",
                ))
    unique = {(m.name, m.source.passageId, m.source.quote, m.value): m for m in rows}
    return [verify_metric(m.model_copy(update={"verified": False, "status": "ok"}), bundle.passages)
            for m in unique.values()]


def _period(bundle: RunBundle, name: str) -> str:
    return next((m.period for m in bundle.metrics if m.name == name), "FY2025")


def live_metrics(bundle: RunBundle, filing: Filing, grouped: dict[str, list[Passage]]) -> list[Metric]:
    return extract_metrics(grouped.get(filing.id, []), DIFF_METRICS, bundle.run.company)


def _num(value: float) -> str:
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"


def print_metrics(filing: Filing, metrics: Sequence[Metric]) -> None:
    print(f"\n  {filing.form} {filing.id} (filed {filing.filedAt}) - {len(metrics)} metrics")
    for m in sorted(metrics, key=lambda m: (m.name, m.source.passageId)):
        mark = "OK " if m.verified else "?? "
        print(f"    {mark}{m.name:<32} {m.value:>14,.2f} {m.unit:<14} {m.period:<10} [{m.status}]")
        print(f"         \"{m.source.quote}\"  ({m.source.passageId})")


def print_peer_inputs(bundle: RunBundle, grouped: dict[str, list[Passage]], live: bool) -> None:
    print("\nPEER INPUTS (424B4)")
    peers = {p.cik: p for p in bundle.peers}
    for f in (f for f in bundle.filings if f.form == "424B4"):
        peer = peers.get(f.cik)
        name = peer.company if peer else f.cik
        if live:
            metrics = extract_peer_inputs(grouped.get(f.id, []), name)
        else:
            pid = peer.id if peer else ""
            metrics = [verify_metric(m, bundle.passages) for pm in bundle.valuation.peerMultiples
                       if pm.peerId == pid for m in pm.inputs]
        summary = ", ".join(f"{m.name}={_num(m.value)}{'' if m.verified else ' (needs_review)'}" for m in metrics)
        print(f"  {name}: {summary or 'nothing extracted'}")


def run(path: Path, live: bool) -> int:
    bundle = load_bundle(path)
    grouped = passages_by_filing(bundle)
    filings = [f for f in bundle.filings if f.form in REGISTRATION_FORMS]
    mode = f"LIVE ({model_name()})" if live else "OFFLINE (fixture replay, no API calls)"
    print(f"PIPO demo - {bundle.run.company} (CIK {bundle.run.cik}) - mode: {mode}")

    print("\nEXTRACT + VERIFY")
    by_filing = []
    for f in filings:
        metrics = live_metrics(bundle, f, grouped) if live else offline_metrics(bundle, f)
        print_metrics(f, metrics)
        by_filing.append((f, metrics))

    diffs, reviews = diff_from_metrics(by_filing, {p.id: p for p in bundle.passages}, bundle.run.id)
    print(f"\nDIFFS ({len(diffs)})")
    for d in diffs:
        print(f"  [{d.kind}] {d.note}")
        for v in d.versions:
            print(f"      {v.filingId}: {v.value:g}  \"{v.source.quote}\"")

    print(f"\nREVIEW QUEUE ({len(reviews)} open)")
    for r in reviews:
        print(f"  - ({r.kind}) {r.refId}: {r.reason}")

    print_peer_inputs(bundle, grouped, live)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="call Gemini (needs GEMINI_API_KEY in env or .env)")
    mode.add_argument("--offline", action="store_true", help="replay fixture data, no API calls")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    live = args.live or (not args.offline and has_api_key())
    return run(args.fixture, live)


if __name__ == "__main__":
    raise SystemExit(main())
