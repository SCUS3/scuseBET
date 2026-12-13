from nbaprops.pricing import projctx
from nbaprops.rules import livepastes as LP


def test_derived_proj_from_combos(monkeypatch):
    idx = {("jayson tatum", "P+A"): {"bp_proj": "32"}, ("jayson tatum", "AST"): {"bp_proj": "7"}}
    monkeypatch.setattr(projctx, "load", lambda d: (idx, {"PTS", "P+A", "AST"}, "?"))
    assert LP.derived_proj("2026-12-05", "Jayson Tatum", "PTS") == 25.0
    assert LP.derived_proj("2026-12-05", "Jayson Tatum", "REB") is None


def test_state_at_counts_fouls_margin(monkeypatch):
    j = {"boxscore": {"players": [{"statistics": [{"athletes": [{"athlete": {"id": "1", "displayName": "A B"}}]}]}]},
         "plays": [{"wallclock": "2026-12-06T01:00:00Z", "period": {"number": 2}, "clock": {"displayValue": "5:00"},
                    "homeScore": 50, "awayScore": 44, "type": {"text": "Shooting Foul"}, "participants": [{"athlete": {"id": "1"}}]},
                   {"wallclock": "2026-12-06T01:01:00Z", "period": {"number": 2}, "clock": {"displayValue": "4:40"},
                    "homeScore": 50, "awayScore": 44, "type": {"text": "Offensive Foul Turnover"}, "participants": [{"athlete": {"id": "1"}}]},
                   {"wallclock": "2026-12-06T02:00:00Z", "period": {"number": 3}, "clock": {"displayValue": "1:00"},
                    "homeScore": 70, "awayScore": 50, "type": {"text": "Personal Foul"}, "participants": [{"athlete": {"id": "1"}}]}]}
    monkeypatch.setattr(LP, "_summary", lambda gid: j)
    s = LP.state_at("g", "2026-12-06T01:30:00Z")
    assert s["period"] == 2 and s["margin"] == 6 and s["pf"] == {"a b": 1}


def test_screener_drops_tomorrow_rows():
    from nbaprops.rules import screener as S
    assert S._other_day(S._when("Tomorrow at 7:00 PM", "2026-12-07"), "2026-12-07")
    assert not S._other_day(S._when("Today at 10:30 PM", "2026-12-07"), "2026-12-07")
    assert not S._other_day(None, "2026-12-07")


def test_canonical_names_uses_board_spelling(monkeypatch):
    from nbaprops.rules import ledger as L
    monkeypatch.setattr(L, "board_names", lambda d: {"wendell carter": "Wendell Carter Jr."})
    rows = L.canonical_names([{"date": "2026-12-12", "player": "Wendell Carter"}, {"date": "2026-12-12", "player": "Naz Reid"}])
    assert [r["player"] for r in rows] == ["Wendell Carter Jr.", "Naz Reid"]
