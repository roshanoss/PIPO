from agents.diff import diff_filings
from agents.verify import verify_metric
from shared.schemas import Filing, Metric, Passage, Source

S1 = Filing(id="s1", cik="1", form="S-1", filedAt="2026-09-01", url="u")
A1 = Filing(id="a1", cik="1", form="S-1/A", filedAt="2026-10-01", url="u")
A2 = Filing(id="a2", cik="1", form="S-1/A", filedAt="2026-11-01", url="u")


def P(pid, fid, section, text):
    return Passage(id=pid, filingId=fid, section=section, text=text, charStart=0, charEnd=len(text))


PASSAGES = {
    "s1": [
        P("s1_off", "s1", "The Offering", "The initial public offering price will be between $22.00 and $25.00 per share."),
        P("s1_sum", "s1", "Summary Consolidated Financial Data", "Total revenue was $412.6 million. Net loss was $58.3 million."),
    ],
    "a1": [
        P("a1_off", "a1", "The Offering", "The initial public offering price will be between $22.00 and $25.00 per share."),
        P("a1_sum", "a1", "Summary Consolidated Financial Data", "Total revenue was $412.6 million. Net loss was $58.3 million."),
        # (a) parts do not sum to total: 371.4 + 43.9 = 415.3 != 412.6
        P("a1_seg", "a1", "Management's Discussion and Analysis",
          "Subscription revenue was $371.4 million. Professional services revenue was $43.9 million."),
        # (c) same metric, different value, different section (MD&A vs Summary)
        P("a1_mdna", "a1", "Management's Discussion and Analysis", "Net loss for the year was $61.0 million."),
    ],
    "a2": [
        P("a2_off", "a2", "The Offering", "The initial public offering price will be between $26.00 and $28.00 per share."),
        P("a2_sum", "a2", "Summary Consolidated Financial Data", "Total revenue was $412.6 million. Net loss was $58.3 million."),
        # (b) financial statements disagree with the summary
        P("a2_is", "a2", "Consolidated Statements of Operations",
          "(in millions, except per share data) Total revenue 410.9 Net loss (58.3)"),
    ],
}

# What a perfect extractor would return: (filing, name, value, unit, period, passage, quote)
PLANTED = [
    ("s1", "price_range_low", 22.0, "USD_per_share", "IPO", "s1_off", "between $22.00 and $25.00 per share"),
    ("s1", "revenue", 412.6, "USD_millions", "FY2025", "s1_sum", "Total revenue was $412.6 million"),
    ("s1", "net_loss", 58.3, "USD_millions", "FY2025", "s1_sum", "Net loss was $58.3 million"),
    ("a1", "price_range_low", 22.0, "USD_per_share", "IPO", "a1_off", "between $22.00 and $25.00 per share"),
    ("a1", "revenue", 412.6, "USD_millions", "FY2025", "a1_sum", "Total revenue was $412.6 million"),
    ("a1", "net_loss", 58.3, "USD_millions", "FY2025", "a1_sum", "Net loss was $58.3 million"),
    ("a1", "revenue_segment:subscription", 371.4, "USD_millions", "FY2025", "a1_seg", "Subscription revenue was $371.4 million"),
    ("a1", "revenue_segment:services", 43.9, "USD_millions", "FY2025", "a1_seg", "Professional services revenue was $43.9 million"),
    ("a1", "net_loss", 61.0, "USD_millions", "FY2025", "a1_mdna", "Net loss for the year was $61.0 million"),
    ("a2", "price_range_low", 26.0, "USD_per_share", "IPO", "a2_off", "between $26.00 and $28.00 per share"),
    ("a2", "revenue", 412.6, "USD_millions", "FY2025", "a2_sum", "Total revenue was $412.6 million"),
    ("a2", "net_loss", 58.3, "USD_millions", "FY2025", "a2_sum", "Net loss was $58.3 million"),
    ("a2", "revenue", 410.9, "USD_millions", "FY2025", "a2_is", "Total revenue 410.9"),
]


def planted_extractor(passages, metric_names, entity):
    ids = {p.id for p in passages}
    out = []
    for i, (fid, name, value, unit, period, pid, quote) in enumerate(PLANTED):
        if pid in ids:
            m = Metric(id=f"m{i}", entity=entity, name=name, value=value, unit=unit, period=period,
                       source=Source(filingId=fid, passageId=pid, quote=quote), verified=False, status="ok")
            out.append(verify_metric(m, passages))
    return out


def run():
    return diff_filings([A2, S1, A1], PASSAGES, entity="Co", run_id="run_t", extractor=planted_extractor)


def by_kind(diffs, kind):
    return [d for d in diffs if d.kind == kind]


def test_planted_metrics_all_verify():
    for fid, ps in PASSAGES.items():
        assert all(m.verified for m in planted_extractor(ps, [], "Co")), fid


def test_price_range_change_flagged_with_sources():
    diffs, _ = run()
    [d] = [d for d in by_kind(diffs, "changed") if d.metricName == "price_range_low"]
    assert [v.filingId for v in d.versions] == ["s1", "a1", "a2"]
    assert [v.value for v in d.versions] == [22.0, 22.0, 26.0]
    assert all(v.source.quote for v in d.versions)


def test_unchanged_values_not_flagged():
    diffs, _ = run()
    assert not [d for d in by_kind(diffs, "changed") if d.metricName == "net_loss"]
    assert not [d for d in by_kind(diffs, "changed") if d.metricName == "revenue"]


def test_parts_do_not_sum_to_total():
    diffs, reviews = run()
    [d] = [d for d in by_kind(diffs, "tie_out_fail") if "a1" in d.id]
    assert d.metricName == "revenue" and "415.3" in d.note
    assert {v.value for v in d.versions} == {412.6, 371.4, 43.9}
    assert any(r.refId == d.id and r.status == "open" and r.runId == "run_t" for r in reviews)


def test_summary_vs_statements_tie_out_fail():
    diffs, reviews = run()
    [d] = [d for d in by_kind(diffs, "tie_out_fail") if "a2" in d.id]
    assert d.metricName == "revenue"
    assert sorted(v.value for v in d.versions) == [410.9, 412.6]
    assert any(r.refId == d.id for r in reviews)


def test_same_filing_different_sections_inconsistent():
    diffs, reviews = run()
    [d] = by_kind(diffs, "inconsistent")
    assert d.metricName == "net_loss" and "a1" in d.id
    assert sorted(v.value for v in d.versions) == [58.3, 61.0]
    assert all(v.source.passageId in {"a1_sum", "a1_mdna"} for v in d.versions)
    assert any(r.refId == d.id for r in reviews)


def test_parts_within_rounding_pass():
    ps = [P("x", "s1", "Summary", "Revenue was $100.0 million: product $60.0 million and services $40.04 million.")]
    rows = [("revenue", 100.0, "$100.0 million"), ("revenue_segment:product", 60.0, "$60.0 million"),
            ("revenue_segment:services", 40.04, "$40.04 million")]

    def extractor(passages, names, entity):
        return [verify_metric(Metric(id=n, entity=entity, name=n, value=v, unit="USD_millions", period="FY",
                                     source=Source(filingId="s1", passageId="x", quote=q), verified=False,
                                     status="ok"), passages) for n, v, q in rows]

    diffs, _ = diff_filings([S1], {"s1": ps}, extractor=extractor)
    assert diffs == []


def test_unverified_metric_becomes_review_item():
    def bad_extractor(passages, names, entity):
        m = Metric(id="fake", entity=entity, name="revenue", value=999.0, unit="USD_millions", period="FY2025",
                   source=Source(filingId="s1", passageId="s1_sum", quote="revenue was $999.0 million"),
                   verified=False, status="ok")
        return [verify_metric(m, passages)]

    _, reviews = diff_filings([S1], {"s1": PASSAGES["s1"]}, run_id="r", extractor=bad_extractor)
    assert [(r.kind, r.refId, r.status) for r in reviews] == [("metric", "fake", "open")]


def test_extract_and_diff_extracts_each_filing_once():
    from agents.diff import extract_and_diff

    calls = []

    def counting(passages, names, entity):
        calls.append(passages[0].filingId)
        return planted_extractor(passages, names, entity)

    metrics, diffs, reviews = extract_and_diff([S1, A1, A2], PASSAGES, run_id="r", extractor=counting)
    assert sorted(calls) == ["a1", "a2", "s1"]
    assert len(metrics) == len(PLANTED)
    assert {d.kind for d in diffs} == {"changed", "tie_out_fail", "inconsistent"}
    assert reviews and all(r.runId == "r" for r in reviews)


def test_non_registration_forms_ignored():
    prospectus = Filing(id="final", cik="1", form="424B4", filedAt="2026-12-01", url="u")
    calls = []

    def extractor(passages, names, entity):
        calls.append(len(passages))
        return []

    diff_filings([S1, prospectus], {"s1": PASSAGES["s1"], "final": []}, extractor=extractor)
    assert len(calls) == 1
