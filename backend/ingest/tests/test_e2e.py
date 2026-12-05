from types import SimpleNamespace

from backend.ingest import e2e
from backend.ingest.e2e import _latest_balance_date
from backend.valuation.tests.helpers import metric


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
