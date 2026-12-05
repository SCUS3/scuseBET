from nbaprops.output import site_data as SD


def test_public_names_and_bands():
    assert SD._pub("Tonight's bets (what you bet)") == "The model's staked list"
    assert SD._pub("Your rule: CNO +EV + BP agrees") == "Sam's rule"
    assert SD.band(-105) == "-110 to -101" and SD.band(150) == "+100 to +199" and SD.band(None) is None
    assert SD._amer(0.5) == 100 and SD._amer(0.6) == -150


def test_charts_reconcile():
    rows = [{"date": "2026-12-01", "result": "W", "units_flat": 1.0, "units_k": 0.5, "fair": 0.52, "clv": 2.0, "price": 100, "market": "PTS", "side": "over", "ev": 0.03},
            {"date": "2026-12-02", "result": "L", "units_flat": -1.0, "units_k": -0.4, "fair": 0.48, "clv": None, "price": -120, "market": "AST", "side": "under", "ev": 0.01}]
    ch = SD.charts(rows)
    assert ch["series"][-1]["cum_flat"] == 0.0 and ch["series"][-1]["cum_kelly"] == 0.1
    assert sum(b["n"] for b in ch["by_market"]) == 2 and ch["calibration"][0]["n"] == 1
