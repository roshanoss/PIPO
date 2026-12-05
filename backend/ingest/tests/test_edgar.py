import pytest

from backend.ingest import edgar
from backend.ingest.tests.support import FakeFetcher, load_json

CIK = "0001579878"
SUBMISSIONS = edgar.SUBMISSIONS_URL.format(cik=CIK)
TICKERS = edgar.TICKERS_URL


def fetcher(submissions=None, extra_pages=None):
    maps = {
        TICKERS: load_json("company_tickers.json"),
        SUBMISSIONS: submissions or load_json("submissions_fig.json"),
    }
    maps.update(extra_pages or {})
    return FakeFetcher(json_map=maps)


def test_resolve_by_ticker():
    profile = edgar.resolve_company("FIG", fetcher=fetcher())
    assert profile.cik == CIK
    assert profile.ticker == "FIG"
    assert profile.sic == "7372"
    assert profile.sic_description == "Services-Prepackaged Software"
    assert profile.former_names == ("Figma Design, Inc.",)


def test_resolve_by_name_and_cik_and_full_title():
    assert edgar.resolve_company("Figma", fetcher=fetcher()).cik == CIK
    assert edgar.resolve_company("figma, inc.", fetcher=fetcher()).cik == CIK
    assert edgar.resolve_company("1579878", fetcher=fetcher()).cik == CIK


def test_unknown_company_raises():
    with pytest.raises(edgar.CompanyNotFound):
        edgar.resolve_company("Nonexistent Widgets LLC", fetcher=fetcher())


def test_ambiguous_exact_title_raises():
    tickers = {
        "0": {"cik_str": 111, "ticker": "AAA", "title": "Twin Systems, Inc."},
        "1": {"cik_str": 222, "ticker": "BBB", "title": "Twin Systems, Inc."},
    }
    fake = FakeFetcher(json_map={TICKERS: tickers, edgar.SUBMISSIONS_URL.format(cik="0000000111"): load_json("submissions_fig.json")})
    with pytest.raises(edgar.AmbiguousCompany):
        edgar.resolve_company("Twin Systems, Inc.", fetcher=fake)


def test_list_filings_is_ordered_and_has_archive_urls():
    filings = edgar.list_filings(CIK, fetcher=fetcher())
    assert [filing.form for filing in filings] == ["S-1", "S-1/A", "S-1/A", "424B4"]
    assert [filing.filedAt for filing in filings] == [
        "2025-07-01",
        "2025-07-21",
        "2025-07-28",
        "2025-07-31",
    ]
    assert filings[0].url == (
        "https://www.sec.gov/Archives/edgar/data/1579878/"
        "000162828025033742/figma-sx1.htm"
    )
    assert edgar.first_filing_date(filings) == "2025-07-01"


def test_list_filings_before_is_exclusive():
    filings = edgar.list_filings(CIK, forms=("S-1/A",), before="2025-07-28", fetcher=fetcher())
    assert [filing.filedAt for filing in filings] == ["2025-07-21"]


def test_older_submissions_pages_are_merged():
    submissions = load_json("submissions_fig.json")
    submissions["filings"]["files"] = [{"name": "CIK0001579878-submissions-001.json"}]
    submissions["filings"]["recent"]["accessionNumber"] = ["0001628280-25-033742"]
    submissions["filings"]["recent"]["filingDate"] = ["2025-07-01"]
    submissions["filings"]["recent"]["form"] = ["S-1"]
    submissions["filings"]["recent"]["primaryDocument"] = ["figma-sx1.htm"]
    page = {
        "accessionNumber": ["0001628280-24-000009"],
        "filingDate": ["2024-03-01"],
        "form": ["424B4"],
        "primaryDocument": ["old-424b4.htm"],
    }
    fake = fetcher(submissions=submissions, extra_pages={edgar.SUBMISSIONS_FILE_URL.format(name="CIK0001579878-submissions-001.json"): page})
    filings = edgar.list_filings(CIK, fetcher=fake)
    assert [filing.form for filing in filings] == ["424B4", "S-1"]
    assert filings[0].filedAt == "2024-03-01"


def test_public_ingest_filings_seam_lists_target_forms():
    from backend.ingest import ingest_filings

    filings = ingest_filings(CIK, fetcher=fetcher())
    assert [filing.form for filing in filings] == ["S-1", "S-1/A", "S-1/A", "424B4"]


def test_filing_by_accession_returns_exact_row():
    filing = edgar.filing_by_accession(CIK, "0001628280-25-037014", fetcher=fetcher())
    assert filing is not None
    assert filing.form == "424B4"
    assert filing.url.endswith("/000162828025037014/figma424b4.htm")
    assert edgar.filing_by_accession(CIK, "missing", fetcher=fetcher()) is None


def test_build_filing_rejects_unsupported_forms():
    row = {
        "form": "8-K",
        "accessionNumber": "0001628280-25-000001",
        "filingDate": "2025-01-01",
        "primaryDocument": "x.htm",
    }
    assert edgar.build_filing(CIK, row) is None


def test_shift_months_clamps_day():
    assert edgar.shift_months("2025-07-01", -24) == "2023-07-01"
    assert edgar.shift_months("2024-03-31", -1) == "2024-02-29"
    assert edgar.day_before("2025-07-01") == "2025-06-30"
