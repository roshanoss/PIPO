"""Compare the S-1 against each S-1/A and run tie-out checks. Extraction is the LLM's job;
every comparison and sum here is plain Python."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from typing import Callable, Iterable, Mapping, Optional, Sequence

from shared.schemas import DiffItem, DiffVersion, Filing, Metric, Passage, ReviewItem

from .extract import extract_metrics, parallel_map
from .verify import unit_scale

DIFF_METRICS = [
    "revenue", "revenue_segment", "gross_profit", "operating_loss", "net_loss", "operating_cash_flow",
    "cash_and_equivalents", "total_debt", "total_assets", "stockholders_equity", "shares_offered",
    "price_range_low", "price_range_high", "shares_outstanding_post_ipo", "key_customer_or_user_metric",
]

SEGMENT_SEP = "_segment:"
SUMMARY_SECTION_RE = re.compile(r"summary|selected (consolidated )?financial|highlights|the offering", re.I)
STATEMENTS_SECTION_RE = re.compile(r"statements? of|balance sheets?|financial statements|notes to", re.I)
VALUE_REL_TOL = 1e-6
ROUNDING_PER_ITEM = 0.05  # each printed figure may be rounded by half a unit in its last (tenths) place

Extractor = Callable[[Sequence[Passage], Sequence[str], str], list[Metric]]
Key = tuple[str, str]  # (metric name, period)


# ---------- helpers ----------

def absolute(metric: Metric) -> float:
    return metric.value * unit_scale(metric.unit)


def same_value(a: Metric, b: Metric) -> bool:
    return math.isclose(absolute(a), absolute(b), rel_tol=VALUE_REL_TOL, abs_tol=1e-9)


def _slug(*parts: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", "_".join(parts).lower()).strip("_")


def _version(m: Metric) -> DiffVersion:
    return DiffVersion(filingId=m.source.filingId, value=m.value, source=m.source)


def _section_of(m: Metric, passages: Mapping[str, Passage]) -> str:
    p = passages.get(m.source.passageId)
    return (p.section or "") if p else ""


def _group(metrics: Iterable[Metric]) -> dict[Key, list[Metric]]:
    groups: dict[Key, list[Metric]] = defaultdict(list)
    for m in metrics:
        groups[(m.name, m.period)].append(m)
    return groups


def _review(run_id: str, diff: DiffItem) -> ReviewItem:
    return ReviewItem(id=f"rev_{diff.id}", runId=run_id, kind="diff", refId=diff.id, reason=diff.note, status="open")


def _fmt(m: Metric) -> str:
    return f"{m.value:g} {m.unit}"


# ---------- cross-filing changes ----------

def _representative(metrics: Sequence[Metric], passages: Mapping[str, Passage]) -> Metric:
    """One value per filing for cross-filing comparison: prefer verified, then summary sections."""
    return sorted(
        metrics,
        key=lambda m: (not m.verified, not SUMMARY_SECTION_RE.search(_section_of(m, passages))),
    )[0]


def find_changes(
    by_filing: Sequence[tuple[Filing, list[Metric]]], passages: Mapping[str, Passage]
) -> list[DiffItem]:
    """One 'changed' DiffItem per (metric, period) whose value differs across filings."""
    versions: dict[Key, list[Metric]] = defaultdict(list)
    for _, metrics in by_filing:
        for key, group in _group(metrics).items():
            versions[key].append(_representative(group, passages))
    items = []
    for (name, period), ms in versions.items():
        if len(ms) < 2 or all(same_value(ms[0], m) for m in ms[1:]):
            continue
        trail = " -> ".join(f"{_fmt(m)} ({m.source.filingId})" for m in ms)
        items.append(DiffItem(
            id=f"diff_changed_{_slug(name, period)}", metricName=name, kind="changed",
            note=f"{name} {period} changed across filings: {trail}", versions=[_version(m) for m in ms],
        ))
    return items


# ---------- tie-out checks within one filing ----------

def check_parts_sum(filing_id: str, metrics: Sequence[Metric]) -> list[DiffItem]:
    """(a) Components named '<total>_segment:<label>' must sum to '<total>' for the same period."""
    groups = _group(metrics)
    parts: dict[Key, list[Metric]] = defaultdict(list)
    for (name, period), ms in groups.items():
        if SEGMENT_SEP in name:
            parts[(name.split(SEGMENT_SEP)[0], period)].append(ms[0])
    items = []
    for (total_name, period), segs in parts.items():
        totals = groups.get((total_name, period))
        if not totals or len(segs) < 2:
            continue
        total = totals[0]
        parts_sum = sum(absolute(s) for s in segs)
        tolerance = ROUNDING_PER_ITEM * unit_scale(total.unit) * (len(segs) + 1)
        if abs(parts_sum - absolute(total)) <= tolerance:
            continue
        sum_in_unit = parts_sum / unit_scale(total.unit)
        items.append(DiffItem(
            id=f"diff_tieout_parts_{_slug(filing_id, total_name, period)}", metricName=total_name,
            kind="tie_out_fail",
            note=(f"{total_name} {period}: components sum to {sum_in_unit:.1f} {total.unit} "
                  f"but reported total is {_fmt(total)} in {filing_id}."),
            versions=[_version(total)] + [_version(s) for s in segs],
        ))
    return items


def _section_conflicts(
    filing_id: str, metrics: Sequence[Metric], passages: Mapping[str, Passage]
) -> list[DiffItem]:
    """(b) summary vs financial statements -> tie_out_fail; (c) any other cross-section mismatch -> inconsistent."""
    items = []
    for (name, period), ms in _group(metrics).items():
        if SEGMENT_SEP in name or len(ms) < 2 or all(same_value(ms[0], m) for m in ms[1:]):
            continue
        sections = {m.source.passageId: _section_of(m, passages) for m in ms}
        in_summary = [m for m in ms if SUMMARY_SECTION_RE.search(sections[m.source.passageId])]
        in_statements = [m for m in ms if STATEMENTS_SECTION_RE.search(sections[m.source.passageId])]
        summary_vs_statements = any(not same_value(a, b) for a in in_summary for b in in_statements)
        kind = "tie_out_fail" if summary_vs_statements else "inconsistent"
        where = "; ".join(f"{_fmt(m)} in '{sections[m.source.passageId] or m.source.passageId}'" for m in ms)
        label = "summary does not tie to financial statements" if summary_vs_statements else "differs across sections"
        items.append(DiffItem(
            id=f"diff_{kind}_{_slug(filing_id, name, period)}", metricName=name, kind=kind,
            note=f"{name} {period} {label} in {filing_id}: {where}.", versions=[_version(m) for m in ms],
        ))
    return items


def tie_out_checks(
    filing_id: str, metrics: Sequence[Metric], passages: Mapping[str, Passage]
) -> list[DiffItem]:
    return check_parts_sum(filing_id, metrics) + _section_conflicts(filing_id, metrics, passages)


# ---------- entry point ----------

def _filing_order(filings: Iterable[Filing]) -> list[Filing]:
    rank = {"S-1": 0, "S-1/A": 1}
    return sorted((f for f in filings if f.form in rank), key=lambda f: (rank[f.form], f.filedAt))


def _unverified_reviews(run_id: str, metrics: Iterable[Metric]) -> list[ReviewItem]:
    return [
        ReviewItem(id=f"rev_{m.id}", runId=run_id, kind="metric", refId=m.id,
                   reason=f"{m.name} {m.period} = {_fmt(m)} could not be verified against its quote.",
                   status="open")
        for m in metrics if m.status == "needs_review"
    ]


def diff_from_metrics(
    by_filing: Sequence[tuple[Filing, list[Metric]]],
    passages: Mapping[str, Passage],
    run_id: str = "",
) -> tuple[list[DiffItem], list[ReviewItem]]:
    """Pure comparison step: no LLM. Useful when metrics are already extracted."""
    diffs = find_changes(by_filing, passages)
    reviews: list[ReviewItem] = []
    for filing, metrics in by_filing:
        checks = tie_out_checks(filing.id, metrics, passages)
        diffs.extend(checks)
        reviews.extend(_review(run_id, d) for d in checks)
        reviews.extend(_unverified_reviews(run_id, metrics))
    return diffs, reviews


def extract_and_diff(
    filings: Sequence[Filing],
    passages_by_filing: Mapping[str, Sequence[Passage]],
    *,
    entity: str = "",
    run_id: str = "",
    extractor: Optional[Extractor] = None,
) -> tuple[list[Metric], list[DiffItem], list[ReviewItem]]:
    """One extraction pass for the whole run: every S-1/S-1/A in parallel, then the Python diff.

    Returns (metrics, diffs, reviews) so callers do not extract the same filings twice.
    """
    extract = extractor or extract_metrics
    ordered = _filing_order(filings)
    extracted = parallel_map(
        lambda f: extract(list(passages_by_filing.get(f.id, [])), DIFF_METRICS, entity or f.cik), ordered
    )
    by_filing = list(zip(ordered, extracted))
    passages = {p.id: p for ps in passages_by_filing.values() for p in ps}
    diffs, reviews = diff_from_metrics(by_filing, passages, run_id)
    return [m for ms in extracted for m in ms], diffs, reviews


def diff_filings(
    filings: Sequence[Filing],
    passages_by_filing: Mapping[str, Sequence[Passage]],
    *,
    entity: str = "",
    run_id: str = "",
    extractor: Optional[Extractor] = None,
) -> tuple[list[DiffItem], list[ReviewItem]]:
    """Extract DIFF_METRICS from the S-1 and every S-1/A, then compare them in Python.

    Returns 'changed' items across filings, tie-out items within each filing, and ReviewItems
    for every tie-out failure and every metric that did not verify.
    """
    _, diffs, reviews = extract_and_diff(
        filings, passages_by_filing, entity=entity, run_id=run_id, extractor=extractor
    )
    return diffs, reviews
