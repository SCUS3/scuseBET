from nbaprops.rules import doubledouble as DD


def test_fair_excludes_fanduel_and_one_sided():
    prices = {"CONSENSUS": ["+320", "-524"], "FanDuel": ["+400", None], "DraftKings": ["+279", None],
              "BetMGM": ["+360", "-550"], "Hard Rock": ["+350", "-500"], "theScore Bet": ["+360", "-700"]}
    p, n = DD.fair_yes(prices)
    assert n == 3 and 0.15 < p < 0.21


def test_is_dd():
    assert DD.is_dd({"PTS": 20, "REB": 11, "AST": 3, "STL": 1, "BLK": 0})
    assert not DD.is_dd({"PTS": 20, "REB": 9, "AST": 9, "STL": None, "BLK": None})
    assert DD.is_dd({"PTS": 8, "REB": 12, "AST": 2, "STL": 0, "BLK": 10})


def test_key_matches_abbreviated_names():
    assert DD.key("T. Maxey") == DD.key("Tyrese Maxey")
    assert DD.key("S. Gilgeous-Alexander") == DD.key("Shai Gilgeous-Alexander")


def test_evaluate_qualifies_only_pregame(monkeypatch):
    monkeypatch.setattr(DD, "_projections", lambda d: {})
    monkeypatch.setattr(DD, "_sam", lambda d, x: "")
    pr = {"FanDuel": ["+500", "-800"], "BetMGM": ["+360", "-550"], "Hard Rock": ["+350", "-500"],
          "theScore Bet": ["+360", "-700"]}
    rows = [{"player": "A. One", "teampos": "PHI - G", "game": "X at Y", "status": "7:00 PM", "prices": pr},
            {"player": "B. Two", "teampos": "PHI - G", "game": "X at Y", "status": "LIVE Q2", "prices": pr}]
    ev = DD.evaluate("2026-12-02", rows)
    yes = {e["player"]: e for e in ev if e["side"] == "yes"}
    assert yes["A. One"]["qualifies"] and yes["A. One"]["stake"] > 0
    assert not yes["B. Two"]["qualifies"]
