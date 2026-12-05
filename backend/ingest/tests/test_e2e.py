import json
from types import SimpleNamespace

from backend.ingest import edgar
from backend.ingest import e2e
from backend.ingest.e2e import _latest_balance_date
from backend.ingest.tests.support import FakeFetcher, load_json, load_text
from backend.peers.discover import PeerDiscoveryResult
from backend.valuation.tests.helpers import metric
from shared.schemas import Citation, DiffItem, DiffVersion, Filing, Metric, Passage, Peer, Run, Source
from shared.validate_fixture import validate


TARGET_CIK = "0001579878"


def _fake_metric(name, value, unit, period, entity, passage):
    return Metric(
        id=f"met_{entity}_{name}".replace(" ", "_").lower(),
        entity=entity,
        name=name,
        value=value,
        unit=unit,
        period=period,
        source=Source(
            filingId=passage.filingId,
            passageId=passage.id,
            quote=passage.text[:80],
        ),
        verified=True,
        status="ok",
    )


def _fake_peer_filings():
    return [
        Filing(
            id=f"peer{i}-b4",
            cik=f"00000020{i:02d}",
            form="424B4",
            filedAt=f"2025-0{i}-01",
            url=f"https://example.com/peer{i}.htm",
        )
        for i in range(1, 4)
    ]


def _fake_peers(filings):
    return [
        Peer(
            id=f"peer_{filing.cik}",
            company=f"Peer {index}",
            cik=filing.cik,
            ipoDate=filing.filedAt,
            reason="Same SIC code and an earlier IPO.",
            citations=[Citation(title="Form 424B4", url=filing.url)],
            decision="proposed",
        )
        for index, filing in enumerate(filings, start=1)
    ]


def _fake_target_metrics(chunks, entity):
    b4_chunk = next(
        chunk for chunk in chunks if "$33.00" in chunk.text or chunk.filingId.endswith("037014")
    )
    other = next(chunk for chunk in chunks if chunk.filingId != b4_chunk.filingId)
    return [
        _fake_metric("ipo_price", 33.0, "USD_per_share", "IPO", entity, b4_chunk),
        _fake_metric("shares_outstanding_post_ipo", 152400000, "shares", "IPO", entity, b4_chunk),
        _fake_metric("cash_and_equivalents", 618.6, "USD_millions", "2025-03-31", entity, other),
        _fake_metric("total_debt", 330.526, "USD_millions", "2025-03-31", entity, other),
        _fake_metric("revenue", 412.6, "USD_millions", "FY2025", entity, other),
    ]


def _fake_peer_metrics(chunks, entity):
    chunk = chunks[0]
    return [
        _fake_metric("ipo_price", 20.0, "USD_per_share", "IPO", entity, chunk),
        _fake_metric("shares_outstanding_post_ipo", 100000000, "shares", "IPO", entity, chunk),
        _fake_metric("cash_and_equivalents", 50.0, "USD_millions", "2025-03-31", entity, chunk),
        _fake_metric("total_debt", 10.0, "USD_millions", "2025-03-31", entity, chunk),
        _fake_metric("revenue", 100.0, "USD_millions", "FY2025", entity, chunk),
    ]


def test_latest_balance_date_uses_the_newest_iso_period():
    metrics = [
        SimpleNamespace(period="2026-09-30"),
        SimpleNamespace(period="2024-12-31"),
        SimpleNamespace(period="FY2025"),
        SimpleNamespace(period="IPO"),
    ]
    assert _latest_balance_date(metrics) == "2026-09-30"


def test_latest_balance_date_is_none_without_an_iso_period():
    assert _latest_balance_date([SimpleNamespace(period="FY2025"), SimpleNamespace(period=None)]) is None


def test_normalize_sources_restores_the_exact_quote_span():
    text = "Revenue was $412.6\nmillion in FY2025."
    passage = Passage(
        id="p1",
        filingId="f1",
        section="Prospectus Summary",
        text=text,
        charStart=0,
        charEnd=len(text),
    )
    original = Metric(
        id="met_revenue",
        entity="Target",
        name="revenue",
        value=412.6,
        unit="USD_millions",
        period="FY2025",
        source=Source(filingId="f1", passageId="p1", quote="Revenue was $412.6 million in FY2025."),
        verified=True,
        status="ok",
    )
    [normalized] = e2e._normalize_sources([original], [passage])
    assert normalized.verified
    assert normalized.source.quote == "Revenue was $412.6\nmillion in FY2025."
    assert normalized.source.quote in passage.text


def test_untraceable_metric_is_kept_and_queued_for_review():
    text = "A passage with no matching value."
    passage = Passage(
        id="p1",
        filingId="f1",
        section="Prospectus Summary",
        text=text,
        charStart=0,
        charEnd=len(text),
    )
    original = Metric(
        id="met_revenue",
        entity="Target",
        name="revenue",
        value=412.6,
        unit="USD_millions",
        period="FY2025",
        source=Source(filingId="f1", passageId="missing", quote="not in the passage"),
        verified=True,
        status="ok",
    )
    [normalized] = e2e._normalize_sources([original], [passage])
    assert not normalized.verified
    assert normalized.status == "needs_review"
    assert normalized.source.quote in passage.text
    reviews = e2e._review_items("run_test", [normalized], [], [], {})
    assert [(item.kind, item.refId) for item in reviews] == [("metric", "met_revenue")]


def test_untraceable_diff_version_is_kept_and_queued_for_review():
    text = "A passage with no matching value."
    passage = Passage(
        id="p1",
        filingId="f1",
        section="Prospectus Summary",
        text=text,
        charStart=0,
        charEnd=len(text),
    )
    diff = DiffItem(
        id="diff_changed",
        metricName="revenue",
        kind="changed",
        note="revenue changed between filings",
        versions=[
            DiffVersion(
                filingId="f1",
                value=412.6,
                source=Source(filingId="f1", passageId="missing", quote="not in the passage"),
            )
        ],
    )
    [normalized] = e2e._normalize_diff_sources([diff], [passage])
    assert normalized.versions[0].source.quote in passage.text
    reviews = e2e._review_items("run_test", [], [], [normalized], {})
    assert [(item.kind, item.refId) for item in reviews] == [("diff", "diff_changed")]


def test_cli_run_reports_a_blocked_live_error(monkeypatch, capsys):
    def blocked(*args, **kwargs):
        raise e2e.LiveRunError("blocked for the test", code=2)

    monkeypatch.setattr(e2e, "_run_live", blocked)
    assert e2e.run("FIG", 5, None, False) == 2
    assert "blocked for the test" in capsys.readouterr().err


def test_cli_run_prints_a_report_and_returns_zero(monkeypatch, capsys):
    valuation = SimpleNamespace(method="ev_revenue", model_dump=lambda: {"method": "ev_revenue"})
    result = SimpleNamespace(
        target_company={
            "cik": TARGET_CIK,
            "name": "Figma, Inc.",
            "sic": "7372",
            "first_s1_date": "2025-07-01",
        },
        filings=[],
        passages=[],
        metrics=[],
        peers=[],
        valuation=valuation,
        diagnostics={},
        diff_items=[],
        review_items=[],
        peer_report=[],
        peer_warnings=[],
        excluded=[],
        ingest_warnings=[],
        elapsed=1.2,
    )
    monkeypatch.setattr(e2e, "_run_live", lambda *args, **kwargs: result)
    assert e2e.run("FIG", 5, None, False) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert report["target"]["company"] == "Figma, Inc."
    assert report["asOf"] == "2025-07-01"


def test_async_wrapper_uses_the_sync_builder(monkeypatch):
    import asyncio

    sentinel = object()
    calls = []

    def fake_builder(company, **kwargs):
        calls.append((company, kwargs))
        return sentinel

    monkeypatch.setattr(e2e, "build_run_bundle", fake_builder)
    result = asyncio.run(e2e.build_run_bundle_async("FIG", limit=3))
    assert result is sentinel
    assert calls == [("FIG", {"limit": 3})]


def test_share_quote_fallback_accepts_number_and_keyword_on_one_line():
    passage = SimpleNamespace(
        id="p1",
        filingId="f1",
        charStart=0,
        text="487,460,903 shares of Class A common stock outstanding after this offering.",
    )
    unverified = metric(
        "shares_outstanding_post_ipo",
        487460903,
        "shares",
        "IPO",
        verified=False,
        quote="not the right quote",
    )
    [fixed] = e2e._reattach_quotes([unverified], [passage])
    assert fixed.verified
    assert "487,460,903 shares" in fixed.source.quote


def test_share_quote_fallback_rejects_a_number_on_an_unrelated_line():
    passage = SimpleNamespace(
        id="p1",
        filingId="f1",
        charStart=0,
        text="487,460,903\nshares of Class A common stock outstanding after this offering.",
    )
    unverified = metric(
        "shares_outstanding_post_ipo",
        487460903,
        "shares",
        "IPO",
        verified=False,
        quote="not the right quote",
    )
    [fixed] = e2e._reattach_quotes([unverified], [passage])
    assert not fixed.verified


def test_table_debt_fallback_reads_a_verified_row():
    passage = SimpleNamespace(
        id="p1",
        filingId="f1",
        charStart=0,
        text="As of March 31, 2025\n(In thousands)\nTotal debt ..................\n— 330,526 —\n",
    )
    metric = e2e._table_debt_metric([passage], "Target", "2025-03-31")
    assert metric is not None
    assert metric.verified
    assert metric.value == 330526
    assert metric.unit == "USD_thousands"


def test_table_debt_fallback_handles_a_shifted_value_line():
    passage = SimpleNamespace(
        id="p1",
        filingId="f1",
        charStart=0,
        text="406,636 406,636 Total debt ..................\n\n— 330,526 — Total liabilities\n",
    )
    metric = e2e._table_debt_metric([passage], "Target", "2025-03-31")
    assert metric is not None
    assert metric.value == 330526
    assert "406,636" not in metric.source.quote


def test_table_debt_fallback_does_not_borrow_the_next_row():
    passage = SimpleNamespace(
        id="p1",
        filingId="f1",
        charStart=0,
        text="Total debt ..................\n\nTotal liabilities 999,999\n",
    )
    assert e2e._table_debt_metric([passage], "Target", "2025-03-31") is None


def test_target_latest_inputs_repairs_latest_cash_and_debt(monkeypatch):
    old_metrics = [
        metric("cash_and_equivalents", 487.0, "USD_millions", "2024-12-31"),
        metric("total_debt", 10.0, "USD_millions", "2024-12-31"),
        metric("cash_and_equivalents", 0.0, "USD_millions", "2025-03-31", verified=False),
    ]
    chunks = [
        SimpleNamespace(
            id="p1",
            charStart=0,
            text="Cash and cash equivalents of $618.6 million. Total debt $330.5 million.",
        )
    ]
    calls = []

    def fake_extract(selected, names, entity, client=None):
        calls.append(names)
        value = 618.6 if names[0] == "cash_and_equivalents" else 330.526
        return [metric(names[0], value, "USD_millions", "2025-03-31")]

    monkeypatch.setattr(e2e, "extract_metrics", fake_extract)
    repaired = e2e._target_latest_inputs(None, chunks, "Target", old_metrics)
    latest = {(m.name, m.period): m.value for m in repaired}
    assert calls == [["cash_and_equivalents"], ["total_debt"]]
    assert latest[("cash_and_equivalents", "2025-03-31")] == 618.6
    assert latest[("total_debt", "2025-03-31")] == 330.526


def test_build_run_bundle_includes_peer_sources_and_review_queue(monkeypatch, tmp_path):
    fake = FakeFetcher(
        json_map={
            edgar.TICKERS_URL: load_json("company_tickers.json"),
            edgar.SUBMISSIONS_URL.format(cik=TARGET_CIK): load_json("submissions_fig.json"),
        }
    )
    target_filings = edgar.list_filings(TARGET_CIK, fetcher=fake)
    fake.text_map = {
        filing.url: load_text("fig_424b4.html") if filing.form == "424B4" else load_text("fig_s1.html")
        for filing in target_filings
    }
    peer_filings = _fake_peer_filings()
    for index, filing in enumerate(peer_filings, start=1):
        fake.text_map[filing.url] = (
            "<html><body><h1>Prospectus Summary</h1>"
            f"<p>Peer {index} completed its initial public offering at $20.00 per share. "
            "Cash and cash equivalents were $50.0 million. Total debt was $10.0 million. "
            "Total revenue was $100.0 million.</p></body></html>"
        )

    peers = _fake_peers(peer_filings)

    def fake_discover(*args, **kwargs):
        return PeerDiscoveryResult(True, peers, [], [], peer_filings)

    def fake_extract(chunks, entity, *, client=None):
        if entity == "Figma, Inc.":
            return _fake_target_metrics(chunks, entity)
        return _fake_peer_metrics(chunks, entity)

    def fake_diff(chunks, names, entity):
        chunk = chunks[0]
        values = {filing.id: 400.0 + index for index, filing in enumerate(target_filings)}
        return [
            Metric(
                id=f"met_diff_{chunk.filingId}",
                entity=entity,
                name="revenue",
                value=values[chunk.filingId],
                unit="USD_millions",
                period="FY2024",
                source=Source(
                    filingId=chunk.filingId,
                    passageId=chunk.id,
                    quote=chunk.text[:80],
                ),
                verified=True,
                status="ok",
            )
        ]

    monkeypatch.setattr(e2e, "discover_peers", fake_discover)
    monkeypatch.setattr(e2e, "extract_peer_inputs", fake_extract)
    bundle = e2e.build_run_bundle(
        "FIG",
        run=Run(
            id="run_bundle_test",
            company="FIG",
            cik="",
            asOf="2025-07-01",
            mode="live",
            stage="created",
        ),
        limit=3,
        client=object(),
        fetcher=fake,
        searcher=lambda query: [],
        ranker=lambda candidates: [],
        diff_extractor=fake_diff,
        peer_notes={peers[0].id: "previous analyst decision"},
        root=tmp_path,
    )

    assert bundle.run.id == "run_bundle_test"
    assert bundle.run.company == "Figma, Inc."
    assert bundle.run.cik == TARGET_CIK
    assert bundle.run.asOf == "2025-07-01"
    assert bundle.run.mode == "live"
    assert bundle.run.stage == "review"
    assert {f"run_bundle_test_{filing.id}" for filing in peer_filings} <= {
        filing.id for filing in bundle.filings
    }
    passage_ids = {passage.id for passage in bundle.passages}
    assert all(metric.source.passageId in passage_ids for metric in bundle.metrics)
    assert all(
        metric.source.passageId in passage_ids
        for peer_multiple in bundle.valuation.peerMultiples
        for metric in peer_multiple.inputs
    )
    assert bundle.valuation.method == "ev_revenue"
    assert bundle.valuation.impliedPricePerShare is not None
    assert bundle.diffItems
    assert {item.refId for item in bundle.reviewItems if item.kind == "diff"} == {
        item.id for item in bundle.diffItems
    }
    assert {item.refId for item in bundle.reviewItems if item.kind == "peer"} == {
        f"run_bundle_test_{peer.id}" for peer in peers
    }
    assert any(
        item.reason.startswith("Previously rejected: previous analyst decision")
        for item in bundle.reviewItems
        if item.kind == "peer"
    )
    assert all(item.runId == bundle.run.id for item in bundle.reviewItems)
    path = tmp_path / "run_bundle.json"
    path.write_text(bundle.model_dump_json(), encoding="utf-8")
    assert validate(path) == []


def test_run_scoped_bundle_ids_do_not_overwrite_each_other_in_store():
    from backend.core.db import Store
    from backend.core.fixtures import load_bundle

    base = load_bundle()
    store = Store()
    bundles = []
    for run_id in ("run_one", "run_two"):
        run = base.run.model_copy(update={"id": run_id})
        bundle = e2e._scope_bundle(base.model_copy(update={"run": run}), run_id)
        run_payload = {"runId": run_id}
        store.save_filings(run_id, [{**row.model_dump(), **run_payload} for row in bundle.filings])
        store.save_passages(run_id, [{**row.model_dump(), **run_payload} for row in bundle.passages])
        store.save_peers(run_id, [{**row.model_dump(), **run_payload} for row in bundle.peers])
        store.save_metrics(run_id, [{**row.model_dump(), **run_payload} for row in bundle.metrics])
        store.save_diffs(run_id, [{**row.model_dump(), **run_payload} for row in bundle.diffItems])
        store.save_reviews(run_id, [{**row.model_dump(), **run_payload} for row in bundle.reviewItems])
        store.save_valuation(run_id, bundle.valuation.model_dump())
        bundles.append(bundle)

    first, second = bundles
    assert first.passages[0].id != second.passages[0].id
    assert store.get_passage(first.passages[0].id)["runId"] == "run_one"
    assert store.get_passage(second.passages[0].id)["runId"] == "run_two"
    assert len(store.list_peers("run_one")) == len(first.peers)
    assert len(store.list_peers("run_two")) == len(second.peers)
    assert len(store.list_metrics("run_one")) == len(first.metrics)
    assert len(store.list_metrics("run_two")) == len(second.metrics)
