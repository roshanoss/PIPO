"""SEC EDGAR: resolve a ticker/name/CIK, list filings and locate primary documents.

Only public endpoints are used. A descriptive User-Agent is required by the SEC and is
read from ``SEC_USER_AGENT`` with a conservative development fallback.
"""

from __future__ import annotations

import calendar
import difflib
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional, Sequence

from shared.schemas import Filing

from ._http import EdgarError, HttpFetcher

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SUBMISSIONS_FILE_URL = "https://data.sec.gov/submissions/{name}"
ARCHIVE_URL = (
    "https://www.sec.gov/Archives/edgar/data/{cik_int}/{accession}/{document}"
)

REGISTRATION_FORMS: tuple[str, ...] = ("S-1", "S-1/A")
TARGET_FORMS: tuple[str, ...] = ("S-1", "S-1/A", "424B4")
SUPPORTED_FORMS: frozenset[str] = frozenset({"S-1", "S-1/A", "424B4", "10-K", "10-Q"})


class CompanyNotFound(EdgarError):
    """No company matched the query."""


class AmbiguousCompany(CompanyNotFound):
    """Several companies matched; the caller must choose."""


class NoFilings(EdgarError):
    """The company has no usable filing of the requested form."""


@dataclass(frozen=True)
class CompanyProfile:
    cik: str
    name: str
    ticker: Optional[str] = None
    sic: Optional[str] = None
    sic_description: Optional[str] = None
    fiscal_year_end: Optional[str] = None
    state_of_incorporation: Optional[str] = None
    former_names: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "cik": self.cik,
            "name": self.name,
            "ticker": self.ticker,
            "sic": self.sic,
            "sicDescription": self.sic_description,
            "fiscalYearEnd": self.fiscal_year_end,
            "stateOfIncorporation": self.state_of_incorporation,
            "formerNames": list(self.former_names),
        }


def normalize_cik(value: str | int) -> str:
    digits = re.sub(r"\D", "", str(value))
    if not digits:
        raise CompanyNotFound(f"{value!r} is not a CIK")
    return digits.zfill(10)


def _normalize_title(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip()).casefold()


def _rows_from_block(block: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(block, dict):
        return []
    forms = block.get("form")
    if not isinstance(forms, list):
        return []
    length = len(forms)
    rows: list[dict[str, Any]] = []
    for index in range(length):
        row: dict[str, Any] = {}
        for key, column in block.items():
            if isinstance(column, list) and index < len(column):
                row[key] = column[index]
        if row.get("form"):
            rows.append(row)
    return rows


def fetch_submissions(
    cik: str | int, *, fetcher: Optional[HttpFetcher] = None, refresh: bool = False
) -> dict[str, Any]:
    fetcher = fetcher or HttpFetcher()
    return fetcher.get_json(SUBMISSIONS_URL.format(cik=normalize_cik(cik)), refresh=refresh)


def all_filing_rows(
    submissions: dict[str, Any],
    *,
    fetcher: Optional[HttpFetcher] = None,
    refresh: bool = False,
) -> list[dict[str, Any]]:
    """Recent filings plus every older submissions page, deduplicated by accession."""
    fetcher = fetcher or HttpFetcher()
    filings = submissions.get("filings") or {}
    rows = _rows_from_block(filings.get("recent") or {})
    for extra in filings.get("files") or []:
        name = extra.get("name") if isinstance(extra, dict) else None
        if not name:
            continue
        block = fetcher.get_json(SUBMISSIONS_FILE_URL.format(name=name), refresh=refresh)
        rows.extend(_rows_from_block(block))
    unique: dict[str, dict[str, Any]] = {}
    for row in rows:
        accession = row.get("accessionNumber")
        if accession:
            unique.setdefault(accession, row)
    return list(unique.values())


def fetch_profile(
    cik: str | int, *, fetcher: Optional[HttpFetcher] = None, refresh: bool = False
) -> CompanyProfile:
    fetcher = fetcher or HttpFetcher()
    submissions = fetch_submissions(cik, fetcher=fetcher, refresh=refresh)
    former = [
        item.get("formerName", "")
        for item in (submissions.get("formerNames") or [])
        if isinstance(item, dict) and item.get("formerName")
    ]
    tickers = submissions.get("tickers") or []
    return CompanyProfile(
        cik=normalize_cik(submissions.get("cik") or cik),
        name=submissions.get("name") or "",
        ticker=str(tickers[0]) if tickers else None,
        sic=str(submissions["sic"]) if submissions.get("sic") else None,
        sic_description=submissions.get("sicDescription"),
        fiscal_year_end=submissions.get("fiscalYearEnd"),
        state_of_incorporation=submissions.get("stateOfIncorporation"),
        former_names=tuple(former),
    )


def _ticker_index(fetcher: HttpFetcher) -> dict[str, dict[str, Any]]:
    payload = fetcher.get_json(TICKERS_URL)
    index: dict[str, dict[str, Any]] = {}
    for item in (payload or {}).values():
        ticker = str(item.get("ticker") or "").upper()
        if ticker:
            index[ticker] = item
    return index


def _resolve_fuzzy(query: str, index: dict[str, dict[str, Any]]) -> str:
    needle = _normalize_title(query)
    if not needle:
        raise CompanyNotFound("empty company query")

    exact = [item for item in index.values() if _normalize_title(item.get("title", "")) == needle]
    exact_ciks = {normalize_cik(item["cik_str"]) for item in exact}
    if len(exact_ciks) == 1:
        return normalize_cik(exact[0]["cik_str"])
    if len(exact_ciks) > 1:
        names = ", ".join(sorted({str(item.get("title") or "") for item in exact}))
        raise AmbiguousCompany(
            f"{query!r} matches several companies: {names}. Use a ticker or CIK."
        )

    scored: list[tuple[float, str, str]] = []
    for item in index.values():
        title = str(item.get("title") or "")
        normalized = _normalize_title(title)
        score = difflib.SequenceMatcher(None, needle, normalized).ratio()
        if needle in normalized:
            score = max(score, 0.92)
        if normalized in needle and len(normalized) > 3:
            score = max(score, 0.88)
        scored.append((score, title, normalize_cik(item["cik_str"])))

    if not scored:
        raise CompanyNotFound(f"no company matched {query!r}")
    scored.sort(key=lambda item: (-item[0], item[1].casefold(), item[2]))
    best_score, best_title, best_cik = scored[0]
    if best_score < 0.72:
        suggestions = ", ".join(title for _, title, _ in scored[:5])
        raise CompanyNotFound(f"no company matched {query!r}. Closest: {suggestions}")

    near = [
        (title, cik)
        for score, title, cik in scored[1:6]
        if score >= best_score - 0.02 and cik != best_cik
    ]
    if near:
        names = ", ".join([best_title] + [title for title, _ in near])
        raise AmbiguousCompany(
            f"{query!r} matches several companies: {names}. Use a ticker or CIK."
        )
    return best_cik


def resolve_company(
    query: str | int, *, fetcher: Optional[HttpFetcher] = None, refresh: bool = False
) -> CompanyProfile:
    """Resolve a ticker, company name or CIK to a profile from the submissions API."""
    fetcher = fetcher or HttpFetcher()
    raw = str(query).strip()
    if not raw:
        raise CompanyNotFound("empty company query")

    if re.fullmatch(r"\d{1,10}", raw):
        return fetch_profile(normalize_cik(raw), fetcher=fetcher, refresh=refresh)

    index = _ticker_index(fetcher)
    ticker = raw.upper()
    if ticker in index:
        return fetch_profile(index[ticker]["cik_str"], fetcher=fetcher, refresh=refresh)

    cik = _resolve_fuzzy(raw, index)
    return fetch_profile(cik, fetcher=fetcher, refresh=refresh)


def _archive_url(cik: str, accession: str, document: str) -> str:
    return ARCHIVE_URL.format(
        cik_int=int(normalize_cik(cik)),
        accession=accession.replace("-", ""),
        document=document,
    )


def build_filing(cik: str | int, row: dict[str, Any]) -> Optional[Filing]:
    form = row.get("form")
    accession = row.get("accessionNumber")
    filed_at = row.get("filingDate")
    document = row.get("primaryDocument")
    if form not in SUPPORTED_FORMS or not accession or not filed_at or not document:
        return None
    normalized_cik = normalize_cik(cik)
    return Filing(
        id=str(accession),
        cik=normalized_cik,
        form=form,  # type: ignore[arg-type]
        filedAt=str(filed_at),
        url=_archive_url(normalized_cik, str(accession), str(document)),
    )


def list_filings(
    cik: str | int,
    *,
    forms: Sequence[str] = TARGET_FORMS,
    before: Optional[str] = None,
    fetcher: Optional[HttpFetcher] = None,
    refresh: bool = False,
) -> list[Filing]:
    """List requested forms, oldest first. ``before`` is an exclusive ISO-date bound."""
    fetcher = fetcher or HttpFetcher()
    submissions = fetch_submissions(cik, fetcher=fetcher, refresh=refresh)
    wanted = set(forms)
    filings: list[Filing] = []
    for row in all_filing_rows(submissions, fetcher=fetcher, refresh=refresh):
        if row.get("form") not in wanted:
            continue
        filed_at = str(row.get("filingDate") or "")
        if before is not None and filed_at >= before:
            continue
        filing = build_filing(cik, row)
        if filing is not None:
            filings.append(filing)
    filings.sort(key=lambda filing: (filing.filedAt, filing.id))
    return filings


def filing_by_accession(
    cik: str | int,
    accession: str,
    *,
    fetcher: Optional[HttpFetcher] = None,
    refresh: bool = False,
) -> Optional[Filing]:
    """Find the exact filing named by an EFTS/accession number."""
    fetcher = fetcher or HttpFetcher()
    submissions = fetch_submissions(cik, fetcher=fetcher, refresh=refresh)
    for row in all_filing_rows(submissions, fetcher=fetcher, refresh=refresh):
        if row.get("accessionNumber") == accession:
            return build_filing(cik, row)
    return None


def first_filing_date(filings: Iterable[Filing], form: str = "S-1") -> Optional[str]:
    dates = [filing.filedAt for filing in filings if filing.form == form]
    return min(dates) if dates else None


def shift_months(value: str, months: int) -> str:
    """Shift an ISO date by whole months, clamping the day to the target month."""
    parsed = datetime.strptime(value, "%Y-%m-%d").date()
    month_index = parsed.month - 1 + months
    year = parsed.year + month_index // 12
    month = month_index % 12 + 1
    day = min(parsed.day, calendar.monthrange(year, month)[1])
    return date(year, month, day).isoformat()


def day_before(value: str) -> str:
    return (datetime.strptime(value, "%Y-%m-%d").date() - timedelta(days=1)).isoformat()


__all__ = [
    "AmbiguousCompany",
    "CompanyNotFound",
    "CompanyProfile",
    "EdgarError",
    "NoFilings",
    "REGISTRATION_FORMS",
    "SUPPORTED_FORMS",
    "TARGET_FORMS",
    "all_filing_rows",
    "build_filing",
    "day_before",
    "fetch_profile",
    "fetch_submissions",
    "filing_by_accession",
    "first_filing_date",
    "list_filings",
    "normalize_cik",
    "resolve_company",
    "shift_months",
]
