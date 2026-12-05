"""Move a run through the PIPO stages.

USE_FIXTURES=1 (default) fills ingest, peers, valuation, extraction, and diff from
shared/fixtures/run_demo.json. When the flag is off, each real module is called if
it imports, and a missing module falls back to the fixture for that step only.
"""

from __future__ import annotations

import asyncio
import importlib
import logging
import os
import uuid
from datetime import datetime, timezone

from shared.schemas import DiffItem, Metric, Peer, ReviewItem, Run, RunBundle

from backend.core.archil_client import connect as archil_connect
from backend.core.db import Store, get_store
from backend.core.fixtures import adapt, load_bundle
from backend.core.memory import recall_rejection

log = logging.getLogger(__name__)

_STAGES = (
    ("ingesting", "Reading the S-1, amendments, and prospectus."),
    ("peers_proposed", "Proposing peers that listed before the S-1."),
    ("extracting", "Extracting numbers and checking each quote."),
    ("valued", "Computing the valuation range in code."),
    ("diffed", "Comparing the S-1 with each amendment."),
    ("review", "Queueing anything a person still has to approve."),
)


def fixtures_enabled() -> bool:
    return os.environ.get("USE_FIXTURES", "1").strip().lower() in {"1", "true", "yes"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _call(module: str, name: str):
    try:
        return getattr(importlib.import_module(module), name)
    except Exception:
        return None


def _with_run(docs: list[dict], run_id: str) -> list[dict]:
    return [{**doc, "runId": run_id} for doc in docs]


def build_reviews(run_id: str, metrics: list[Metric], diffs: list[DiffItem], peers: list[Peer], notes: dict[str, str]) -> list[ReviewItem]:
    items: list[ReviewItem] = []
    for metric in metrics:
        if metric.status in {"approved", "rejected"}:
            continue
        if metric.status == "needs_review" or not metric.verified:
            items.append(
                ReviewItem(
                    id=f"rev_{run_id}_m_{metric.id}",
                    runId=run_id,
                    kind="metric",
                    refId=metric.id,
                    reason=f"{metric.name} could not be verified against its quoted passage.",
                    status="open",
                )
            )
    for diff in diffs:
        items.append(
            ReviewItem(
                id=f"rev_{run_id}_d_{diff.id}",
                runId=run_id,
                kind="diff",
                refId=diff.id,
                reason=diff.note,
                status="open",
            )
        )
    for peer in peers:
        if peer.decision != "proposed":
            continue
        reason = peer.reason
        prior = notes.get(peer.id)
        if prior:
            reason = f"Previously rejected: {prior} {peer.reason}".strip()
        items.append(
            ReviewItem(
                id=f"rev_{run_id}_p_{peer.id}",
                runId=run_id,
                kind="peer",
                refId=peer.id,
                reason=reason,
                status="open",
            )
        )
    return items


async def _from_modules(run: Run, bundle: RunBundle) -> RunBundle:
    """Replace fixture slices with real module output when those modules import."""
    ingest = _call("backend.ingest.passages", "ingest_company")
    discover = _call("backend.peers.discover", "discover_peers")
    value = _call("backend.valuation.run", "value")
    extract = _call("backend.agents.extract", "extract_metrics")
    diff_filings = _call("backend.agents.diff", "diff_filings")

    filings = bundle.filings
    passages = bundle.passages
    if ingest is not None:
        ingested = ingest(run.company, run.asOf)
        if isinstance(ingested, tuple) and len(ingested) == 2:
            filings, passages = list(ingested[0]), list(ingested[1])

    peers = bundle.peers
    if discover is not None:
        peers = list(discover(run.company, run.asOf, run.cik))

    by_filing: dict[str, list] = {}
    for passage in passages:
        by_filing.setdefault(passage.filingId, []).append(passage)

    metrics = bundle.metrics
    if extract is not None:
        found: list[Metric] = []
        for filing in filings:
            if filing.form not in {"S-1", "S-1/A"}:
                continue
            found.extend(extract(by_filing.get(filing.id, []), [], run.company))
        if found:
            metrics = found

    valuation = bundle.valuation
    if value is not None and metrics:
        valuation = value(metrics, metrics, "ev_revenue")

    diffs = bundle.diffItems
    if diff_filings is not None:
        diffs, _reviews = diff_filings(filings, by_filing, entity=run.company, run_id=run.id)
        diffs = list(diffs)

    return bundle.model_copy(
        update={"filings": filings, "passages": passages, "peers": peers, "metrics": metrics, "valuation": valuation, "diffItems": diffs}
    )


def _target_cik(bundle: RunBundle) -> str:
    """CIK of the company being valued: its S-1, otherwise the first filing that has one."""
    for filing in bundle.filings:
        if filing.form == "S-1" and filing.cik.strip():
            return filing.cik.strip()
    for filing in bundle.filings:
        if filing.cik.strip():
            return filing.cik.strip()
    return bundle.run.cik.strip()


def _emit(store: Store, run_id: str, stage: str, message: str) -> None:
    store.append_event(
        {"id": f"evt_{uuid.uuid4().hex[:12]}", "runId": run_id, "stage": stage, "message": message, "at": _now()}
    )
    current = store.get_run(run_id)
    if current is not None:
        store.save_run({**current, "stage": stage})


async def orchestrate(run_id: str, store: Store | None = None) -> None:
    store = store or get_store()
    raw = store.get_run(run_id)
    if raw is None:
        return
    run = Run.model_validate({k: v for k, v in raw.items() if k != "runId"})
    bundle = adapt(load_bundle(), run)
    live_failed = False
    if not fixtures_enabled():
        try:
            bundle = await _from_modules(run, bundle)
        except Exception:
            log.exception("live modules failed for %s", run_id)
            demo = load_bundle()
            run = run.model_copy(update={"company": demo.run.company, "cik": demo.run.cik})
            bundle = adapt(demo, run)
            current = store.get_run(run_id) or raw
            store.save_run({**current, "company": run.company, "cik": run.cik})
            live_failed = True

    if live_failed:
        _emit(store, run_id, "ingesting", "Live data failed; showing the demo company.")

    if not run.cik.strip():
        cik = _target_cik(bundle)
        if cik:
            run = run.model_copy(update={"cik": cik})
            current = store.get_run(run_id) or raw
            store.save_run({**current, "cik": run.cik})

    # Recalls run together: each Cognee cloud recall takes ~20s.
    proposed = [peer for peer in bundle.peers if peer.decision == "proposed"]
    priors = await asyncio.gather(*(recall_rejection(store, peer.company) for peer in proposed))
    notes: dict[str, str] = {peer.id: prior for peer, prior in zip(proposed, priors) if prior}

    for stage, message in _STAGES:
        if stage == "valued":
            archil = archil_connect()
            if archil.get("connected"):
                message = f"{message} Archil connected in {archil['region']}."
            else:
                message = f"{message} Archil not connected: {archil.get('reason', 'unknown')}."
        _emit(store, run_id, stage, message)

    store.save_filings(run_id, _with_run([row.model_dump() for row in bundle.filings], run_id))
    store.save_passages(run_id, _with_run([row.model_dump() for row in bundle.passages], run_id))
    store.save_peers(run_id, _with_run([row.model_dump() for row in bundle.peers], run_id))
    store.save_metrics(run_id, _with_run([row.model_dump() for row in bundle.metrics], run_id))
    store.save_valuation(run_id, bundle.valuation.model_dump())
    store.save_diffs(run_id, _with_run([row.model_dump() for row in bundle.diffItems], run_id))

    reviews = build_reviews(run_id, bundle.metrics, bundle.diffItems, bundle.peers, notes)
    store.save_reviews(run_id, [row.model_dump() for row in reviews])
    stage = "export_ready" if not any(row.status == "open" for row in reviews) else "review"
    message = "Export is open." if stage == "export_ready" else f"{sum(row.status == 'open' for row in reviews)} items need a person."
    _emit(store, run_id, stage, message)
