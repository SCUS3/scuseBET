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


def test_live_gate_counts_forward_rows_only(monkeypatch):
    from nbaprops.rules import livepastes as LP
    rows = [{"date": "2026-12-01", "at": "2026-12-01T01:00:00Z", "player": "A", "market": "PTS", "side": "over", "line": "9.5",
             "result": "W", "ev": "5", "live_score": "70", "profit_u": "1"},
            {"date": "2026-12-05", "at": "2026-12-06T01:00:00Z", "player": "B", "market": "PTS", "side": "over", "line": "9.5",
             "result": "L", "ev": "5", "live_score": "70", "profit_u": "-1"}]
    monkeypatch.setattr(LP, "read", lambda *a: rows)
    assert LP.qualified_record()["n"] == 1 and LP.qualified_record(forward_only=False)["n"] == 2


def test_prescan_only_before_noon(monkeypatch):
    import datetime as dt
    from nbaprops.app import firsttip as F
    monkeypatch.setattr(F, "first_tip", lambda d: (dt.datetime(2026, 12, 6, 0, 30, tzinfo=dt.timezone.utc), True))
    monkeypatch.setattr(F, "early_path", lambda d: "/nonexistent/a")
    monkeypatch.setattr(F, "state_path", lambda d: "/nonexistent/b")
    morning = dt.datetime(2026, 12, 5, 9, 0, tzinfo=F.ET)
    assert F.prescan_due("2026-12-05", morning) and not F.prescan_due("2026-12-05", morning.replace(hour=13))
