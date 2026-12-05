import json
from types import SimpleNamespace

import pytest

from agents.extract import (
    RESPONSE_SCHEMA, batch_passages, extract_metrics, extract_peer_inputs, has_api_key, order_passages,
)
from shared.schemas import Passage


class FakeModels:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def response(rows, finish_reason="STOP", text=None):
    body = text if text is not None else json.dumps({"metrics": rows})
    return SimpleNamespace(text=body, candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name=finish_reason))])


def fake_client(*batches_of_rows, finish_reason="STOP", text=None):
    models = FakeModels([response(rows, finish_reason, text) for rows in batches_of_rows])
    return SimpleNamespace(models=models), models


def row(name, value, unit, quote, passage_id, period="FY2025"):
    return {"name": name, "value": value, "unit": unit, "period": period, "quote": quote, "passageId": passage_id}


def test_real_quotes_verify_and_fake_ones_need_review(bundle):
    s1 = [p for p in bundle.passages if p.filingId == "fil_s1"]
    client, _ = fake_client([
        row("revenue", 412.6, "USD_millions", "our total revenue was $412.6 million", "psg_s1_summary"),
        row("price_range_low", 22.0, "USD_per_share", "between $22.00 and $25.00 per share", "psg_s1_offering", "IPO"),
        row("net_loss", 99.9, "USD_millions", "net loss of $99.9 million", "psg_s1_summary"),  # hallucinated
    ])
    metrics = {m.name: m for m in extract_metrics(s1, ["revenue", "price_range_low", "net_loss"], "Northwind", client=client)}
    assert metrics["revenue"].verified and metrics["revenue"].status == "ok"
    assert metrics["revenue"].source.filingId == "fil_s1"
    assert metrics["price_range_low"].verified
    assert not metrics["net_loss"].verified and metrics["net_loss"].status == "needs_review"


def test_unknown_passage_needs_review(bundle):
    client, _ = fake_client([row("revenue", 412.6, "USD_millions", "$412.6 million", "psg_made_up")])
    [m] = extract_metrics(bundle.passages[:2], ["revenue"], "Northwind", client=client)
    assert m.status == "needs_review" and m.source.filingId == "unknown"


def test_malformed_rows_are_skipped(bundle):
    client, _ = fake_client([{"name": "revenue", "value": "not a number", "unit": "USD", "period": "x",
                              "quote": "q", "passageId": "psg_s1_summary"}])
    assert extract_metrics(bundle.passages[:1], ["revenue"], "Northwind", client=client) == []


def test_invalid_json_returns_no_metrics(bundle):
    client, _ = fake_client([], text="{not json")
    assert extract_metrics(bundle.passages[:1], ["revenue"], "Northwind", client=client) == []


@pytest.mark.parametrize("reason", ["SAFETY", "RECITATION", "MAX_TOKENS"])
def test_blocked_or_truncated_batch_returns_no_metrics(bundle, reason):
    client, _ = fake_client([row("revenue", 412.6, "USD_millions", "$412.6 million", "psg_s1_summary")],
                            finish_reason=reason)
    assert extract_metrics(bundle.passages[:1], ["revenue"], "Northwind", client=client) == []


def test_request_shape(bundle, monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test-model")
    client, models = fake_client([])
    extract_metrics(bundle.passages[:1], [], "Northwind", client=client)
    call = models.calls[0]
    assert call["model"] == "gemini-test-model"
    assert call["config"].response_mime_type == "application/json"
    assert call["config"].response_json_schema == RESPONSE_SCHEMA
    assert "psg_s1_summary" in call["contents"]
    assert "Choose the key metrics" in call["contents"]


def test_missing_key_raises_clear_error(bundle, monkeypatch):
    monkeypatch.setattr("agents.extract.load_env", lambda: None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        extract_metrics(bundle.passages[:1], ["revenue"], "Northwind")


def test_batches_priority_sections_first():
    ps = [
        Passage(id="mdna", filingId="f", section="MD&A", text="x" * 50, charStart=0, charEnd=50),
        Passage(id="sum", filingId="f", section="Prospectus Summary", text="y" * 50, charStart=50, charEnd=100),
        Passage(id="cap", filingId="f", section="Capitalization", text="z" * 50, charStart=100, charEnd=150),
    ]
    ordered = order_passages(ps)
    assert [p.id for p in ordered] == ["sum", "cap", "mdna"]
    assert [[p.id for p in b] for b in batch_passages(ordered, max_chars=100)] == [["sum", "cap"], ["mdna"]]


def test_one_call_per_batch(bundle):
    client, models = fake_client(*([[]] * 10))
    extract_metrics(bundle.passages, ["revenue"], "Northwind", client=client, max_chars=300)
    assert len(models.calls) == len(batch_passages(order_passages(bundle.passages), 300)) > 1


def test_peer_inputs(bundle):
    peer = [p for p in bundle.passages if p.filingId == "fil_peer_cobaltline_424b4"]
    pid = peer[0].id
    client, models = fake_client([
        row("ipo_price", 24.0, "USD_per_share", "The initial public offering price is $24.00 per share", pid, "IPO"),
        row("shares_outstanding_post_ipo", 210_000_000, "shares", "210,000,000 shares of our common stock", pid, "IPO"),
        row("revenue", 740.0, "USD_millions", "our total revenue was $740.0 million", pid),
    ])
    metrics = extract_peer_inputs(peer, "Cobaltline", client=client)
    assert len(metrics) == 3 and all(m.verified for m in metrics)
    assert "ipo_price" in models.calls[0]["contents"]


def test_parallel_map_keeps_order_and_runs_concurrently():
    import threading
    import time

    from agents.extract import parallel_map

    seen = set()

    def slow(i):
        seen.add(threading.get_ident())
        time.sleep(0.05)
        return i * 2

    started = time.perf_counter()
    assert parallel_map(slow, range(8), max_workers=8) == [i * 2 for i in range(8)]
    assert time.perf_counter() - started < 0.3 and len(seen) > 1


def test_concurrency_from_env(monkeypatch):
    from agents.extract import DEFAULT_CONCURRENCY, concurrency

    monkeypatch.setenv("GEMINI_CONCURRENCY", "8")
    assert concurrency() == 8
    monkeypatch.setenv("GEMINI_CONCURRENCY", "junk")
    assert concurrency() == DEFAULT_CONCURRENCY


class FlakyModels(FakeModels):
    """Raises (like a 429 that outlived its retries) on the listed call numbers."""

    def __init__(self, responses, fail_on):
        super().__init__(responses)
        self.fail_on = set(fail_on)

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) - 1 in self.fail_on:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return self.responses.pop(0)


def test_failed_batch_is_skipped_and_the_rest_are_kept(bundle, monkeypatch):
    monkeypatch.setenv("GEMINI_CONCURRENCY", "1")  # deterministic call order
    s1 = [p for p in bundle.passages if p.filingId == "fil_s1"]
    good = response([row("revenue", 412.6, "USD_millions", "our total revenue was $412.6 million", "psg_s1_summary")])
    models = FlakyModels([good], fail_on={1})
    metrics = extract_metrics(s1, ["revenue"], "Northwind", client=SimpleNamespace(models=models), max_chars=300)
    assert len(models.calls) == 2
    assert [m.name for m in metrics] == ["revenue"] and metrics[0].verified


def test_every_batch_failing_raises(bundle):
    models = FlakyModels([], fail_on={0})
    with pytest.raises(RuntimeError, match="extraction batch"):
        extract_metrics(bundle.passages[:1], ["revenue"], "Northwind", client=SimpleNamespace(models=models))


def test_requests_are_paced_by_gemini_rpm(bundle, monkeypatch):
    import time

    from agents.extract import requests_per_minute

    monkeypatch.setenv("GEMINI_RPM", "600")  # one request start every 0.1s
    assert requests_per_minute() == 600
    client, models = fake_client(*([[]] * 4))
    started = time.perf_counter()
    extract_metrics(bundle.passages, ["revenue"], "Northwind", client=client, max_chars=300, max_batches=4)
    assert len(models.calls) == 4 and time.perf_counter() - started >= 0.28
    monkeypatch.setenv("GEMINI_RPM", "junk")
    assert requests_per_minute() == 0


@pytest.mark.skipif(not has_api_key(), reason="live API test needs GEMINI_API_KEY (env or .env)")
def test_live_extraction(bundle):
    s1 = [p for p in bundle.passages if p.filingId == "fil_s1"]
    metrics = extract_metrics(s1, ["revenue", "net_loss", "shares_offered"], "Northwind Ledger, Inc.")
    verified = {m.name for m in metrics if m.verified}
    assert {"revenue", "net_loss", "shares_offered"} <= verified
