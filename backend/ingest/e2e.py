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
import re
import sys
import time
from pathlib import Path
from typing import Any, Optional

from backend.agents.extract import PEER_INPUT_METRICS, extract_metrics, extract_peer_inputs, has_api_key, load_env
from backend.agents.verify import normalize_ws, verify_metric
from backend.ingest import passages
from backend.peers.discover import discover_peers
from backend.valuation.run import value_from_metrics
from shared.schemas import Metric, Source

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


def _extract(client: Any, filing, entity: str):
    chunks = passages.ingest_filing(filing, root=DEFAULT_CACHE)
    selected = passages.cover_and_summary_passages(chunks, max_chars=60_000)
    log(f"  extracting {entity} from {filing.form} {filing.id} ({len(selected)} passages)")
    metrics = _reattach_quotes(extract_peer_inputs(selected, entity, client=client), selected)
    return _complete_inputs(client, selected, entity, metrics, all_chunks=chunks)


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
    target_chunks = passages.cover_and_summary_passages(ingest.passages, max_chars=150_000)
    log(f"    target extraction set: {len(target_chunks)} passages across {len(ingest.filings)} filings")
    try:
        target_metrics = extract_peer_inputs(target_chunks, target_company["name"], client=client)
        target_metrics = _reattach_quotes(target_metrics, target_chunks)
        target_metrics = _complete_inputs(
            client, target_chunks, target_company["name"], target_metrics, all_chunks=ingest.passages
        )
        target_metrics = _target_latest_inputs(
            client, ingest.passages, target_company["name"], target_metrics
        )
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
    if len(peers["peers"]) != len(peers["filings"]):
        log("peer discovery returned mismatched peer and filing counts")
        return 2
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
            if metric.verified
            and metric.name == "ipo_price"
            and metric.source.filingId == b4.id
        ),
        None,
    )
    if actual is None:
        b4_chunks = passages.cover_and_summary_passages(
            passages.ingest_filing(b4, root=DEFAULT_CACHE), max_chars=60_000
        )
        b4_metrics = _reattach_quotes(
            extract_metrics(b4_chunks, ["ipo_price"], target_company["name"], client=client),
            b4_chunks,
        )
        actual = next((m.value for m in b4_metrics if m.verified), None)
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
