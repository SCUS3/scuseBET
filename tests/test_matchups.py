from nbaprops.rules import matchups as M


def test_parts():
    assert M.script_f(0) == 1.0 and 0.3 < M.script_f(12) < 0.4 and M.script_f(-12) == M.script_f(12)
    assert round(M.win_prob(-6), 2) == 0.69 and M.quality_f(10, 10) > 0.8 and M.quality_f(-15, 15) < 0.05 and 0.4 < M.quality_f(6, -6) < 0.5
    st = {t: {"w": w, "l": 20 - w, "diff": 0, "seed": s, "conf": "E"} for s, (t, w) in enumerate(
        [("A", 16), ("B", 15), ("C", 14), ("D", 13), ("E", 12), ("F", 11), ("G", 10), ("H", 9), ("I", 8), ("J", 7), ("K", 2)], 1)}
    assert M.importance_f(st, "F") > M.importance_f(st, "A")          # 6th seed line vs. a team 5 games clear
    assert M.total_f(240) == 1.0 and M.total_f(205) == 0.0
    assert sum(M.WEIGHTS.values()) == 100 and M._wpct("15-5") == 0.75 and M._wpct(None) is None


def test_game_importance_flags():
    st = {"SA": {"w": 18, "l": 4, "diff": 9, "seed": 1, "conf": "W"}, "BKN": {"w": 5, "l": 17, "diff": -9, "seed": 15, "conf": "E"},
          "DAL": {"w": 11, "l": 11, "diff": 0, "seed": 9, "conf": "W"}, "HOU": {"w": 12, "l": 10, "diff": 1, "seed": 8, "conf": "W"}}
    st.update({f"W{i}": {"w": 20 - i, "l": 2 + i, "diff": 0, "seed": i, "conf": "W"} for i in (2, 3, 4, 5, 6, 7, 10, 11, 12)})
    mis, fl = M.game_importance(st, "SA", "BKN")
    even, fl2 = M.game_importance(st, "HOU", "DAL")
    assert any("Mismatch: SA" in f and "(info)" in f for f in fl) and even > mis
    assert "Rivalry (info)" in fl2 and "Even records" in fl2


def test_importance_ramps_with_season():
    early = {f"T{i}": {"w": 11, "l": 11, "diff": 0, "seed": i, "conf": "W"} for i in range(1, 16)}
    late = {k: dict(v, w=35, l=35) for k, v in early.items()}
    assert M.season_weight(early) < 0.35 and M.season_weight(late) == 1.0
    assert M.game_importance(early, "T6", "T7")[0] < M.game_importance(late, "T6", "T7")[0]


def test_display_only():
    import pathlib
    root = pathlib.Path(M.__file__).resolve().parents[1]
    users = [p for p in root.rglob("*.py") if "matchups" in p.read_text() and p.name != "matchups.py"]
    assert {p.name for p in users} <= {"dashboard.py", "note.py", "site.py", "site_data.py"}   # display only: never scoring, trimming or qualification
