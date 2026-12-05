from types import SimpleNamespace

from backend.ingest.e2e import _latest_balance_date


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
