"""PIPO ingest: SEC EDGAR resolution, filing downloads and stable passages.

The shared contracts live in <repo>/shared/schemas.py. Make the repo root importable so
`from shared.schemas import ...` works whether we run from backend/ or the repo root.
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ._http import HttpError, HttpFetcher, HttpStats  # noqa: E402,F401
from .edgar import (  # noqa: E402,F401
    AmbiguousCompany,
    CompanyNotFound,
    CompanyProfile,
    EdgarError,
    NoFilings,
    all_filing_rows,
    fetch_profile,
    fetch_submissions,
    filing_by_accession,
    list_filings,
    resolve_company,
)
from .passages import (  # noqa: E402,F401
    IngestResult,
    cover_and_summary_passages,
    get_passage,
    ingest_company,
    ingest_filing,
    ingest_filings,
)

__all__ = [
    "AmbiguousCompany",
    "CompanyNotFound",
    "CompanyProfile",
    "EdgarError",
    "HttpError",
    "HttpFetcher",
    "HttpStats",
    "IngestResult",
    "NoFilings",
    "all_filing_rows",
    "cover_and_summary_passages",
    "fetch_profile",
    "fetch_submissions",
    "filing_by_accession",
    "get_passage",
    "ingest_company",
    "ingest_filing",
    "ingest_filings",
    "list_filings",
    "resolve_company",
]
