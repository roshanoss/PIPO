import pytest

from backend.valuation.inputs import (
    InputError,
    build_peer_inputs,
    build_peer_set,
    build_target_input,
    try_build_target_input,
)
from backend.valuation.tests.helpers import make_peer, metric

COMPANY = {"name": "Figma, Inc.", "cik": "0001579878", "sic": "7372"}


def target_metrics():
    return [
        metric("revenue", 412.6, "USD_millions", "FY2025"),
        metric("revenue", 300.0, "USD_millions", "9M2026"),
        metric("cash_and_equivalents", 187.5, "USD_millions", "2026-09-30"),
        metric("total_debt", 40.0, "USD_millions", "2026-09-30"),
        metric("shares_outstanding_post_ipo", 152.4, "shares_millions", "IPO"),
        metric("stockholders_equity", 900.0, "USD_millions", "FY2025"),
    ]


def peer_metrics(entity="Cobaltline"):
    return [
        metric("ipo_price", 24.0, "USD_per_share", "IPO", entity=entity),
        metric("shares_outstanding_post_ipo", 210.0, "shares_millions", "IPO", entity=entity),
        metric("cash_and_equivalents", 300.0, "USD_millions", "2025-12-31", entity=entity),
        metric("total_debt", 200.0, "USD_millions", "2025-12-31", entity=entity),
        metric("revenue", 740.0, "USD_millions", "FY2025", entity=entity),
        metric("revenue", 600.0, "USD_millions", "FY2024", entity=entity),
        metric("revenue", 500.0, "USD_millions", "9M2026", entity=entity),
    ]


def test_target_inputs_normalize_units_and_prefer_fy_and_ipo():
    target = build_target_input(COMPANY, target_metrics())
    assert target.company == "Figma, Inc."
    assert target.cik == "0001579878"
    assert target.sic == "7372"
    assert target.revenue == pytest.approx(412.6e6)
    assert target.cash == pytest.approx(187.5e6)
    assert target.debt == pytest.approx(40e6)
    assert target.shares == pytest.approx(152.4e6)
    assert target.book_equity == pytest.approx(900e6)
    assert len(target.metrics) == 5


def test_target_cash_prefers_latest_period_over_a_narrower_quote():
    metrics = target_metrics()
    metrics[2] = metric(
        "cash_and_equivalents",
        618.6,
        "USD_millions",
        "2026-09-30",
        quote="Cash, cash equivalents, and marketable securities",
    )
    metrics.insert(
        2,
        metric(
            "cash_and_equivalents",
            487.0,
            "USD_millions",
            "2025-12-31",
            quote="Cash and cash equivalents",
        ),
    )
    target = build_target_input(COMPANY, metrics)
    assert target.cash == pytest.approx(618.6e6)


def test_target_shares_prefer_ipo_over_a_dated_total_line():
    metrics = target_metrics()
    metrics.append(
        metric(
            "shares_outstanding_post_ipo",
            999.0,
            "shares_millions",
            "2026-09-30",
            quote="Total shares outstanding",
        )
    )
    target = build_target_input(COMPANY, metrics)
    assert target.shares == pytest.approx(152.4e6)


def test_target_shares_prefer_ipo_total_over_ipo_class():
    metrics = target_metrics()
    metrics = [m for m in metrics if m.name != "shares_outstanding_post_ipo"]
    metrics.extend(
        [
            metric("shares_outstanding_post_ipo", 120.0, "shares_millions", "IPO", quote="Total shares outstanding"),
            metric("shares_outstanding_post_ipo", 100.0, "shares_millions", "IPO", quote="Class A common stock outstanding"),
        ]
    )
    target = build_target_input(COMPANY, metrics)
    assert target.shares == pytest.approx(120e6)


def test_target_missing_shares_is_an_error():
    metrics = [m for m in target_metrics() if m.name != "shares_outstanding_post_ipo"]
    with pytest.raises(InputError, match="post-IPO shares"):
        build_target_input(COMPANY, metrics)
    target, error = try_build_target_input(COMPANY, metrics)
    assert target is None and "post-IPO shares" in error


def test_target_missing_debt_is_allowed_until_the_method_needs_it():
    metrics = [m for m in target_metrics() if m.name != "total_debt"]
    target = build_target_input(COMPANY, metrics)
    assert target.debt is None


def test_peer_inputs_prefer_ipo_and_fy_and_ignore_unverified():
    peer = make_peer("peer_cobaltline", "Cobaltline Software, Inc.", "0000001001")
    metrics = peer_metrics() + [
        metric("revenue", 999.0, "USD_millions", "FY2025", entity="Cobaltline", verified=False, status="needs_review")
    ]
    built = build_peer_inputs(peer, metrics)
    assert built.ipo_price == 24.0
    assert built.shares == pytest.approx(210e6)
    assert built.cash == pytest.approx(300e6)
    assert built.debt == pytest.approx(200e6)
    assert built.revenue == pytest.approx(740e6)
    assert built.metrics[0].name == "ipo_price"
    assert len(built.metrics) == 5


def test_peer_missing_ipo_price_is_an_error():
    metrics = [m for m in peer_metrics() if m.name != "ipo_price"]
    with pytest.raises(InputError, match="ipo_price"):
        build_peer_inputs(make_peer(), metrics)


def test_peer_missing_debt_is_none_not_an_error():
    metrics = [m for m in peer_metrics() if m.name != "total_debt"]
    built = build_peer_inputs(make_peer(), metrics)
    assert built.debt is None


def test_peer_unknown_unit_is_an_error():
    metrics = [m for m in peer_metrics() if not (m.name == "revenue" and m.period == "FY2025")]
    metrics.append(metric("revenue", 740.0, "bananas", "FY2025", entity="Cobaltline"))
    with pytest.raises(InputError, match="unsupported unit"):
        build_peer_inputs(make_peer(), metrics)


def test_negative_cash_is_an_error():
    metrics = peer_metrics()
    metrics[2] = metric("cash_and_equivalents", -1.0, "USD_millions", "2025-12-31", entity="Cobaltline")
    with pytest.raises(InputError, match="cannot be negative"):
        build_peer_inputs(make_peer(), metrics)


def test_build_peer_set_reports_each_exclusion():
    good = make_peer("peer_good", cik="0000000001")
    bad = make_peer("peer_bad", cik="0000000002")
    inputs, excluded = build_peer_set(
        [good, bad],
        {
            "peer_good": peer_metrics("Good"),
            "peer_bad": [m for m in peer_metrics("Bad") if m.name != "ipo_price"],
        },
    )
    assert [item.peer.id for item in inputs] == ["peer_good"]
    assert excluded[0]["peerId"] == "peer_bad"
    assert "ipo_price" in excluded[0]["reason"]


def test_missing_metric_list_is_excluded():
    inputs, excluded = build_peer_set([make_peer("peer_x")], {})
    assert inputs == []
    assert "no extracted metrics" in excluded[0]["reason"]
