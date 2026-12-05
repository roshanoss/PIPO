"""Validate a run fixture against the shared Pydantic models and check every quote traces to its passage.

Usage: python shared/validate_fixture.py [path/to/fixture.json]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from schemas import RunBundle, Source  # noqa: E402

DEFAULT_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "run_demo.json"


def check_source(label: str, source: Source, passages: dict, errors: list[str]) -> None:
    passage = passages.get(source.passageId)
    if passage is None:
        errors.append(f"{label}: passage {source.passageId!r} not found")
        return
    if passage.filingId != source.filingId:
        errors.append(f"{label}: source filingId {source.filingId!r} != passage filingId {passage.filingId!r}")
    if source.quote not in passage.text:
        errors.append(f"{label}: quote not found verbatim in passage {source.passageId!r}: {source.quote!r}")


def validate(path: Path) -> list[str]:
    bundle = RunBundle.model_validate(json.loads(path.read_text(encoding="utf-8")))
    errors: list[str] = []

    filing_ids = {f.id for f in bundle.filings}
    passages = {p.id: p for p in bundle.passages}
    for p in bundle.passages:
        if p.filingId not in filing_ids:
            errors.append(f"passage {p.id}: unknown filingId {p.filingId!r}")
        if p.charEnd - p.charStart != len(p.text):
            errors.append(f"passage {p.id}: charEnd-charStart ({p.charEnd - p.charStart}) != len(text) ({len(p.text)})")

    for m in bundle.metrics:
        check_source(f"metric {m.id}", m.source, passages, errors)
    for pm in bundle.valuation.peerMultiples:
        for m in pm.inputs:
            check_source(f"valuation input {m.id} (peer {pm.peerId})", m.source, passages, errors)
    for d in bundle.diffItems:
        for i, v in enumerate(d.versions):
            check_source(f"diff {d.id} version {i}", v.source, passages, errors)

    peer_ids = {p.id for p in bundle.peers}
    for pm in bundle.valuation.peerMultiples:
        if pm.peerId not in peer_ids:
            errors.append(f"valuation: unknown peerId {pm.peerId!r}")

    ref_ids = {"peer": peer_ids, "metric": {m.id for m in bundle.metrics}, "diff": {d.id for d in bundle.diffItems}}
    for r in bundle.reviewItems:
        if r.runId != bundle.run.id:
            errors.append(f"review {r.id}: runId {r.runId!r} != run id {bundle.run.id!r}")
        if r.refId not in ref_ids[r.kind]:
            errors.append(f"review {r.id}: refId {r.refId!r} not a known {r.kind}")
    return errors


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FIXTURE
    errors = validate(path)
    if errors:
        print(f"FAIL: {len(errors)} problem(s) in {path}")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"OK: {path} is valid and every quote traces to its passage")
    return 0


if __name__ == "__main__":
    sys.exit(main())
