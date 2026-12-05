"""Discover 5-8 recently IPO'd peers that priced before the target's first S-1.

The candidate universe is deterministic and comes from EDGAR full-text search: every
424B4 in ``[first S-1 - 24 months, first S-1)``, filtered by the target's SIC code.
You.com adds human-readable citations when a key is configured, and an optional LLM
ranks the shortlist. Neither enrichment step can add or remove an as-of-valid candidate;
the fallback ranking is deterministic.
"""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Optional, Sequence

from shared.schemas import Citation, Filing, Peer

from backend.ingest import EdgarError, HttpFetcher, edgar

log = logging.getLogger(__name__)

EFTS_URL = "https://efts.sec.gov/LATEST/search-index"
EFTS_PAGE_SIZE = 100
EFTS_MAX_ROWS = 2_000
MIN_PEERS = 5
MIN_USABLE_PEERS = 3
MAX_PEERS = 8
SHORTLIST = 18
SPAC_SICS = {"6770"}
YDC_URL = "https://ydc-index.io/v1/search"
DEFAULT_RANK_MODEL = "gemini-3.5-flash-lite"


class PeerDiscoveryError(RuntimeError):
    """Peer discovery could not build a defensible candidate set."""


@dataclass
class Candidate:
    cik: str
    company: str
    ticker: Optional[str]
    sic: str
    sic_tier: int
    ipo_date: str
    accession: str
    filing: Optional[Filing] = None
    snippet: str = ""
    citations: list[Citation] = field(default_factory=list)

    @property
    def peer_id(self) -> str:
        return f"peer_{self.cik}"

    def label(self) -> dict[str, Any]:
        return {
            "id": self.peer_id,
            "company": self.company,
            "ticker": self.ticker,
            "sic": self.sic,
            "ipoDate": self.ipo_date,
            "snippet": self.snippet,
        }


@dataclass
class Excluded:
    reason: str
    examples: list[str] = field(default_factory=list)
    count: int = 0


def _total_value(payload: dict[str, Any]) -> int:
    total = (payload.get("hits") or {}).get("total")
    if isinstance(total, dict):
        total = total.get("value")
    try:
        return int(total or 0)
    except (TypeError, ValueError):
        return 0


def _hits(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return list((payload.get("hits") or {}).get("hits") or [])


def fetch_efts_424b4(
    start: str,
    end: str,
    *,
    fetcher: Optional[HttpFetcher] = None,
    refresh: bool = False,
) -> list[dict[str, Any]]:
    """Every 424B4 hit in the inclusive date window, paged 100 at a time."""
    fetcher = fetcher or HttpFetcher()
    rows: list[dict[str, Any]] = []
    offset = 0
    total = None
    while offset < EFTS_MAX_ROWS:
        params = {
            "q": "",
            "forms": "424B4",
            "dateRange": "custom",
            "startdt": start,
            "enddt": end,
            "from": offset,
            "size": EFTS_PAGE_SIZE,
        }
        url = f"{EFTS_URL}?{urllib.parse.urlencode(params)}"
        payload = fetcher.get_json(url, refresh=refresh)
        if total is None:
            total = _total_value(payload)
        page = _hits(payload)
        if not page:
            break
        rows.extend(page)
        offset += len(page)
        if total is not None and offset >= total:
            break
    return rows


def _split_display(display: str) -> tuple[str, Optional[str]]:
    text = re.sub(r"\s+", " ", display or "").strip()
    ticker_match = re.search(r"\(([A-Z][A-Z0-9.\-]{0,7})\)\s*\(CIK", text)
    ticker = ticker_match.group(1) if ticker_match else None
    name = re.sub(r"\s*\([^)]*\)\s*", " ", text).strip()
    return name, ticker


def _best_sic(sics: Sequence[str], target_sic: str) -> tuple[Optional[str], int]:
    target = re.sub(r"\D", "", target_sic or "")[:4]
    if not target:
        return None, 0
    cleaned = [re.sub(r"\D", "", str(sic))[:4] for sic in sics]
    if target in cleaned:
        return target, 1
    siblings = [sic for sic in cleaned if sic[:3] == target[:3]]
    if siblings:
        return siblings[0], 2
    return None, 0


def _is_spac(sic: str, company: str) -> bool:
    if sic in SPAC_SICS:
        return True
    lowered = company.casefold()
    return "acquisition corp" in lowered or "blank check" in lowered or "acquisition co" in lowered


def _days_between(a: str, b: str) -> int:
    return abs((datetime.strptime(a, "%Y-%m-%d") - datetime.strptime(b, "%Y-%m-%d")).days)


def _exclude(excluded: dict[str, Excluded], reason: str, label: str = "") -> None:
    item = excluded.setdefault(reason, Excluded(reason))
    item.count += 1
    if label and len(item.examples) < 5:
        item.examples.append(label[:80])


def _candidate_from_hit(
    hit: dict[str, Any],
    *,
    target_cik: str,
    target_sic: str,
    window_start: str,
    first_s1: str,
    excluded: dict[str, Excluded],
) -> Optional[Candidate]:
    source = hit.get("_source") or {}
    ciks = [edgar.normalize_cik(str(value)) for value in source.get("ciks") or [] if str(value).strip()]
    if not ciks:
        _exclude(excluded, "missing_cik")
        return None
    if target_cik in ciks:
        return None
    cik = ciks[0]
    sics = [str(value).strip() for value in source.get("sics") or [] if str(value).strip()]
    display = (source.get("display_names") or [""])[0]
    company, ticker = _split_display(display)
    if any(value in SPAC_SICS for value in sics) or _is_spac("", company):
        _exclude(excluded, "spac", company)
        return None
    sic, tier = _best_sic(sics, target_sic)
    if not sic:
        _exclude(excluded, "sic_mismatch", company)
        return None
    if not ticker:
        _exclude(excluded, "no_ticker", company)
        return None
    ipo_date = str(source.get("file_date") or "")
    if not ipo_date:
        _exclude(excluded, "missing_date", company)
        return None
    if ipo_date >= first_s1:
        _exclude(excluded, "after_target_s1", company)
        return None
    if ipo_date < window_start:
        _exclude(excluded, "outside_window", company)
        return None
    accession = str(source.get("adsh") or "")
    if not accession:
        _exclude(excluded, "missing_accession", company)
        return None
    return Candidate(
        cik=cik,
        company=company,
        ticker=ticker,
        sic=sic,
        sic_tier=tier,
        ipo_date=ipo_date,
        accession=accession,
    )


def _enrich(
    candidate: Candidate,
    fetcher: HttpFetcher,
    *,
    target_sic: str,
    refresh: bool = False,
) -> Candidate:
    """Confirm the 424B4 through the submissions API and attach the real document URL."""
    submissions = edgar.fetch_submissions(candidate.cik, fetcher=fetcher, refresh=refresh)
    rows = edgar.all_filing_rows(submissions, fetcher=fetcher, refresh=refresh)
    row = next(
        (item for item in rows if item.get("accessionNumber") == candidate.accession),
        None,
    )
    if row is None:
        row = next(
            (
                item
                for item in rows
                if item.get("form") == "424B4" and item.get("filingDate") == candidate.ipo_date
            ),
            None,
        )
    if row is None:
        raise PeerDiscoveryError(f"424B4 {candidate.accession} not found in submissions")
    filing = edgar.build_filing(candidate.cik, row)
    if filing is None:
        raise PeerDiscoveryError(f"424B4 {candidate.accession} has no usable primary document")
    profile_sic = re.sub(r"\D", "", str(submissions.get("sic") or ""))[:4]
    company = str(submissions.get("name") or candidate.company)
    if profile_sic in SPAC_SICS or _is_spac(profile_sic, company):
        raise PeerDiscoveryError(f"{company} is a blank-check company")
    confirmed_sic, confirmed_tier = _best_sic([profile_sic or candidate.sic], target_sic)
    if not confirmed_sic:
        raise PeerDiscoveryError(
            f"{company} reports SIC {profile_sic or 'unknown'}, outside the target's SIC group"
        )
    tickers = submissions.get("tickers") or []
    candidate.company = company
    candidate.ticker = str(tickers[0]) if tickers else candidate.ticker
    candidate.sic = confirmed_sic
    candidate.sic_tier = confirmed_tier
    candidate.filing = filing
    return candidate


def _youcom_search(query: str, *, count: int = 5) -> list[dict[str, str]]:
    """Best-effort cited web results. Missing key or an API error yields no citations."""
    api_key = os.environ.get("YOU_COM_KEY") or os.environ.get("YOUCOM_API_KEY")
    if not api_key:
        return []
    body = json.dumps({"query": query, "count": count}).encode("utf-8")
    request = urllib.request.Request(
        YDC_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-API-Key": api_key,
            "User-Agent": "PIPO Hackathon dev@example.com",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        log.warning("You.com search failed for %r: %s", query, exc)
        return []
    results = (payload.get("results") or {}).get("web") or []
    hits: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in results:
        url = str(item.get("url") or "")
        if not url.startswith("https://") or url in seen:
            continue
        seen.add(url)
        snippet = item.get("snippet") or item.get("description") or ""
        if not snippet and item.get("snippets"):
            snippet = (item.get("snippets") or [""])[0]
        hits.append(
            {
                "title": str(item.get("title") or url)[:200],
                "url": url,
                "snippet": re.sub(r"\s+", " ", str(snippet)).strip()[:400],
            }
        )
        if len(hits) >= 3:
            break
    return hits


def _gemini_rank(candidates: Sequence[dict[str, Any]]) -> list[dict[str, str]]:
    """One LLM call ranks the shortlist. Missing key/failure falls back to deterministic order."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key or not candidates:
        return []
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        log.warning("google-genai is not installed; using deterministic peer order")
        return []

    schema = {
        "type": "object",
        "properties": {
            "ranked": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "reason": {"type": "string"},
                    },
                    "required": ["id", "reason"],
                },
            }
        },
        "required": ["ranked"],
    }
    prompt = (
        "Rank these IPO peers for a comparable-company valuation. Prefer the same SIC "
        "and business model, then the more recent IPO. Only use the facts provided; do "
        "not invent revenue, customers or products. Return every id once.\n\n"
        + json.dumps(candidates, ensure_ascii=False)
    )
    try:
        client = genai.Client(api_key=api_key)
        config = types.GenerateContentConfig(
            system_instruction=(
                "You rank IPO comparables for an equity research analyst. You never do "
                "arithmetic and never invent facts. Return JSON matching the schema."
            ),
            response_mime_type="application/json",
            response_json_schema=schema,
            max_output_tokens=4000,
            temperature=0.0,
        )
        response = client.models.generate_content(
            model=os.environ.get("GEMINI_MODEL") or DEFAULT_RANK_MODEL,
            contents=prompt,
            config=config,
        )
        payload = json.loads(response.text or "")
    except Exception as exc:  # noqa: BLE001 - enrichment must never break discovery
        log.warning("peer ranking failed; using deterministic order: %s", exc)
        return []
    rows = payload.get("ranked") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return []
    clean: list[dict[str, str]] = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        clean.append({"id": str(row["id"]), "reason": str(row.get("reason") or "")[:300]})
    return clean


def _deterministic_order(candidates: Sequence[Candidate]) -> list[Candidate]:
    """Recent IPOs first within a SIC tier; CIK breaks ties. No wall-clock input."""
    return sorted(
        candidates,
        key=lambda item: (
            item.sic_tier,
            -datetime.strptime(item.ipo_date, "%Y-%m-%d").toordinal(),
            item.cik,
        ),
    )


def rank_candidates(
    candidates: Sequence[Candidate],
    *,
    limit: int = MAX_PEERS,
    ranker: Optional[Callable[[Sequence[dict[str, Any]]], Sequence[dict[str, str]]]] = None,
) -> list[Candidate]:
    """Apply the optional LLM order, then append every omitted candidate in input order."""
    ordered = list(candidates)
    if ranker is not None and ordered:
        try:
            ranked_rows = list(ranker([item.label() for item in ordered]) or [])
        except Exception as exc:  # noqa: BLE001 - optional enrichment
            log.warning("ranker raised; using deterministic order: %s", exc)
            ranked_rows = []
        by_id = {item.peer_id: item for item in ordered}
        chosen: list[Candidate] = []
        reasons: dict[str, str] = {}
        for row in ranked_rows:
            peer_id = str(row.get("id") or "")
            candidate = by_id.get(peer_id)
            if candidate is None or candidate in chosen:
                continue
            chosen.append(candidate)
            reason = str(row.get("reason") or "").strip()
            if reason:
                reasons[candidate.peer_id] = reason
        for candidate in ordered:
            if candidate not in chosen:
                chosen.append(candidate)
        for candidate in chosen:
            candidate.snippet = candidate.snippet or reasons.get(candidate.peer_id, "")
        ordered = chosen
    return ordered[: max(1, min(limit, MAX_PEERS))]


def _months_before(ipo_date: str, first_s1: str) -> int:
    ipo = datetime.strptime(ipo_date, "%Y-%m-%d").date()
    anchor = datetime.strptime(first_s1, "%Y-%m-%d").date()
    return max(0, (anchor - ipo).days // 30)


def _reason(candidate: Candidate, target: dict[str, Any], first_s1: str) -> str:
    sic_description = target.get("sicDescription") or "same industry code"
    months = _months_before(candidate.ipo_date, first_s1)
    parts = [
        f"SIC {candidate.sic} match ({sic_description}); priced {candidate.ipo_date}, "
        f"{months} months before the target's first S-1."
    ]
    if candidate.snippet:
        parts.append(candidate.snippet[:220])
    return " ".join(parts)[:400]


def _citations(candidate: Candidate, web: Sequence[dict[str, str]]) -> list[Citation]:
    citations = [
        Citation(
            title=f"{candidate.company} - Form 424B4 prospectus",
            url=candidate.filing.url if candidate.filing else "",
        )
    ]
    for item in web:
        url = item.get("url", "")
        if url.startswith("https://") and all(citation.url != url for citation in citations):
            citations.append(Citation(title=item.get("title") or url, url=url))
        if len(citations) >= 3:
            break
    return citations


class PeerDiscoveryResult(list):
    """A list of peers that also carries the named discovery diagnostics."""

    def __init__(
        self,
        ok: bool,
        peers: Sequence[Peer],
        excluded: Sequence[dict[str, str]],
        warnings: Sequence[str],
        filings: Sequence[Filing],
    ) -> None:
        super().__init__(peers)
        self.ok = ok
        self.excluded = list(excluded)
        self.warnings = list(warnings)
        self.filings = list(filings)

    def __getitem__(self, key):  # type: ignore[override]
        if isinstance(key, str):
            if key == "peers":
                return list(self)
            return getattr(self, key)
        return super().__getitem__(key)

    def get(self, key: str, default: Any = None) -> Any:
        return self[key] if key in {"ok", "peers", "excluded", "warnings", "filings"} else default

    def keys(self) -> tuple[str, ...]:
        return ("ok", "peers", "excluded", "warnings", "filings")


def discover_peers(
    target: dict[str, Any] | str,
    as_of: Optional[str] = None,
    cik: Optional[str] = None,
    *,
    limit: int = MAX_PEERS,
    persist: Optional[Callable[[str, Sequence[Any]], None]] = None,
    on_event: Optional[Callable[[str, str], None]] = None,
    fetcher: Optional[HttpFetcher] = None,
    searcher: Optional[Callable[[str], Sequence[dict[str, str]]]] = None,
    ranker: Optional[Callable[[Sequence[dict[str, Any]]], Sequence[dict[str, str]]]] = None,
    refresh: bool = False,
) -> dict[str, Any]:
    """Return ``{ok, peers, excluded, warnings, filings}`` for one target company.

    ``target`` is ``ingest_company(...).company``: cik, company, sic, sicDescription and
    first_s1_date. The as-of rule is enforced in code: every peer priced strictly before
    the target's first S-1 and no earlier than 24 months before it.
    """
    fetcher = fetcher or HttpFetcher()
    emit = on_event or (lambda stage, message: None)
    searcher = searcher or _youcom_search
    ranker = ranker if ranker is not None else _gemini_rank

    if isinstance(target, str):
        from backend.ingest import ingest_company

        resolved = ingest_company(target, as_of=as_of, fetcher=fetcher, refresh=refresh)
        if not resolved.ok:
            return PeerDiscoveryResult(
                False, [], [], [resolved.reason or "target company could not be resolved"], []
            )
        target = dict(resolved.company)
    if cik:
        target = {**target, "cik": cik}

    target_cik = edgar.normalize_cik(target.get("cik") or "")
    target_sic = re.sub(r"\D", "", str(target.get("sic") or ""))[:4]
    first_s1 = str(target.get("first_s1_date") or "")
    if not first_s1:
        raise PeerDiscoveryError("target is missing first_s1_date")
    if not target_sic:
        raise PeerDiscoveryError("target is missing its SIC code")

    anchor = min(first_s1, as_of) if as_of else first_s1
    window_start = edgar.shift_months(anchor, -24)
    window_end = edgar.day_before(anchor)
    emit("peers_proposed", f"Scanning 424B4 filings from {window_start} to {window_end}")

    excluded: dict[str, Excluded] = {}
    hits = fetch_efts_424b4(window_start, window_end, fetcher=fetcher, refresh=refresh)
    if not hits:
        return PeerDiscoveryResult(
            False, [], [], ["EDGAR full-text search returned no 424B4 filings in the window."], []
        )

    by_cik: dict[str, Candidate] = {}
    for hit in hits:
        candidate = _candidate_from_hit(
            hit,
            target_cik=target_cik,
            target_sic=target_sic,
            window_start=window_start,
            first_s1=anchor,
            excluded=excluded,
        )
        if candidate is None:
            continue
        current = by_cik.get(candidate.cik)
        if current is None or candidate.ipo_date < current.ipo_date:
            by_cik[candidate.cik] = candidate

    candidates = _deterministic_order(list(by_cik.values()))
    if not candidates:
        return PeerDiscoveryResult(
            False,
            [],
            [item.__dict__ for item in excluded.values()],
            ["No as-of-valid peer candidates matched the target's SIC code."],
            [],
        )

    emit("peers_proposed", f"{len(candidates)} candidates share the target's SIC")
    shortlist = candidates[:SHORTLIST]
    confirmed: list[Candidate] = []
    confirm_errors: list[str] = []

    def confirm(candidate: Candidate) -> Optional[Candidate]:
        try:
            return _enrich(candidate, fetcher, target_sic=target_sic, refresh=refresh)
        except (PeerDiscoveryError, EdgarError) as exc:
            confirm_errors.append(str(exc))
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(confirm, candidate): candidate for candidate in shortlist}
        for future in as_completed(futures):
            result = future.result()
            if result is not None:
                confirmed.append(result)

    confirmed.sort(key=lambda item: (item.sic_tier, _days_between(item.ipo_date, anchor), item.cik))
    if not confirmed:
        return PeerDiscoveryResult(
            False,
            [],
            [item.__dict__ for item in excluded.values()],
            confirm_errors[:5] or ["No peer 424B4 could be confirmed through EDGAR."],
            [],
        )

    web_by_peer: dict[str, list[dict[str, str]]] = {}
    for candidate in confirmed:
        query = f"{candidate.company} IPO {candidate.ipo_date[:4]} {target.get('sicDescription') or ''}".strip()
        web_by_peer[candidate.peer_id] = list(searcher(query) or [])
        if web_by_peer[candidate.peer_id]:
            candidate.snippet = web_by_peer[candidate.peer_id][0].get("snippet", "")[:220]

    chosen = rank_candidates(confirmed, limit=max(limit, MIN_USABLE_PEERS), ranker=ranker)
    peers: list[Peer] = []
    peer_filings: list[Filing] = []
    for candidate in chosen:
        if candidate.filing is None:
            continue
        citations = _citations(candidate, web_by_peer.get(candidate.peer_id, []))
        if not citations or not citations[0].url:
            continue
        peers.append(
            Peer(
                id=candidate.peer_id,
                company=candidate.company,
                cik=candidate.cik,
                ipoDate=candidate.ipo_date,
                reason=_reason(candidate, target, anchor),
                citations=citations,
                decision="proposed",
            )
        )
        peer_filings.append(candidate.filing)

    warnings: list[str] = []
    if len(peers) < MIN_PEERS:
        warnings.append(
            f"Only {len(peers)} peers passed the as-of and document checks; "
            f"{MIN_PEERS} are preferred."
        )
    if confirm_errors:
        warnings.append(f"{len(confirm_errors)} candidate 424B4 filings could not be confirmed.")

    if persist is not None:
        persist("peers", peers)

    emit("peers_proposed", f"{len(peers)} peers proposed for review")
    return PeerDiscoveryResult(
        len(peers) >= MIN_USABLE_PEERS,
        peers,
        [item.__dict__ for item in excluded.values()],
        warnings,
        peer_filings,
    )


def select_method_hint(sic: Optional[str]) -> str:
    """Small helper for UI copy; the valuation module owns the real method selection."""
    digits = re.sub(r"\D", "", str(sic or ""))[:4]
    if not digits:
        return "unsupported"
    code = int(digits)
    if str(code) in SPAC_SICS or 6500 <= code <= 6599 or 2830 <= code <= 2839:
        return "unsupported"
    if 6000 <= code <= 6499:
        return "price_book"
    if 7370 <= code <= 7379 or 3670 <= code <= 3679:
        return "ev_revenue"
    if 2000 <= code <= 3999 or 5200 <= code <= 5999:
        return "ev_ebitda"
    return "unsupported"


__all__ = [
    "MAX_PEERS",
    "MIN_PEERS",
    "Candidate",
    "PeerDiscoveryError",
    "PeerDiscoveryResult",
    "discover_peers",
    "fetch_efts_424b4",
    "rank_candidates",
    "select_method_hint",
]
