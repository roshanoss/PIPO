"""Load the shared demo fixture and re-key it so each run has its own ids."""

from __future__ import annotations

import json
from pathlib import Path

from shared.schemas import (
    DiffItem,
    Filing,
    Metric,
    Passage,
    Peer,
    Run,
    RunBundle,
    Source,
    Valuation,
)

FIXTURE = Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "run_demo.json"


def load_bundle() -> RunBundle:
    return RunBundle.model_validate(json.loads(FIXTURE.read_text(encoding="utf-8")))


def _source(source: Source, filings: dict[str, str], passages: dict[str, str]) -> Source:
    return source.model_copy(
        update={
            "filingId": filings.get(source.filingId, source.filingId),
            "passageId": passages.get(source.passageId, source.passageId),
        }
    )


def _metric(metric: Metric, filings: dict[str, str], passages: dict[str, str], metrics: dict[str, str]) -> Metric:
    return metric.model_copy(
        update={"id": metrics[metric.id], "source": _source(metric.source, filings, passages)}
    )


def adapt(bundle: RunBundle, run: Run) -> RunBundle:
    """Copy the fixture onto `run`, prefixing every id with the new run id."""
    rid = run.id
    filing_ids = {row.id: f"{rid}_{row.id}" for row in bundle.filings}
    passage_ids = {row.id: f"{rid}_{row.id}" for row in bundle.passages}
    metric_ids = {row.id: f"{rid}_{row.id}" for row in bundle.metrics}
    peer_ids = {row.id: f"{rid}_{row.id}" for row in bundle.peers}

    filings = [
        Filing.model_validate({**row.model_dump(), "id": filing_ids[row.id], "cik": run.cik or row.cik})
        for row in bundle.filings
    ]
    passages = [
        Passage.model_validate(
            {
                **row.model_dump(),
                "id": passage_ids[row.id],
                "filingId": filing_ids.get(row.filingId, row.filingId),
            }
        )
        for row in bundle.passages
    ]
    metrics = [_metric(row, filing_ids, passage_ids, metric_ids) for row in bundle.metrics]
    peers = [Peer.model_validate({**row.model_dump(), "id": peer_ids[row.id]}) for row in bundle.peers]
    diffs = [
        DiffItem.model_validate(
            {
                **row.model_dump(),
                "id": f"{rid}_{row.id}",
                "versions": [
                    {
                        **version.model_dump(),
                        "filingId": filing_ids.get(version.filingId, version.filingId),
                        "source": _source(version.source, filing_ids, passage_ids).model_dump(),
                    }
                    for version in row.versions
                ],
            }
        )
        for row in bundle.diffItems
    ]
    valuation_dump = bundle.valuation.model_dump()
    valuation_dump["peerMultiples"] = [
        {
            **item,
            "peerId": peer_ids.get(item["peerId"], item["peerId"]),
            "inputs": [
                _metric(Metric.model_validate(raw), filing_ids, passage_ids, metric_ids).model_dump()
                if raw["id"] in metric_ids
                else raw
                for raw in item["inputs"]
            ],
        }
        for item in valuation_dump["peerMultiples"]
    ]
    return RunBundle(
        run=run,
        filings=filings,
        passages=passages,
        metrics=metrics,
        peers=peers,
        valuation=Valuation.model_validate(valuation_dump),
        diffItems=diffs,
        reviewItems=[],
    )
