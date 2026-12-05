from nbaprops.rules import matchups as M


def test_parts():
    assert M.script_f(0) == 1.0 and 0.3 < M.script_f(12) < 0.4 and M.script_f(-12) == M.script_f(12)
    assert round(M.win_prob(-6), 2) == 0.69 and M.quality_f(10, 10) > 0.9 and M.quality_f(-12, 12) < 0.05
    st = {t: {"w": w, "l": 20 - w, "diff": 0, "seed": s, "conf": "E"} for s, (t, w) in enumerate(
        [("A", 16), ("B", 15), ("C", 14), ("D", 13), ("E", 12), ("F", 11), ("G", 10), ("H", 9), ("I", 8), ("J", 7), ("K", 2)], 1)}
    assert M.importance_f(st, "F") > M.importance_f(st, "A")          # 6th seed line vs. a team 5 games clear
    assert M.total_f(240) == 1.0 and M.total_f(205) == 0.0
    assert sum(M.WEIGHTS.values()) == 100 and M._wpct("15-5") == 0.75 and M._wpct(None) is None
