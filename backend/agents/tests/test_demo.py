from agents.demo import main


def test_offline_demo_runs_and_reports(capsys):
    assert main(["--offline"]) == 0
    out = capsys.readouterr().out
    assert "OFFLINE" in out
    assert "[changed] price_range_low" in out
    assert "[inconsistent] net_loss" in out
    # The fixture's summed 415.3 is not printed in its quote, so verification must refuse it.
    assert "met_diff_revenue_tieout_1" in out and "could not be verified" in out
    assert "Cobaltline Software, Inc.: ipo_price=24" in out
