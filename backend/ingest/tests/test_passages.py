from pathlib import Path

import pytest

from backend.ingest import edgar, passages
from backend.ingest.normalize import find_quote, normalize_ws
from backend.ingest.tests.support import BoomFetcher, FakeFetcher, load_json, load_text
from shared.schemas import Filing

CIK = "0001579878"
S1 = Filing(
    id="0001628280-25-033742",
    cik=CIK,
    form="S-1",
    filedAt="2025-07-01",
    url="https://www.sec.gov/Archives/edgar/data/1579878/000162828025033742/figma-sx1.htm",
)
B4 = Filing(
    id="0001628280-25-037014",
    cik=CIK,
    form="424B4",
    filedAt="2025-07-31",
    url="https://www.sec.gov/Archives/edgar/data/1579878/000162828025037014/figma424b4.htm",
)


def fake_client():
    return FakeFetcher(
        json_map={
            edgar.TICKERS_URL: load_json("company_tickers.json"),
            edgar.SUBMISSIONS_URL.format(cik=CIK): load_json("submissions_fig.json"),
        },
        text_map={
            S1.url: load_text("fig_s1.html"),
            B4.url: load_text("fig_424b4.html"),
        },
    )


def test_canonical_text_keeps_content_and_drops_hidden_text():
    canonical, spans = passages.canonicalize_html(load_text("fig_s1.html"))
    assert "Prospectus Summary" in canonical
    assert "Our total revenue was $412.6 million" in canonical
    assert "DO NOT EXTRACT THIS" not in canonical
    assert "hidden boilerplate" not in canonical
    assert spans and all(span.end is not None for span in spans)
    assert all(0 <= span.start <= span.end <= len(canonical) for span in spans)
    assert any(span.name == "Prospectus Summary" for span in spans)
    assert any(span.name == "The Offering" for span in spans)


def test_section_span_owns_the_right_text():
    canonical, spans = passages.canonicalize_html(load_text("fig_s1.html"))
    revenue_span = next(
        span for span in spans if "total revenue was $412.6 million" in canonical[span.start : span.end]
    )
    assert revenue_span.name == "Prospectus Summary"
    assert "net loss of $58.3 million" in canonical[revenue_span.start : revenue_span.end]


def test_chunks_are_exact_slices_and_keep_section_names():
    canonical, spans = passages.canonicalize_html(load_text("fig_s1.html"))
    chunks = passages.chunk_spans(canonical, spans, S1.id)
    assert len(chunks) > 3
    for chunk in chunks:
        assert chunk.text == canonical[chunk.charStart : chunk.charEnd]
        assert chunk.charEnd - chunk.charStart == len(chunk.text)
        assert chunk.id.startswith(f"{S1.id}-p")
        assert len(chunk.text) <= passages.CHUNK_CHARS
    assert any(chunk.section == "Prospectus Summary" for chunk in chunks)
    assert any(chunk.section == "The Offering" for chunk in chunks)
    # Section spans must not duplicate the rest of the document; only chunk overlap is allowed.
    assert sum(len(chunk.text) for chunk in chunks) <= len(canonical) + passages.CHUNK_OVERLAP * len(chunks)
    assert len(chunks) < 20


def test_chunks_are_identical_on_rerun():
    first = passages.chunk_spans(
        *passages.canonicalize_html(load_text("fig_s1.html")), S1.id
    )
    second = passages.chunk_spans(
        *passages.canonicalize_html(load_text("fig_s1.html")), S1.id
    )
    assert [(c.id, c.text, c.section, c.charStart) for c in first] == [
        (c.id, c.text, c.section, c.charStart) for c in second
    ]


def test_ingest_filing_reuses_disk_cache(tmp_path):
    first = passages.ingest_filing(S1, fetcher=fake_client(), root=tmp_path)
    second = passages.ingest_filing(S1, fetcher=BoomFetcher(), root=tmp_path)
    assert first == second
    canonical = passages.load_canonical(S1, root=tmp_path)
    assert canonical is not None and canonical[first[0].charStart : first[0].charEnd] == first[0].text
    loaded = passages.get_passage(first[0].id, root=tmp_path)
    assert loaded == first[0]


def test_corrupted_cache_text_is_rejected(tmp_path):
    filings = passages.ingest_filing(S1, fetcher=fake_client(), root=tmp_path)
    manifest_path = tmp_path / "docs" / CIK / S1.id / "passages.json"
    manifest = pytest.importorskip("json").loads(manifest_path.read_text(encoding="utf-8"))
    original = manifest["passages"][0]["text"]
    manifest["passages"][0]["text"] = ("X" if original[0] != "X" else "Y") + original[1:]
    manifest_path.write_text(pytest.importorskip("json").dumps(manifest), encoding="utf-8")
    assert passages.load_filing(S1, root=tmp_path) is None
    assert passages.get_passage(filings[0].id, root=tmp_path) is None


def test_424b4_contains_the_real_ipo_price(tmp_path):
    chunks = passages.ingest_filing(B4, fetcher=fake_client(), root=tmp_path)
    assert any("$33.00" in chunk.text for chunk in chunks)


def test_ingest_company_builds_all_filings_and_persists(tmp_path):
    submissions = load_json("submissions_fig.json")
    fake = FakeFetcher(json_map={edgar.TICKERS_URL: load_json("company_tickers.json"), edgar.SUBMISSIONS_URL.format(cik=CIK): submissions})
    filings = edgar.list_filings(CIK, fetcher=fake)
    fake.text_map = {
        filing.url: (load_text("fig_424b4.html") if filing.form == "424B4" else load_text("fig_s1.html"))
        for filing in filings
    }
    persisted: list[tuple[str, int]] = []
    result = passages.ingest_company(
        "FIG",
        fetcher=fake,
        root=tmp_path,
        persist=lambda kind, records: persisted.append((kind, len(records))),
    )
    assert result.ok
    assert isinstance(result, tuple)
    assert result[0] == result.filings and result[1] == result.passages
    assert [filing.form for filing in result.filings] == ["S-1", "S-1/A", "S-1/A", "424B4"]
    assert result.company["first_s1_date"] == "2025-07-01"
    assert result.company["sic"] == "7372"
    assert len(result.passages) > 10
    assert persisted == [("filings", 4), ("passages", len(result.passages))]
    for filing in result.filings:
        canonical = passages.load_canonical(filing, root=tmp_path)
        assert canonical is not None
        for passage in [p for p in result.passages if p.filingId == filing.id][:2]:
            assert passage.text == canonical[passage.charStart : passage.charEnd]


def test_ingest_company_unknown_returns_reason(tmp_path):
    result = passages.ingest_company("Nonexistent Widgets LLC", fetcher=fake_client(), root=tmp_path)
    assert not result.ok
    assert result.reason and "matched" in result.reason


def test_cover_and_summary_selection_respects_budget():
    canonical, spans = passages.canonicalize_html(load_text("fig_s1.html"))
    chunks = passages.chunk_spans(canonical, spans, S1.id)
    chosen = passages.cover_and_summary_passages(chunks, max_chars=3000)
    assert chosen
    assert sum(len(chunk.text) for chunk in chosen) <= 3000
    assert all(chunk in chunks for chunk in chosen)
    assert any(chunk.section == "Prospectus Summary" for chunk in chosen)


def test_find_quote_returns_original_offsets():
    canonical, spans = passages.canonicalize_html(load_text("fig_s1.html"))
    chunks = passages.chunk_spans(canonical, spans, S1.id)
    chunk = next(c for c in chunks if "net loss of $58.3 million" in c.text)
    location = find_quote(chunk.text, "net loss of\n$58.3 million")
    assert location is not None
    start, end = location
    assert normalize_ws(chunk.text[start:end]) == "net loss of $58.3 million"
