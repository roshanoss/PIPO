from urllib.parse import parse_qs, urlsplit

import pytest

from backend.peers import discover
from backend.peers.discover import (
    PeerDiscoveryError,
    PeerDiscoveryResult,
    discover_peers,
    fetch_efts_424b4,
)

TARGET = {
    "cik": "0001579878",
    "company": "Figma, Inc.",
    "sic": "7372",
    "sicDescription": "Services-Packaged Software",
    "first_s1_date": "2025-07-01",
}


def row(cik, company, ticker, sic, date, adsh):
    if ticker:
        display = f"{company}  ({ticker})  (CIK {cik})"
    else:
        display = f"{company}  (CIK {cik})"
    return {
        "_source": {
            "ciks": [cik],
            "sics": [sic],
            "display_names": [display],
            "file_date": date,
            "adsh": adsh,
            "form": "424B4",
        }
    }


def submissions(cik, company, sic, ticker, date, adsh):
    return {
        "cik": cik,
        "name": company,
        "sic": sic,
        "tickers": [ticker] if ticker else [],
        "filings": {
            "recent": {
                "accessionNumber": [adsh],
                "filingDate": [date],
                "form": ["424B4"],
                "primaryDocument": ["doc.htm"],
            }
        },
    }


def data(*, only=None):
    rows = [
        row("0000001001", "Cobaltline Software, Inc.", "CBL", "7372", "2025-03-01", "0000001001-25-000001"),
        row("0000001002", "Driftwood Analytics, Inc.", "DRFT", "7372", "2025-05-01", "0000001002-25-000001"),
        row("0000001003", "Lumen Grid Systems, Inc.", "LGSD", "7373", "2025-06-01", "0000001003-25-000001"),
        row("0000001004", "Northstar Commerce, Inc.", "NSTR", "7372", "2024-12-01", "0000001004-25-000001"),
        row("0000001005", "Pinecrest Tools, Inc.", "PNCT", "7372", "2024-06-01", "0000001005-25-000001"),
        row("0000001006", "Blank Check Acquisition Corp.", "BKA", "6770", "2025-04-01", "0000001006-25-000001"),
        row("0000001007", "Apex Design Labs, Inc.", "APEX", "7372", "2025-08-01", "0000001007-25-000001"),
        row("0000001008", "Old Web Systems, Inc.", "OLDW", "7372", "2023-01-01", "0000001008-25-000001"),
        row("0000001009", "NoTicker Systems, Inc.", None, "7372", "2025-02-01", "0000001009-25-000001"),
        row(TARGET["cik"], "Figma, Inc.", "FIG", "7372", "2025-06-01", "0001579878-25-000001"),
    ]
    if only is not None:
        rows = [item for item in rows if item["_source"]["ciks"][0] in only]
    profiles = {
        item["_source"]["ciks"][0]: submissions(
            item["_source"]["ciks"][0],
            item["_source"]["display_names"][0].split("  (")[0],
            item["_source"]["sics"][0],
            (item["_source"]["display_names"][0].split("(")[1].split(")")[0] if "(" in item["_source"]["display_names"][0] else None),
            item["_source"]["file_date"],
            item["_source"]["adsh"],
        )
        for item in rows
        if item["_source"]["ciks"][0] != "0000001009"
    }
    return rows, profiles


class PeerFetcher:
    def __init__(self, rows, profiles):
        self.rows = rows
        self.profiles = profiles
        self.calls: list[str] = []

    def get_json(self, url, refresh=False):
        self.calls.append(url)
        if "efts.sec.gov" in url:
            query = parse_qs(urlsplit(url).query)
            start = int(query.get("from", ["0"])[0])
            size = int(query.get("size", ["100"])[0])
            page = self.rows[start : start + size]
            return {"hits": {"total": {"value": len(self.rows)}, "hits": page}}
        if "submissions/CIK" in url:
            cik = url.rsplit("CIK", 1)[1].split(".")[0]
            return self.profiles[cik]
        raise AssertionError(f"unexpected URL {url}")


def searcher(query):
    return [
        {
            "title": f"Ipo review for {query}",
            "url": "https://example.com/peer-review",
            "snippet": "Vertical SaaS design and collaboration software.",
        }
    ]


def reverse_ranker(candidates):
    return [{"id": item["id"], "reason": "recent SIC match"} for item in reversed(list(candidates))]


def run(rows=None, profiles=None, **kwargs):
    rows, profiles = data() if rows is None else (rows, profiles)
    fake = PeerFetcher(rows, profiles or {})
    kwargs.setdefault("searcher", searcher)
    kwargs.setdefault("ranker", lambda candidates: [])
    return discover_peers(TARGET, fetcher=fake, **kwargs), fake


def test_peer_result_is_a_peer_list_with_named_diagnostics():
    from shared.schemas import Peer

    peer = Peer(
        id="peer_1",
        company="Peer",
        cik="0000000001",
        ipoDate="2025-01-01",
        reason="comparable",
        citations=[],
        decision="proposed",
    )
    result = PeerDiscoveryResult(True, [peer], [], ["warning"], [])
    assert list(result) == [peer]
    assert result[0] is peer
    assert result["peers"] == [peer]
    assert result["ok"] is True
    assert result.get("warnings") == ["warning"]


def test_discovers_as_of_valid_peers_with_citations():
    result, _ = run()
    assert result["ok"] is True
    assert len(result["peers"]) == 5
    assert len(result["filings"]) == 5
    assert result["warnings"] == []
    for peer in result["peers"]:
        assert peer.decision == "proposed"
        assert "2023-07-01" <= peer.ipoDate < "2025-07-01"
        assert peer.cik not in {"0000001006", "0000001007", "0000001008", "0000001009"}
        assert peer.citations[0].url.startswith("https://www.sec.gov/Archives/edgar/data/")
        assert any(citation.url == "https://example.com/peer-review" for citation in peer.citations)


def test_seed_target_is_never_a_peer():
    result, _ = run()
    assert all(peer.cik != TARGET["cik"] for peer in result["peers"])


def test_target_cik_is_excluded_from_any_position_in_a_multi_cik_row():
    rows, profiles = data()
    multi = row("0000001010", "Multi Cik Co", "MCIK", "7372", "2025-02-01", "0000001010-25-000001")
    multi["_source"]["ciks"] = ["0000001010", TARGET["cik"]]
    profiles["0000001010"] = submissions(
        "0000001010", "Multi Cik Co", "7372", "MCIK", "2025-02-01", "0000001010-25-000001"
    )
    result, _ = run(rows=rows + [multi], profiles=profiles)
    assert all(peer.cik != "0000001010" for peer in result["peers"])


def test_exclusions_are_counted_with_reasons():
    result, _ = run()
    counts = {item["reason"]: item["count"] for item in result["excluded"]}
    assert counts["spac"] == 1
    assert counts["after_target_s1"] == 1
    assert counts["outside_window"] == 1
    assert counts["no_ticker"] == 1


def test_ranking_order_is_respected():
    result, _ = run(ranker=reverse_ranker)
    assert [peer.cik for peer in result["peers"]] == [
        "0000001003",
        "0000001005",
        "0000001004",
        "0000001001",
        "0000001002",
    ]


def test_deterministic_order_without_ranker_is_stable():
    first, _ = run(ranker=lambda candidates: [])
    second, _ = run(ranker=lambda candidates: [])
    assert [peer.id for peer in first["peers"]] == [peer.id for peer in second["peers"]]
    assert [peer.cik for peer in first["peers"]] == [
        "0000001002",
        "0000001001",
        "0000001004",
        "0000001005",
        "0000001003",
    ]


def test_ranker_failure_falls_back_to_deterministic_order():
    def broken(candidates):
        raise RuntimeError("model unavailable")

    result, _ = run(ranker=broken)
    assert result["ok"] is True
    assert [peer.cik for peer in result["peers"]] == [
        "0000001002",
        "0000001001",
        "0000001004",
        "0000001005",
        "0000001003",
    ]


def test_ranker_reason_is_used_when_web_search_is_empty():
    result, _ = run(searcher=lambda query: [], ranker=lambda candidates: [
        {"id": item["id"], "reason": "recent SIC match"} for item in candidates
    ])
    assert all("recent SIC match" in peer.reason for peer in result["peers"])


def test_sic_sibling_is_kept_with_a_different_sic():
    result, _ = run()
    sibling = next(peer for peer in result["peers"] if peer.cik == "0000001003")
    assert "SIC 7373 match" in sibling.reason
    assert "months before" in sibling.reason


def test_profile_sic_mismatch_is_removed_after_confirmation():
    rows, profiles = data()
    profiles["0000001001"] = submissions(
        "0000001001", "Cobaltline Software, Inc.", "3674", "CBL", "2025-03-01", "0000001001-25-000001"
    )
    result, _ = run(rows=rows, profiles=profiles)
    assert all(peer.cik != "0000001001" for peer in result["peers"])
    assert any("could not be confirmed" in warning for warning in result["warnings"])


def test_too_few_peers_is_not_ok():
    rows, profiles = data(only={"0000001001", "0000001002"})
    result, _ = run(rows=rows, profiles=profiles)
    assert result["ok"] is False
    assert len(result["peers"]) == 2
    assert any("Only 2 peers" in warning for warning in result["warnings"])


def test_missing_sic_raises():
    with pytest.raises(PeerDiscoveryError):
        discover_peers({"cik": "1", "first_s1_date": "2025-07-01"}, fetcher=PeerFetcher([], {}))


def test_empty_search_returns_a_plain_warning():
    fake = PeerFetcher([], {})
    result = discover_peers(TARGET, fetcher=fake, searcher=searcher, ranker=lambda candidates: [])
    assert result["ok"] is False
    assert result["peers"] == []
    assert "no 424B4 filings" in result["warnings"][0]


def test_efts_pagination_collects_every_page():
    rows, _ = data(only={"0000001001", "0000001002", "0000001003"})

    class PagedFetcher:
        def __init__(self):
            self.pages = {0: rows[:2], 2: rows[2:]}

        def get_json(self, url, refresh=False):
            query = parse_qs(urlsplit(url).query)
            start = int(query["from"][0])
            page = self.pages.get(start, [])
            return {"hits": {"total": {"value": len(rows)}, "hits": page}}

    found = fetch_efts_424b4("2023-07-01", "2025-06-30", fetcher=PagedFetcher())
    assert len(found) == 3


def test_method_hint_matches_the_math_table():
    assert discover.select_method_hint("7372") == "ev_revenue"
    assert discover.select_method_hint("5961") == "ev_ebitda"
    assert discover.select_method_hint("6022") == "price_book"
    assert discover.select_method_hint("6770") == "unsupported"
    assert discover.select_method_hint(None) == "unsupported"
