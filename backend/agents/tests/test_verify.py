import pytest

from agents.verify import parse_number, parse_numbers, verify_metric
from shared.schemas import Metric, Passage, Source

PASSAGE = Passage(
    id="psg_1",
    filingId="fil_1",
    section="Summary",
    text="For the year ended December 31, 2025, our total revenue was $412.6 million, and our\n"
    "net loss was $(58.3) million. We had   1.2 billion in bookings and gross margin of 71.5%.",
    charStart=0,
    charEnd=10,
)


def make_metric(value: float, unit: str, quote: str, passage_id: str = "psg_1", status: str = "ok") -> Metric:
    return Metric(
        id="m1", entity="Co", name="x", value=value, unit=unit, period="FY2025",
        source=Source(filingId="fil_1", passageId=passage_id, quote=quote),
        verified=False, status=status,
    )


@pytest.mark.parametrize(
    "text,expected",
    [
        ("$412.6 million", 412_600_000),
        ("$1.2 billion", 1_200_000_000),
        ("1,234", 1234),
        ("(1,234)", -1234),
        ("$(58.3) million", -58_300_000),
        ("37%", 37),
        ("12.5 percent", 12.5),
        ("$950 thousand", 950_000),
        ("18,000,000 shares", 18_000_000),
        ("$22.00", 22.0),
        ("no numbers here", None),
    ],
)
def test_parse_number(text, expected):
    assert parse_number(text) == pytest.approx(expected) if expected is not None else parse_number(text) is None


def test_parse_numbers_finds_all():
    assert parse_numbers("between $22.00 and $25.00 per share") == [22.0, 25.0]


def test_verifies_real_quote():
    m = verify_metric(make_metric(412.6, "USD_millions", "our total revenue was $412.6 million"), [PASSAGE])
    assert m.verified and m.status == "ok"


def test_whitespace_is_normalized():
    m = verify_metric(make_metric(-58.3, "USD_millions", "and our net loss was $(58.3) million"), [PASSAGE])
    assert m.verified


def test_unit_scale_match_billion_vs_million():
    m = verify_metric(make_metric(1200, "USD_millions", "1.2 billion in bookings"), [PASSAGE])
    assert m.verified


def test_percentage():
    assert verify_metric(make_metric(71.5, "percent", "gross margin of 71.5%"), [PASSAGE]).verified


def test_fake_quote_fails():
    m = verify_metric(make_metric(500.0, "USD_millions", "our total revenue was $500.0 million"), [PASSAGE])
    assert not m.verified and m.status == "needs_review"


def test_wrong_scale_fails():
    # Quote is real, but the value claims billions where the filing says millions.
    m = verify_metric(make_metric(412.6, "USD_billions", "our total revenue was $412.6 million"), [PASSAGE])
    assert not m.verified and m.status == "needs_review"


def test_value_not_in_quote_fails():
    m = verify_metric(make_metric(413.0, "USD_millions", "our total revenue was $412.6 million"), [PASSAGE])
    assert not m.verified


def test_missing_passage_fails():
    m = verify_metric(make_metric(412.6, "USD_millions", "$412.6 million", passage_id="nope"), [PASSAGE])
    assert not m.verified and m.status == "needs_review"


def test_wrong_filing_fails():
    metric = make_metric(412.6, "USD_millions", "$412.6 million")
    metric = metric.model_copy(update={"source": metric.source.model_copy(update={"filingId": "fil_other"})})
    assert not verify_metric(metric, [PASSAGE]).verified


TABLE = Passage(id="psg_t", filingId="fil_1", section="Consolidated Statements of Operations",
                text="(in millions, except per share data) Total revenue 410.9 Basic net loss per share (0.42)",
                charStart=0, charEnd=10)
NO_HEADER = Passage(id="psg_n", filingId="fil_1", section="Statements", text="Total revenue 410.9",
                    charStart=0, charEnd=10)


def test_bare_table_number_uses_declared_scale():
    assert verify_metric(make_metric(410.9, "USD_millions", "Total revenue 410.9", "psg_t"), [TABLE]).verified


def test_bare_table_number_wrong_scale_fails():
    assert not verify_metric(make_metric(410.9, "USD_billions", "Total revenue 410.9", "psg_t"), [TABLE]).verified


def test_per_share_value_in_millions_table():
    m = make_metric(-0.42, "USD_per_share", "Basic net loss per share (0.42)", "psg_t")
    assert verify_metric(m, [TABLE]).verified


def test_bare_number_without_declared_scale_fails_for_scaled_unit():
    assert not verify_metric(make_metric(410.9, "USD_millions", "Total revenue 410.9", "psg_n"), [NO_HEADER]).verified


def test_rejected_stays_rejected():
    m = verify_metric(make_metric(412.6, "USD_millions", "$412.6 million", status="rejected"), [PASSAGE])
    assert m.verified and m.status == "rejected"


def test_does_not_mutate_input():
    original = make_metric(412.6, "USD_millions", "$412.6 million")
    verify_metric(original, [PASSAGE])
    assert original.verified is False


def test_fixture_metrics_verify(bundle):
    results = [verify_metric(m, bundle.passages) for m in bundle.metrics]
    assert all(m.verified for m in results), [m.id for m in results if not m.verified]
    inputs = [m for pm in bundle.valuation.peerMultiples for m in pm.inputs]
    assert all(verify_metric(m, bundle.passages).verified for m in inputs)
