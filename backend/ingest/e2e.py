"""Live end-to-end run: EDGAR -> peers -> extraction -> valuation.

Usage:
    python -m backend.ingest.e2e
    python -m backend.ingest.e2e --company FIG --limit 5 --refresh

Library usage:
    from backend.ingest.e2e import build_run_bundle
    bundle = build_run_bundle("FIG", run=existing_run)

``build_run_bundle`` returns the same schema-valid RunBundle the demo fixture
uses, including the peer 424B4 filings and passages that its valuation inputs
cite. Requires network access and GEMINI_API_KEY in the environment or the
repo-root .env unless a client is injected. No key is ever printed. The CLI
JSON report goes to stdout; progress goes to stderr.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from backend.agents.diff import extract_and_diff
from backend.agents.extract import PEER_INPUT_METRICS, extract_metrics, extract_peer_inputs, has_api_key, load_env
from backend.agents.verify import normalize_ws, verify_metric
from backend.ingest import passages
from backend.peers.discover import discover_peers
from backend.valuation.run import value_from_metrics
from shared.schemas import DiffItem, Filing, Metric, Passage, Peer, ReviewItem, Run, RunBundle, RunMode, Source, Valuation

DEFAULT_CACHE = Path(__file__).resolve().parent / ".cache" / "e2e"


class LiveRunError(RuntimeError):
    """A live run could not produce a bundle. The message is safe to show."""

    def __init__(self, message: str, *, code: int = 2) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class LiveRunResult:
    """Everything one live run produced before the CLI report or UI bundle."""

    run: Run
    target_company: dict[str, Any]
    filings: list[Filing]
    passages: list[Passage]
    metrics: list[Metric]
    peers: list[Peer]
    valuation: Valuation
    diagnostics: dict[str, Any]
    diff_items: list[DiffItem]
    review_items: list[ReviewItem]
    peer_report: list[dict[str, Any]]
    peer_warnings: list[str]
    excluded: list[dict[str, Any]]
    ingest_warnings: list[str]
    elapsed: float

    def to_bundle(self) -> RunBundle:
        bundle = RunBundle(
            run=self.run,
            filings=self.filings,
            passages=self.passages,
            metrics=self.metrics,
            peers=self.peers,
            valuation=self.valuation,
            diffItems=self.diff_items,
            reviewItems=self.review_items,
        )
        return _scope_bundle(bundle, self.run.id)


def _scope_bundle(bundle: RunBundle, run_id: str) -> RunBundle:
    """Prefix every persisted id with the run id so two runs cannot collide.

    ``Store`` keys documents by their bare id. Filings and passages from the same
    company are deterministic, so a second live run must not reuse the first
    run's keys. The rewrite covers every Source and every review reference.
    """

    def scoped(value: str) -> str:
        if (
            value.startswith(f"{run_id}_")
            or value.startswith(f"rev_{run_id}_")
            or value.startswith(f"diff_{run_id}_")
        ):
            return value
        return f"{run_id}_{value}"

    filing_ids = {filing.id: scoped(filing.id) for filing in bundle.filings}
    passage_ids = {passage.id: scoped(passage.id) for passage in bundle.passages}
    peer_ids = {peer.id: scoped(peer.id) for peer in bundle.peers}

    def source(raw, filing_map=filing_ids, passage_map=passage_ids):
        return raw.model_copy(
            update={
                "filingId": filing_map.get(raw.filingId, raw.filingId),
                "passageId": passage_map.get(raw.passageId, raw.passageId),
            }
        )

    metric_ids = {
        metric.id: scoped(metric.id)
        for metric in [
            *bundle.metrics,
            *(metric for item in bundle.valuation.peerMultiples for metric in item.inputs),
        ]
    }

    def metric(raw) -> Metric:
        return raw.model_copy(
            update={
                "id": metric_ids.get(raw.id, raw.id),
                "source": source(raw.source),
            }
        )

    filings = [filing.model_copy(update={"id": filing_ids[filing.id]}) for filing in bundle.filings]
    passages = [
        passage.model_copy(
            update={
                "id": passage_ids[passage.id],
                "filingId": filing_ids.get(passage.filingId, passage.filingId),
            }
        )
        for passage in bundle.passages
    ]
    metrics = [metric(item) for item in bundle.metrics]
    peers = [peer.model_copy(update={"id": peer_ids[peer.id]}) for peer in bundle.peers]
    diff_ids = {diff.id: scoped(diff.id) for diff in bundle.diffItems}
    diffs = [
        diff.model_copy(
            update={
                "id": diff_ids.get(diff.id, diff.id),
                "versions": [
                    version.model_copy(
                        update={
                            "filingId": filing_ids.get(version.filingId, version.filingId),
                            "source": source(version.source),
                        }
                    )
                    for version in diff.versions
                ],
            }
        )
        for diff in bundle.diffItems
    ]
    ref_maps = {"peer": peer_ids, "metric": metric_ids, "diff": diff_ids}
    reviews = [
        item.model_copy(
            update={
                "id": scoped(item.id),
                "refId": ref_maps[item.kind].get(item.refId, item.refId),
            }
        )
        for item in bundle.reviewItems
    ]
    peer_multiples = [
        item.model_copy(
            update={
                "peerId": peer_ids.get(item.peerId, item.peerId),
                "inputs": [metric(raw) for raw in item.inputs],
            }
        )
        for item in bundle.valuation.peerMultiples
    ]
    valuation = bundle.valuation.model_copy(update={"peerMultiples": peer_multiples})
    return RunBundle(
        run=bundle.run,
        filings=filings,
        passages=passages,
        metrics=metrics,
        peers=peers,
        valuation=valuation,
        diffItems=diffs,
        reviewItems=reviews,
    )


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


METRIC_HINTS = {
    "ipo_price": r"initial public offering price",
    "shares_outstanding_post_ipo": r"outstanding after this offering|shares outstanding",
    "cash_and_equivalents": r"cash and cash equivalents|\bcash\b",
    "total_debt": r"total debt|total borrowings|notes payable|bank loans|loans payable|\bdebt\b",
    "revenue": r"total revenue|total net revenue|\brevenue\b",
}


def _merge_metrics(*groups) -> list:
    merged = {}
    for group in groups:
        for metric in group:
            key = (metric.name, round(float(metric.value), 6), metric.unit, metric.period)
            merged.setdefault(key, metric)
    return list(merged.values())


def _share_quote_from_number(metric, chunks):
    """Recover a share count quote without guessing: number and share word must share a line."""
    value = abs(float(metric.value))
    forms = {f"{value:,.0f}", f"{value:.0f}"}
    for passage in chunks:
        for form in forms:
            start = passage.text.find(form)
            while start >= 0:
                end = start + len(form)
                line_start = passage.text.rfind("\n", 0, start)
                line_end = passage.text.find("\n", end)
                if line_start < 0:
                    line_start = 0
                if line_end < 0:
                    line_end = len(passage.text)
                quote = passage.text[line_start:line_end].strip()
                if quote and re.search(r"shares|stock|outstanding|offering", quote, re.I):
                    fixed = metric.model_copy(
                        update={
                            "source": metric.source.model_copy(
                                update={
                                    "filingId": passage.filingId,
                                    "passageId": passage.id,
                                    "quote": quote,
                                }
                            )
                        }
                    )
                    verified = verify_metric(fixed, chunks)
                    if verified.verified:
                        return verified
                start = passage.text.find(form, start + 1)
    return metric


def _reattach_quotes(metrics, chunks):
    """Repair a model quote attached to the wrong passage, then verify again."""
    normalized = [(normalize_ws(p.text), p) for p in chunks]
    repaired = []
    for metric in metrics:
        if not metric.verified:
            quote = normalize_ws(metric.source.quote)
            for text, passage in normalized:
                if quote and quote in text:
                    fixed = metric.model_copy(
                        update={
                            "source": metric.source.model_copy(
                                update={"filingId": passage.filingId, "passageId": passage.id}
                            )
                        }
                    )
                    metric = verify_metric(fixed, chunks)
                    break
        if not metric.verified and metric.name == "shares_outstanding_post_ipo":
            metric = _share_quote_from_number(metric, chunks)
        repaired.append(metric)
    return repaired


def _exact_quote(quote: str, text: str) -> Optional[str]:
    """Return the exact source span for a whitespace-normalized quote, if present."""
    parts = (quote or "").split()
    if not parts:
        return None
    pattern = r"\s+".join(re.escape(part) for part in parts)
    match = re.search(pattern, text)
    return text[match.start() : match.end()] if match else None


def _value_quote(value: float, text: str) -> Optional[str]:
    """Find an exact line containing a metric value for a safe review citation."""
    number = abs(float(value))
    forms = {
        f"{number:,.0f}",
        f"{number:.0f}",
        f"{number:,.1f}",
        f"{number:.1f}",
        f"{number:,.2f}",
        f"{number:.2f}",
    }
    for form in forms:
        for match in re.finditer(re.escape(form), text):
            start = text.rfind("\n", 0, match.start()) + 1
            end = text.find("\n", match.end())
            quote = text[start : end if end >= 0 else len(text)].strip()
            if quote:
                return quote
    return None


def _passage_for_filing(
    chunks: list[Passage], filing_id: str, value: float
) -> Optional[Passage]:
    """Find a citable passage in a filing, preferring one that contains the value."""
    candidates = [passage for passage in chunks if passage.filingId == filing_id]
    for passage in candidates:
        if _value_quote(value, passage.text) is not None:
            return passage
    return candidates[0] if candidates else None


def _normalize_sources(metrics: list[Metric], chunks: list[Passage]) -> list[Metric]:
    """Make every Source.quote an exact passage substring for the shared contract.

    Verification intentionally compares whitespace-normalized text. The stored
    contract is stricter: Source.quote must appear verbatim in Passage.text. When
    the original quote cannot be mapped, use a line containing the metric value;
    if there is no such line, keep a same-filing excerpt and mark the metric
    unverified so it cannot feed valuation and must appear in the review queue.
    A metric is dropped only when no passage from its filing exists at all.
    """
    by_id = {passage.id: passage for passage in chunks}
    normalized: list[Metric] = []
    for metric in metrics:
        passage = by_id.get(metric.source.passageId)
        if passage is None:
            passage = _passage_for_filing(chunks, metric.source.filingId, metric.value)
        if passage is None:
            log(f"    dropping {metric.name}: no passage from its filing is in the bundle")
            continue
        exact = _exact_quote(metric.source.quote, passage.text)
        if exact is None:
            exact = _value_quote(metric.value, passage.text)
            if exact is None:
                exact = passage.text[:240].strip()
            if not exact:
                log(f"    dropping {metric.name}: its passage is empty")
                continue
            metric = metric.model_copy(update={"verified": False, "status": "needs_review"})
            log(f"    {metric.name}: quote repaired to an exact passage excerpt and sent to review")
        source = metric.source.model_copy(
            update={"filingId": passage.filingId, "passageId": passage.id, "quote": exact}
        )
        normalized.append(metric.model_copy(update={"source": source}))
    return normalized


def _normalize_diff_sources(
    items: list[DiffItem], chunks: list[Passage]
) -> list[DiffItem]:
    """Make every diff-version Source an exact span; keep repairable items for review."""
    by_id = {passage.id: passage for passage in chunks}
    normalized: list[DiffItem] = []
    for item in items:
        versions = []
        for version in item.versions:
            passage = by_id.get(version.source.passageId)
            if passage is None:
                passage = _passage_for_filing(chunks, version.filingId, version.value)
            if passage is None:
                versions = []
                break
            exact = _exact_quote(version.source.quote, passage.text)
            if exact is None:
                exact = _value_quote(version.value, passage.text)
            if exact is None:
                exact = passage.text[:240].strip()
            if not exact:
                versions = []
                break
            source = version.source.model_copy(
                update={
                    "filingId": passage.filingId,
                    "passageId": passage.id,
                    "quote": exact,
                }
            )
            versions.append(version.model_copy(update={"source": source}))
        if versions and len(versions) == len(item.versions):
            normalized.append(item.model_copy(update={"versions": versions}))
        else:
            log(f"    dropping diff {item.id}: a version source is not in the bundle")
    return normalized


def _latest_balance_date(metrics):
    dates = [m.period for m in metrics if re.fullmatch(r"\d{4}-\d{2}-\d{2}", m.period or "")]
    return max(dates) if dates else None


def _complete_inputs(client: Any, chunks, entity: str, metrics, all_chunks=None) -> list:
    """Ask again, one metric at a time, when a first summary pass missed a field."""
    present = {metric.name for metric in metrics if metric.verified}
    missing = [name for name in PEER_INPUT_METRICS if name not in present]
    cash = [m for m in metrics if m.verified and m.name == "cash_and_equivalents"]
    if cash and all("marketable" in (m.source.quote or "").casefold() for m in cash):
        if "cash_and_equivalents" not in missing:
            missing.append("cash_and_equivalents")
    pool = all_chunks or chunks
    candidates_by_id = {}
    for name in missing:
        pattern = re.compile(METRIC_HINTS.get(name, name), re.IGNORECASE)
        hits = [p for p in pool if pattern.search(p.text) and re.search(r"\d", p.text)][:8]
        if name == "cash_and_equivalents":
            prose = [p for p in pool if re.search(r"cash and cash equivalents of", p.text, re.I)][:8]
            if prose:
                hits = prose
        for passage in hits:
            candidates_by_id[passage.id] = passage
    if not candidates_by_id:
        return metrics
    candidates = sorted(candidates_by_id.values(), key=lambda p: p.charStart)[:30]
    log(f"    repairing {', '.join(missing)} from {len(candidates)} passages")
    extra = extract_metrics(candidates, missing, entity, client=client)
    extra = _reattach_quotes(extra, candidates)
    if "cash_and_equivalents" in missing and not any(
        m.verified and m.name == "cash_and_equivalents" for m in extra
    ):
        # Some balance sheets label the line simply "Cash".
        alias = extract_metrics(candidates, ["cash"], entity, client=client)
        extra = _merge_metrics(extra, _reattach_quotes(alias, candidates))
    return _merge_metrics(metrics, [m for m in extra if m.verified])


def _table_debt_metric(chunks, entity: str, period: str):
    """Read a Total debt row deterministically when the model missed the table value."""
    number_re = re.compile(r"\d[\d,]{2,}")
    for passage in chunks:
        text = passage.text
        lines = text.splitlines(keepends=True)
        offsets = []
        cursor = 0
        for line in lines:
            offsets.append(cursor)
            cursor += len(line)
        for index, line in enumerate(lines):
            label = re.search(r"total debt", line, re.I)
            if not label:
                continue
            before = line[: label.start()]
            after = line[label.end() :]
            value_text = ""
            value_offset = 0
            if number_re.search(before):
                # Extracted tables often place the previous row's numbers before
                # this row's label. The current debt value is the next value line.
                for next_index in range(index + 1, min(index + 4, len(lines))):
                    next_line = lines[next_index]
                    next_label = re.search(r"[A-Za-z]{3,}", next_line)
                    candidate_text = next_line[: next_label.start()] if next_label else next_line
                    number = number_re.search(candidate_text)
                    if number:
                        value_text = candidate_text
                        value_offset = offsets[next_index] + number.start()
                        chosen = number
                        break
                if not value_text:
                    continue
            else:
                number = number_re.search(after)
                if number:
                    value_text = after
                    value_offset = offsets[index] + label.end() + number.start()
                    chosen = number
                else:
                    for next_index in range(index + 1, min(index + 4, len(lines))):
                        next_line = lines[next_index]
                        next_label = re.search(r"[A-Za-z]{3,}", next_line)
                        candidate_text = next_line[: next_label.start()] if next_label else next_line
                        number = number_re.search(candidate_text)
                        if number:
                            value_text = candidate_text
                            value_offset = offsets[next_index] + number.start()
                            chosen = number
                            break
                    if not value_text:
                        continue
            value = float(chosen.group(0).replace(",", ""))
            lowered = text.casefold()
            unit = "USD_thousands" if "in thousands" in lowered else "USD_millions" if "in millions" in lowered else "USD"
            quote_start = offsets[index] + (label.start() if number_re.search(before) else 0)
            quote_end = value_offset + len(chosen.group(0))
            quote = text[quote_start:quote_end].strip()
            candidate = Metric(
                id="met_total_debt_table",
                entity=entity,
                name="total_debt",
                value=value,
                unit=unit,
                period=period,
                source=Source(filingId=passage.filingId, passageId=passage.id, quote=quote),
                verified=False,
                status="needs_review",
            )
            verified = verify_metric(candidate, [passage])
            if verified.verified:
                return verified
    return None


def _target_latest_inputs(client: Any, chunks, entity: str, metrics):
    """Prefer the latest prose/table values when a balance-sheet row cannot be verified."""
    latest = _latest_balance_date(metrics)
    if latest and not any(
        m.verified and m.name == "cash_and_equivalents" and m.period == latest for m in metrics
    ):
        cash_candidates = [
            p
            for p in chunks
            if re.search(
                r"cash and cash equivalents of.{0,120}(?:million|billion)", p.text, re.I | re.S
            )
        ][:20]
        if cash_candidates:
            log(f"    repairing {latest} target cash from {len(cash_candidates)} prose passages")
            extra = extract_metrics(cash_candidates, ["cash_and_equivalents"], entity, client=client)
            extra = _reattach_quotes(extra, cash_candidates)
            metrics = _merge_metrics(metrics, [m for m in extra if m.verified])
    if latest and not any(
        m.verified and m.name == "total_debt" and m.period == latest for m in metrics
    ):
        debt_tables = [
            p
            for p in chunks
            if re.search(r"total debt", p.text, re.I)
            and re.search(r"in thousands|in millions", p.text, re.I)
            and re.search(r"\d", p.text)
        ]
        debt_prose = [
            p
            for p in chunks
            if re.search(
                r"(?:total debt|indebtedness|borrowings).{0,200}\$\s?\d", p.text, re.I | re.S
            )
            or re.search(
                r"\$\s?\d[\d,.]*\s?(?:million|billion).{0,160}(?:debt|indebtedness|borrowings)",
                p.text,
                re.I | re.S,
            )
        ]
        debt_candidates = (debt_tables + debt_prose)[:20]
        if debt_candidates:
            log(f"    repairing {latest} target debt from {len(debt_candidates)} passages")
            extra = extract_metrics(debt_candidates, ["total_debt"], entity, client=client)
            extra = _reattach_quotes(extra, debt_candidates)
            metrics = _merge_metrics(metrics, [m for m in extra if m.verified])
    if latest and not any(
        m.verified and m.name == "total_debt" and m.period == latest for m in metrics
    ):
        table_debt = _table_debt_metric(chunks, entity, latest)
        if table_debt is not None:
            metrics = _merge_metrics(metrics, [table_debt])
    return metrics


def _extract(
    client: Any,
    filing: Filing,
    entity: str,
    *,
    fetcher: Any = None,
    root: Optional[Path | str] = None,
) -> tuple[list[Metric], list[Passage]]:
    """Extract one peer and return its verified metrics together with the cited passages."""
    chunks = passages.ingest_filing(filing, fetcher=fetcher, root=root or DEFAULT_CACHE)
    selected = passages.cover_and_summary_passages(chunks, max_chars=60_000)
    log(f"  extracting {entity} from {filing.form} {filing.id} ({len(selected)} passages)")
    metrics = _reattach_quotes(extract_peer_inputs(selected, entity, client=client), selected)
    metrics = _complete_inputs(client, selected, entity, metrics, all_chunks=chunks)
    return metrics, chunks


def _diff_target(run_id: str, filings, passages, entity: str, extractor: Any = None):
    """Run the same full DIFF_METRICS extraction as the hand-wired live path."""
    passages_by_filing: dict[str, list[Passage]] = {}
    for passage in passages:
        passages_by_filing.setdefault(passage.filingId, []).append(passage)
    filing_subset = [filing for filing in filings if filing.form in {"S-1", "S-1/A"}]
    return extract_and_diff(
        filing_subset,
        {filing.id: passages_by_filing.get(filing.id, []) for filing in filing_subset},
        entity=entity,
        run_id=run_id,
        extractor=extractor,
    )


def _review_items(
    run_id: str,
    metrics: list[Metric],
    peers: list[Peer],
    diff_items: list[DiffItem],
    peer_notes: Optional[dict[str, str]] = None,
) -> list[ReviewItem]:
    """Build the same review queue the orchestrator needs, without importing core."""
    items: list[ReviewItem] = []
    seen: set[str] = set()
    seen_refs: set[tuple[str, str]] = set()
    for metric in metrics:
        if metric.status in {"approved", "rejected"}:
            continue
        if metric.status != "needs_review" and metric.verified:
            continue
        if ("metric", metric.id) in seen_refs:
            continue
        review_id = f"rev_{run_id}_m_{metric.id}"
        if review_id in seen:
            continue
        seen.add(review_id)
        seen_refs.add(("metric", metric.id))
        items.append(
            ReviewItem(
                id=review_id,
                runId=run_id,
                kind="metric",
                refId=metric.id,
                reason=f"{metric.name} could not be verified against its quoted passage.",
                status="open",
            )
        )
    for diff in diff_items:
        review_id = f"rev_{run_id}_d_{diff.id}"
        if ("diff", diff.id) in seen_refs:
            continue
        seen.add(review_id)
        seen_refs.add(("diff", diff.id))
        items.append(
            ReviewItem(
                id=review_id,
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
        prior = (peer_notes or {}).get(peer.id)
        reason = f"Previously rejected: {prior} {peer.reason}".strip() if prior else peer.reason
        review_id = f"rev_{run_id}_p_{peer.id}"
        if review_id in seen:
            continue
        seen.add(review_id)
        items.append(
            ReviewItem(
                id=review_id,
                runId=run_id,
                kind="peer",
                refId=peer.id,
                reason=reason,
                status="open",
            )
        )
    return items


def _run_live(
    company: str,
    *,
    run: Optional[Run] = None,
    as_of: Optional[str] = None,
    limit: int = 5,
    refresh: bool = False,
    client: Any = None,
    fetcher: Any = None,
    searcher: Any = None,
    ranker: Any = None,
    diff_extractor: Any = None,
    peer_notes: Optional[dict[str, str]] = None,
    root: Optional[Path | str] = None,
    on_event: Optional[Callable[[str, str], None]] = None,
) -> LiveRunResult:
    """Run the live pipeline and retain every artifact needed to persist a bundle."""
    load_env()
    emit_callback = on_event

    def emit(stage: str, message: str) -> None:
        if emit_callback is not None:
            emit_callback(stage, message)
        log(message)

    if client is None:
        if not has_api_key():
            raise LiveRunError(
                "GEMINI_API_KEY is not set. Add it to the repo-root .env or the environment."
            )
        from google import genai

        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    started = time.monotonic()
    run_id = (run.id if run and run.id else f"run_{uuid.uuid4().hex[:8]}")
    requested_as_of = as_of if as_of is not None else (run.asOf if run else None)
    mode: RunMode = run.mode if run else "live"
    root_path = Path(root) if root is not None else DEFAULT_CACHE
    limit = max(3, min(8, int(limit)))

    log(f"1/4 ingesting {company}")
    ingest = passages.ingest_company(
        company,
        as_of=requested_as_of,
        refresh=refresh,
        fetcher=fetcher,
        root=root_path,
        on_event=emit,
    )
    if not ingest.ok:
        raise LiveRunError(f"ingest failed: {ingest.reason or 'unknown ingest error'}")
    target_company = ingest.company
    target_name = str(target_company.get("name") or company)
    log(
        f"    {target_name} CIK {target_company['cik']} "
        f"({len(ingest.filings)} filings, {len(ingest.passages)} passages)"
    )

    b4 = next((filing for filing in ingest.filings if filing.form == "424B4"), None)
    if b4 is None:
        raise LiveRunError("no 424B4 found; cannot extract an IPO price")
    target_chunks = passages.cover_and_summary_passages(ingest.passages, max_chars=150_000)
    log(f"    target extraction set: {len(target_chunks)} passages across {len(ingest.filings)} filings")
    try:
        target_metrics = extract_peer_inputs(target_chunks, target_name, client=client)
        target_metrics = _reattach_quotes(target_metrics, target_chunks)
        target_metrics = _complete_inputs(
            client, target_chunks, target_name, target_metrics, all_chunks=ingest.passages
        )
        target_metrics = _target_latest_inputs(
            client, ingest.passages, target_name, target_metrics
        )
        target_metrics = _normalize_sources(target_metrics, ingest.passages)
    except Exception as exc:  # noqa: BLE001 - report a blocked extraction plainly
        raise LiveRunError(f"target extraction failed: {str(exc)[:300]}") from exc
    target_names = {metric.name for metric in target_metrics if metric.verified}
    log(f"    target metrics: {sorted(target_names)}")
    if not target_names:
        raise LiveRunError("no verified target metrics were extracted", code=1)

    log(f"2/4 discovering peers as of {target_company.get('first_s1_date')}")
    try:
        peers = discover_peers(
            target_company,
            limit=limit,
            as_of=requested_as_of,
            fetcher=fetcher,
            searcher=searcher,
            ranker=ranker,
            on_event=emit,
            refresh=refresh,
        )
    except Exception as exc:  # noqa: BLE001 - network or EDGAR failure
        raise LiveRunError(f"peer discovery failed: {str(exc)[:300]}") from exc
    log(f"    {len(peers['peers'])} peers proposed; {len(peers['warnings'])} warning(s)")
    if not peers["peers"]:
        log("peer discovery returned no usable peers; the bundle will be unsupported")

    log("3/4 extracting peer metrics")
    if len(peers["peers"]) != len(peers["filings"]):
        raise LiveRunError("peer discovery returned mismatched peer and filing counts")
    metrics_by_peer: dict[str, list[Metric]] = {}
    peer_report: list[dict[str, Any]] = []
    peer_documents: list[tuple[Filing, list[Passage]]] = []
    for peer, filing in zip(peers["peers"], peers["filings"]):
        try:
            metrics, chunks = _extract(
                client,
                filing,
                peer.company,
                fetcher=fetcher,
                root=root_path,
            )
            metrics = _normalize_sources(metrics, chunks)
            metrics_by_peer[peer.id] = metrics
            peer_documents.append((filing, chunks))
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

    actual_metric = next(
        (
            metric
            for metric in target_metrics
            if metric.verified
            and metric.name == "ipo_price"
            and metric.source.filingId == b4.id
        ),
        None,
    )
    actual = actual_metric.value if actual_metric is not None else None
    if actual is None:
        try:
            b4_chunks = passages.cover_and_summary_passages(
                passages.ingest_filing(b4, fetcher=fetcher, root=root_path), max_chars=60_000
            )
            b4_metrics = _normalize_sources(
                _reattach_quotes(
                    extract_metrics(b4_chunks, ["ipo_price"], target_name, client=client),
                    b4_chunks,
                ),
                b4_chunks,
            )
            fallback = next((metric for metric in b4_metrics if metric.verified), None)
            if fallback is not None:
                target_metrics = _merge_metrics(target_metrics, [fallback])
                actual = fallback.value
        except Exception as exc:  # noqa: BLE001 - a missing price is reported by valuation
            log(f"    fallback IPO price extraction failed: {str(exc)[:200]}")

    if diff_extractor is None:
        def diff_extractor(chunks, names, entity):
            return extract_metrics(chunks, names, entity, client=client)

    try:
        diff_metrics, diff_items, _ = _diff_target(
            run_id,
            ingest.filings,
            ingest.passages,
            target_name,
            extractor=diff_extractor,
        )
        target_metrics = _normalize_sources(
            _merge_metrics(target_metrics, diff_metrics), ingest.passages
        )
        diff_items = _normalize_diff_sources(diff_items, ingest.passages)
    except Exception as exc:  # noqa: BLE001 - diff is part of the live contract
        raise LiveRunError(f"diff extraction failed: {str(exc)[:300]}") from exc
    review_items = _review_items(
        run_id, target_metrics, peers["peers"], diff_items, peer_notes
    )

    log("4/4 valuing")
    valuation, diagnostics = value_from_metrics(
        target_company,
        target_metrics,
        peers["peers"],
        metrics_by_peer,
        actual_ipo_price=actual,
    )

    bundle_filings = list(ingest.filings)
    bundle_passages = list(ingest.passages)
    seen_filings = {filing.id for filing in bundle_filings}
    seen_passages = {passage.id for passage in bundle_passages}
    for filing, chunks in peer_documents:
        if filing.id not in seen_filings:
            bundle_filings.append(filing)
            seen_filings.add(filing.id)
        for passage in chunks:
            if passage.id not in seen_passages:
                bundle_passages.append(passage)
                seen_passages.add(passage.id)

    stage = (
        "review"
        if valuation.method == "unsupported"
        or any(item.status == "open" for item in review_items)
        else "export_ready"
    )
    resolved_as_of = str(requested_as_of or target_company.get("first_s1_date") or "")
    if not resolved_as_of:
        raise LiveRunError("could not determine an as-of date for the run")
    final_run = Run(
        id=run_id,
        company=target_name,
        cik=str(target_company.get("cik") or ""),
        asOf=resolved_as_of,
        mode=mode,
        stage=stage,
    )
    return LiveRunResult(
        run=final_run,
        target_company=target_company,
        filings=bundle_filings,
        passages=bundle_passages,
        metrics=target_metrics,
        peers=list(peers["peers"]),
        valuation=valuation,
        diagnostics=diagnostics,
        diff_items=diff_items,
        review_items=review_items,
        peer_report=peer_report,
        peer_warnings=list(peers["warnings"]),
        excluded=list(peers["excluded"]),
        ingest_warnings=list(ingest.warnings),
        elapsed=round(time.monotonic() - started, 1),
    )


def build_run_bundle(
    company: str,
    *,
    run: Optional[Run] = None,
    as_of: Optional[str] = None,
    limit: int = 5,
    refresh: bool = False,
    client: Any = None,
    fetcher: Any = None,
    searcher: Any = None,
    ranker: Any = None,
    diff_extractor: Any = None,
    peer_notes: Optional[dict[str, str]] = None,
    root: Optional[Path | str] = None,
    on_event: Optional[Callable[[str, str], None]] = None,
) -> RunBundle:
    """Run the live pipeline and return the schema-valid bundle Hide can persist.

    Pass the caller's existing ``Run`` to keep its id, mode and as-of date. The
    returned bundle includes the peer 424B4 filings and passages that peer-metric
    sources cite, not just the target's documents. Every bundled ID is run-scoped
    so repeated runs cannot overwrite one another in ``Store``. Pass ``peer_notes``
    to retain prior analyst rejections in peer reviews. Raises ``LiveRunError``
    when ingestion, extraction or diffing cannot produce a defensible snapshot;
    an unsupported valuation is returned as a normal bundle with its reason.
    """
    return _run_live(
        company,
        run=run,
        as_of=as_of,
        limit=limit,
        refresh=refresh,
        client=client,
        fetcher=fetcher,
        searcher=searcher,
        ranker=ranker,
        diff_extractor=diff_extractor,
        peer_notes=peer_notes,
        root=root,
        on_event=on_event,
    ).to_bundle()


async def build_run_bundle_async(company: str, **kwargs: Any) -> RunBundle:
    """Async handoff for Hide's background task; runs the blocking pipeline off-loop."""
    return await asyncio.to_thread(build_run_bundle, company, **kwargs)


def _report(result: LiveRunResult) -> dict[str, Any]:
    target = result.target_company
    target_cik = str(target.get("cik") or "")
    target_filings = [filing for filing in result.filings if filing.cik == target_cik]
    target_filing_ids = {filing.id for filing in target_filings}
    target_passages = [
        passage for passage in result.passages if passage.filingId in target_filing_ids
    ]
    return {
        "ok": result.valuation.method != "unsupported",
        "elapsedSeconds": result.elapsed,
        "asOf": target.get("first_s1_date"),
        "target": {
            "company": target.get("name"),
            "cik": target.get("cik"),
            "sic": target.get("sic"),
            "filings": [filing.form for filing in target_filings],
            "passages": len(target_passages),
            "metrics": _metric_summary(result.metrics),
            "warnings": result.ingest_warnings,
        },
        "peers": result.peer_report,
        "peerWarnings": result.peer_warnings,
        "excluded": result.excluded,
        "valuation": result.valuation.model_dump(),
        "valuationDiagnostics": result.diagnostics,
    }


def run(company: str, limit: int, as_of: Optional[str], refresh: bool) -> int:
    """CLI entry point: print the JSON report and return its shell status."""
    try:
        result = _run_live(company, as_of=as_of, limit=limit, refresh=refresh)
    except LiveRunError as exc:
        log(str(exc))
        return exc.code
    report = _report(result)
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
