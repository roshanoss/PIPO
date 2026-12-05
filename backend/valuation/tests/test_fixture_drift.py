import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from backend.agents.verify import unit_scale
from backend.valuation import math as valuation_math
from backend.valuation.inputs import build_peer_inputs, build_target_input
from backend.valuation.run import value_from_metrics
from backend.valuation.tests.helpers import make_peer

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "shared" / "fixtures" / "run_demo.json"
CHECKSUM = json.loads(
    (Path(__file__).resolve().parent / "fixtures" / "fixture_checksum.json").read_text(encoding="utf-8")
)


def load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def metric_map(metrics):
    return {item["name"]: item for item in metrics}


def as_metric(payload):
    from shared.schemas import Metric

    return Metric.model_validate(payload)


def test_fixture_bytes_are_pinned():
    digest = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    assert digest == CHECKSUM["sha256"], (
        "shared/fixtures/run_demo.json changed; re-check the fixture drift analysis before "
        "updating the checksum"
    )


def test_fixture_passes_the_shared_quote_validator():
    completed = subprocess.run(
        [sys.executable, str(ROOT / "shared" / "validate_fixture.py"), str(FIXTURE)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_peer_multiples_are_market_cap_over_revenue_not_ev_over_revenue():
    bundle = load_fixture()
    for peer_multiple in bundle["valuation"]["peerMultiples"]:
        inputs = metric_map(peer_multiple["inputs"])
        assert set(inputs) == {"ipo_price", "shares_outstanding_post_ipo", "revenue"}
        price = inputs["ipo_price"]["value"]
        shares = inputs["shares_outstanding_post_ipo"]["value"] * unit_scale(inputs["shares_outstanding_post_ipo"]["unit"])
        revenue = inputs["revenue"]["value"] * unit_scale(inputs["revenue"]["unit"])
        recomputed = price * shares / revenue
        assert recomputed == pytest.approx(peer_multiple["multiple"], abs=0.005)
        # A true EV/revenue multiple needs these; the fixture has neither.
        assert "cash_and_equivalents" not in inputs
        assert "total_debt" not in inputs


def test_fixture_implied_prices_skip_the_net_cash_bridge():
    bundle = load_fixture()
    target = metric_map(bundle["metrics"])
    revenue = target["revenue"]["value"] * 1e6
    shares = target["shares_outstanding_post_ipo"]["value"]
    cash = target["cash_and_equivalents"]["value"] * 1e6
    debt = 40.0e6  # stated in psg_s1a2_cap, but absent from the metrics
    assert "total_debt" not in target

    fixture_prices = bundle["valuation"]["impliedPricePerShare"]
    correct = {}
    for key in ("low", "median", "high"):
        multiple = bundle["valuation"]["multiples"][key]
        fixture_price = multiple * revenue / shares
        correct_price = fixture_prices[key] + (cash - debt) / shares
        assert fixture_prices[key] == pytest.approx(valuation_math._round(fixture_price), abs=0.01)
        correct[key] = valuation_math._round(correct_price)
        assert fixture_prices[key] == pytest.approx(correct[key] - 0.97, abs=0.01)

    assert correct == {"low": 19.41, "median": 23.71, "high": 28.31}


def test_fixture_quote_contains_the_omitted_debt():
    bundle = load_fixture()
    passages = {item["id"]: item["text"] for item in bundle["passages"]}
    assert "total debt of $40.0 million" in passages["psg_s1a2_cap"]


def test_fixture_cannot_be_recomputed_with_trust_safe_inputs():
    bundle = load_fixture()
    target_metrics = [as_metric(item) for item in bundle["metrics"]]
    company = {"name": "Northwind Ledger, Inc.", "cik": "0001999999", "sic": "7372"}
    target = build_target_input(company, target_metrics)
    assert target.debt is None

    by_id = {item["id"]: item["company"] for item in bundle["peers"]}
    peer_objects = [make_peer(item["id"], by_id[item["id"]], cik=f"000000{i}") for i, item in enumerate(bundle["peers"])]
    peer_metrics = {}
    for peer_multiple in bundle["valuation"]["peerMultiples"]:
        peer_metrics[peer_multiple["peerId"]] = [as_metric(item) for item in peer_multiple["inputs"]]
        assert build_peer_inputs(
            next(peer for peer in peer_objects if peer.id == peer_multiple["peerId"]),
            peer_metrics[peer_multiple["peerId"]],
        ).debt is None

    valuation, _ = value_from_metrics(company, target_metrics, peer_objects, peer_metrics)
    assert valuation.method == "unsupported"
    assert "target debt is missing" in valuation.unsupportedReason
