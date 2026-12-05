import json
from pathlib import Path

import pytest

from backend.valuation import math as valuation_math


def load_golden():
    path = Path(__file__).resolve().parent / "fixtures" / "payload_golden.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_golden_range_and_net_cash_bridge():
    result = valuation_math.compute(load_golden())
    assert result["method"] == "ev_revenue"
    assert result["unsupportedReason"] is None
    assert result["multiples"] == {"low": 3.5, "median": 4.0, "high": 4.6}
    assert result["impliedPricePerShare"] == {"low": 16.67, "median": 19.17, "high": 22.17}
    assert result["actualIpoPrice"] == 21.0
    assert [item["peerId"] for item in result["peerMultiples"]] == ["a", "b", "c"]
    assert result["excluded"] == []


def test_price_book_does_not_require_cash_or_debt():
    payload = {
        "sic": "6022",
        "target": {"shares": 120, "bookEquity": 600},
        "peers": [
            {"peerId": "a", "ipoPrice": 30, "shares": 100, "bookEquity": 500},
            {"peerId": "b", "ipoPrice": 40, "shares": 100, "bookEquity": 800},
            {"peerId": "c", "ipoPrice": 20, "shares": 100, "bookEquity": 500},
        ],
    }
    result = valuation_math.compute(payload)
    assert result["method"] == "price_book"
    assert result["multiples"] == {"low": 4.0, "median": 5.0, "high": 6.0}
    assert result["impliedPricePerShare"] == {"low": 20.0, "median": 25.0, "high": 30.0}


def test_ev_ebitda_uses_ebitda_and_the_same_bridge():
    payload = {
        "sic": "5961",
        "target": {"ebitda": 100, "cash": 50, "debt": 150, "shares": 100},
        "peers": [
            {"peerId": "a", "ipoPrice": 20, "shares": 100, "cash": 100, "debt": 200, "ebitda": 210},
            {"peerId": "b", "ipoPrice": 30, "shares": 50, "cash": 100, "debt": 0, "ebitda": 140},
            {"peerId": "c", "ipoPrice": 10, "shares": 200, "cash": 200, "debt": 500, "ebitda": 230},
        ],
    }
    result = valuation_math.compute(payload)
    assert result["method"] == "ev_ebitda"
    assert result["multiples"] == {"low": 10.0, "median": 10.0, "high": 10.0}
    assert result["impliedPricePerShare"] == {"low": 9.0, "median": 9.0, "high": 9.0}


def test_peer_multiple_excludes_missing_cash_for_ev_revenue():
    multiple, reason = valuation_math.peer_multiple(
        {"peerId": "p", "ipoPrice": 20, "shares": 100, "debt": 0, "revenue": 500},
        "ev_revenue",
    )
    assert multiple is None
    assert "cash is missing" in reason


def test_missing_cash_is_excluded_but_other_peers_still_value():
    payload = load_golden()
    payload["peers"].append({"peerId": "d", "ipoPrice": 10, "shares": 10, "debt": 0, "revenue": 10})
    result = valuation_math.compute(payload)
    assert result["method"] == "ev_revenue"
    assert [item["peerId"] for item in result["peerMultiples"]] == ["a", "b", "c"]
    assert result["excluded"][0]["peerId"] == "d"
    assert "cash is missing" in result["excluded"][0]["reason"]


def test_target_missing_debt_is_unsupported():
    payload = load_golden()
    del payload["target"]["debt"]
    result = valuation_math.compute(payload)
    assert result["method"] == "unsupported"
    assert "target debt is missing" in result["unsupportedReason"]


def test_fewer_than_three_usable_peers_is_unsupported():
    payload = load_golden()
    payload["peers"] = payload["peers"][:2]
    result = valuation_math.compute(payload)
    assert result["method"] == "unsupported"
    assert "Only 2 peers" in result["unsupportedReason"]
    assert "at least 3" in result["unsupportedReason"]


def test_negative_implied_equity_is_unsupported():
    payload = load_golden()
    payload["target"]["debt"] = 10_000_000_000
    result = valuation_math.compute(payload)
    assert result["method"] == "unsupported"
    assert "non-positive equity value" in result["unsupportedReason"]


def test_unsupported_sic_returns_a_reason_without_peers():
    payload = load_golden()
    payload["sic"] = "2834"
    result = valuation_math.compute(payload)
    assert result["method"] == "unsupported"
    assert "biotech" in result["unsupportedReason"]
    assert result["peerMultiples"] == []


def test_explicit_method_overrides_the_sic_table():
    payload = load_golden()
    payload["sic"] = "2834"
    payload["method"] = "ev_revenue"
    assert valuation_math.compute(payload)["method"] == "ev_revenue"


def test_unknown_method_is_unsupported():
    payload = load_golden()
    payload["method"] = "ev_magic"
    result = valuation_math.compute(payload)
    assert result["method"] == "unsupported"
    assert "Unknown valuation method" in result["unsupportedReason"]


def test_rounding_is_half_up():
    assert valuation_math._round(2.675) == 2.68
    assert valuation_math._round(1.005) == 1.01


def test_malformed_payloads_raise():
    with pytest.raises(valuation_math.MathError):
        valuation_math.compute([])  # type: ignore[arg-type]
    with pytest.raises(valuation_math.MathError):
        valuation_math.compute({"target": []})
    with pytest.raises(valuation_math.MathError):
        valuation_math.compute({"target": {}, "peers": [], "actualIpoPrice": "not-a-number"})
