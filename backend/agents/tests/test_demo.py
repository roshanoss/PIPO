from agents.demo import main


def test_offline_demo_runs_and_reports(capsys):
    assert main(["--offline"]) == 0
    out = capsys.readouterr().out
    assert "OFFLINE" in out
    assert "[changed] price_range_low" in out
    assert "[inconsistent] net_loss" in out
    assert "[tie_out_fail] revenue FY2025: components sum to 415.3" in out
    assert "could not be verified" not in out  # every fixture number traces to its quote
    assert "Cobaltline Software, Inc.: ipo_price=24" in out
    assert "0001999001:" not in out  # the target's own 424B4 is not listed as a peer
