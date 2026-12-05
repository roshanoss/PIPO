import json

import pytest

from backend.valuation.inputs import PeerInput, TargetInput
from backend.valuation.run import (
    main,
    unsupported_valuation,
    value,
    value_from_metrics,
    value_with_diagnostics,
)
from backend.valuation.tests.helpers import make_peer, metric


def target_input():
    return TargetInput(
        company="Figma, Inc.",
        cik="0001579878",
        sic="7372",
        revenue=600e6,
        cash=150e6,
        debt=250e6,
        shares=120e6,
        ebitda=None,
        book_equity=None,
        metrics=(),
    )


def peer_input(peer_id, price, shares, cash, debt, revenue):
    peer = make_peer(peer_id, cik=f"000000000{peer_id[-1]}")
    return PeerInput(
        peer=peer,
        ipo_price=price,
        shares=shares,
        cash=cash,
        debt=debt,
        revenue=revenue,
        ebitda=None,
        book_equity=None,
        metrics=(metric("ipo_price", price, "USD_per_share", "IPO", entity=peer_id),),
    )


def peers():
    return [
        peer_input("peer_a", 20, 100e6, 300e6, 200e6, 475e6),
        peer_input("peer_b", 30, 50e6, 100e6, 0, 400e6),
        peer_input("peer_c", 10, 200e6, 200e6, 500e6, 500e6),
    ]


def test_value_with_diagnostics_returns_schema_and_exclusions():
    valuation, diagnostics = value_with_diagnostics(target_input(), peers(), actual_ipo_price=21.0)
    assert valuation.method == "ev_revenue"
    assert valuation.multiples.low == 3.5
    assert valuation.multiples.median == 4.0
    assert valuation.multiples.high == 4.6
    assert valuation.impliedPricePerShare.low == 16.67
    assert valuation.impliedPricePerShare.high == 22.17
    assert valuation.actualIpoPrice == 21.0
    assert len(valuation.peerMultiples) == 3
    assert valuation.peerMultiples[0].inputs[0].name == "ipo_price"
    assert diagnostics["excluded"] == []


def test_value_is_the_schema_only_view():
    assert value(target_input(), peers()) == value_with_diagnostics(target_input(), peers())[0]


def test_unsupported_valuation_is_valid_and_has_a_reason():
    valuation = unsupported_valuation("target book equity is missing", 12.0)
    assert valuation.method == "unsupported"
    assert valuation.unsupportedReason == "target book equity is missing"
    assert valuation.multiples is None
    assert valuation.impliedPricePerShare is None
    assert valuation.peerMultiples == []
    assert valuation.actualIpoPrice == 12.0


def test_value_from_metrics_builds_a_full_valuation():
    company = {"name": "Figma, Inc.", "cik": "0001579878", "sic": "7372"}
    target_metrics = [
        metric("revenue", 600.0, "USD_millions", "FY2025", entity="Target"),
        metric("cash_and_equivalents", 150.0, "USD_millions", "2025-12-31", entity="Target"),
        metric("total_debt", 250.0, "USD_millions", "2025-12-31", entity="Target"),
        metric("shares_outstanding_post_ipo", 120.0, "shares_millions", "IPO", entity="Target"),
    ]
    peer_metrics = {}
    peer_list = []
    specs = [
        ("peer_a", 20, 100, 300, 200, 475),
        ("peer_b", 30, 50, 100, 0, 400),
        ("peer_c", 10, 200, 200, 500, 500),
    ]
    for peer_id, price, shares, cash, debt, revenue in specs:
        peer = make_peer(peer_id, cik=f"000000000{peer_id[-1]}")
        peer_list.append(peer)
        peer_metrics[peer.id] = [
            metric("ipo_price", price, "USD_per_share", "IPO", entity=peer_id),
            metric("shares_outstanding_post_ipo", shares, "shares_millions", "IPO", entity=peer_id),
            metric("cash_and_equivalents", cash, "USD_millions", "2025-12-31", entity=peer_id),
            metric("total_debt", debt, "USD_millions", "2025-12-31", entity=peer_id),
            metric("revenue", revenue, "USD_millions", "FY2025", entity=peer_id),
        ]

    valuation, diagnostics = value_from_metrics(
        company, target_metrics, peer_list, peer_metrics, actual_ipo_price=21.0
    )
    assert valuation.method == "ev_revenue"
    assert valuation.multiples.median == 4.0
    assert len(valuation.peerMultiples) == 3
    assert diagnostics["excluded"] == []


def test_value_from_metrics_reports_peers_that_cannot_be_used():
    company = {"name": "Target", "cik": "1", "sic": "7372"}
    target_metrics = [
        metric("revenue", 600.0, "USD_millions", "FY2025", entity="Target"),
        metric("cash_and_equivalents", 150.0, "USD_millions", "2025-12-31", entity="Target"),
        metric("total_debt", 250.0, "USD_millions", "2025-12-31", entity="Target"),
        metric("shares_outstanding_post_ipo", 120.0, "shares_millions", "IPO", entity="Target"),
    ]
    peer_list = [make_peer("peer_a"), make_peer("peer_b"), make_peer("peer_c")]
    peer_metrics = {
        "peer_a": [
            metric("ipo_price", 20, "USD_per_share", "IPO", entity="a"),
            metric("shares_outstanding_post_ipo", 100, "shares_millions", "IPO", entity="a"),
            metric("cash_and_equivalents", 10, "USD_millions", "2025-12-31", entity="a"),
            metric("total_debt", 0, "USD_millions", "2025-12-31", entity="a"),
            metric("revenue", 100, "USD_millions", "FY2025", entity="a"),
        ],
        "peer_b": [
            metric("ipo_price", 20, "USD_per_share", "IPO", entity="b"),
            metric("shares_outstanding_post_ipo", 100, "shares_millions", "IPO", entity="b"),
            metric("cash_and_equivalents", 10, "USD_millions", "2025-12-31", entity="b"),
            metric("total_debt", 0, "USD_millions", "2025-12-31", entity="b"),
            metric("revenue", 100, "USD_millions", "FY2025", entity="b"),
        ],
        "peer_c": [
            metric("ipo_price", 20, "USD_per_share", "IPO", entity="c"),
            metric("shares_outstanding_post_ipo", 100, "shares_millions", "IPO", entity="c"),
            metric("cash_and_equivalents", 10, "USD_millions", "2025-12-31", entity="c"),
            metric("revenue", 100, "USD_millions", "FY2025", entity="c"),
        ],
    }
    valuation, diagnostics = value_from_metrics(company, target_metrics, peer_list, peer_metrics)
    assert valuation.method == "unsupported"
    assert "Only 2 peers" in valuation.unsupportedReason
    assert any("total debt is missing" in item["reason"] for item in diagnostics["excluded"])


def test_legacy_core_call_returns_a_plain_unsupported_result():
    valuation = value([], [], "ev_revenue")
    assert valuation.method == "unsupported"
    assert "approved peer inputs" in valuation.unsupportedReason


def test_value_from_metrics_missing_target_debt_with_no_peers_is_the_first_reason():
    company = {"name": "Target", "cik": "1", "sic": "7372"}
    target_metrics = [
        metric("revenue", 600.0, "USD_millions", "FY2025", entity="Target"),
        metric("cash_and_equivalents", 150.0, "USD_millions", "2025-12-31", entity="Target"),
        metric("shares_outstanding_post_ipo", 120.0, "shares_millions", "IPO", entity="Target"),
    ]
    valuation, _ = value_from_metrics(company, target_metrics, [], {})
    assert valuation.method == "unsupported"
    assert "target debt is missing" in valuation.unsupportedReason


def test_value_from_metrics_missing_target_debt_is_a_reason():
    company = {"name": "Target", "cik": "1", "sic": "7372"}
    target_metrics = [
        metric("revenue", 600.0, "USD_millions", "FY2025", entity="Target"),
        metric("cash_and_equivalents", 150.0, "USD_millions", "2025-12-31", entity="Target"),
        metric("shares_outstanding_post_ipo", 120.0, "shares_millions", "IPO", entity="Target"),
    ]
    peer_list = [make_peer("peer_a"), make_peer("peer_b"), make_peer("peer_c")]
    peer_metrics = {}
    for name in ("peer_a", "peer_b", "peer_c"):
        peer_metrics[name] = [
            metric("ipo_price", 20, "USD_per_share", "IPO", entity=name),
            metric("shares_outstanding_post_ipo", 100, "shares_millions", "IPO", entity=name),
            metric("cash_and_equivalents", 10, "USD_millions", "2025-12-31", entity=name),
            metric("total_debt", 0, "USD_millions", "2025-12-31", entity=name),
            metric("revenue", 100, "USD_millions", "FY2025", entity=name),
        ]
    valuation, diagnostics = value_from_metrics(company, target_metrics, peer_list, peer_metrics)
    assert valuation.method == "unsupported"
    assert "target debt is missing" in valuation.unsupportedReason
    assert diagnostics["excluded"] == []


def test_value_from_metrics_with_no_peers_is_unsupported():
    company = {"name": "Target", "cik": "1", "sic": "7372"}
    target_metrics = [
        metric("revenue", 600.0, "USD_millions", "FY2025", entity="Target"),
        metric("cash_and_equivalents", 150.0, "USD_millions", "2025-12-31", entity="Target"),
        metric("total_debt", 250.0, "USD_millions", "2025-12-31", entity="Target"),
        metric("shares_outstanding_post_ipo", 120.0, "shares_millions", "IPO", entity="Target"),
    ]
    valuation, _ = value_from_metrics(company, target_metrics, [], {})
    assert valuation.method == "unsupported"
    assert "No peer has a verified IPO price" in valuation.unsupportedReason


def test_cli_prints_the_math_result(tmp_path, capsys):
    payload = {
        "sic": "7372",
        "target": {"revenue": 600, "cash": 150, "debt": 250, "shares": 120},
        "peers": [
            {"peerId": "a", "ipoPrice": 20, "shares": 100, "cash": 300, "debt": 200, "revenue": 475},
            {"peerId": "b", "ipoPrice": 30, "shares": 50, "cash": 100, "debt": 0, "revenue": 400},
            {"peerId": "c", "ipoPrice": 10, "shares": 200, "cash": 200, "debt": 500, "revenue": 500},
        ],
    }
    path = tmp_path / "payload.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert main([str(path)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["method"] == "ev_revenue"
    assert printed["multiples"]["median"] == 4.0
