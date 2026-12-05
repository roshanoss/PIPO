import os
from types import SimpleNamespace

import pytest

from agents.extract import RECORD_TOOL, batch_passages, extract_metrics, extract_peer_inputs, order_passages
from shared.schemas import Passage


class FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def fake_client(*batches_of_rows, stop_reason="tool_use"):
    responses = [
        SimpleNamespace(
            stop_reason=stop_reason,
            content=[SimpleNamespace(type="tool_use", name=RECORD_TOOL["name"], input={"metrics": rows})],
        )
        for rows in batches_of_rows
    ]
    messages = FakeMessages(responses)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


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


def test_refusal_returns_no_metrics(bundle):
    client, _ = fake_client([row("revenue", 412.6, "USD_millions", "$412.6 million", "psg_s1_summary")],
                            stop_reason="refusal")
    assert extract_metrics(bundle.passages[:1], ["revenue"], "Northwind", client=client) == []


def test_request_shape(bundle):
    client, messages = fake_client([])
    extract_metrics(bundle.passages[:1], [], "Northwind", client=client)
    call = messages.calls[0]
    assert call["model"] == "claude-sonnet-5-5"
    assert call["tool_choice"] == {"type": "auto"}
    assert call["tools"][0]["strict"] is True
    assert "psg_s1_summary" in call["messages"][0]["content"]
    assert "Choose the key metrics" in call["messages"][0]["content"]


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
    client, messages = fake_client([], [], [], [], [], [], [], [], [], [])
    extract_metrics(bundle.passages, ["revenue"], "Northwind", client=client, max_chars=300)
    assert len(messages.calls) == len(batch_passages(order_passages(bundle.passages), 300)) > 1


def test_peer_inputs(bundle):
    peer = [p for p in bundle.passages if p.filingId == "fil_peer_cobaltline_424b4"]
    pid = peer[0].id
    client, messages = fake_client([
        row("ipo_price", 24.0, "USD_per_share", "The initial public offering price is $24.00 per share", pid, "IPO"),
        row("shares_outstanding_post_ipo", 210_000_000, "shares", "210,000,000 shares of our common stock", pid, "IPO"),
        row("revenue", 740.0, "USD_millions", "our total revenue was $740.0 million", pid),
    ])
    metrics = extract_peer_inputs(peer, "Cobaltline", client=client)
    assert len(metrics) == 3 and all(m.verified for m in metrics)
    assert "ipo_price" in messages.calls[0]["messages"][0]["content"]


@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="live API test needs ANTHROPIC_API_KEY")
def test_live_extraction(bundle):
    s1 = [p for p in bundle.passages if p.filingId == "fil_s1"]
    metrics = extract_metrics(s1, ["revenue", "net_loss", "shares_offered"], "Northwind Ledger, Inc.")
    verified = {m.name for m in metrics if m.verified}
    assert {"revenue", "net_loss", "shares_offered"} <= verified
