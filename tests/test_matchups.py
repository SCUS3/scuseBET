from nbaprops.rules import matchups as M


def test_parts():
    assert M.script_f(-2.5) == 1.0 and M.script_f(8) == 0.5 and M.script_f(14) == 0.0
    assert M.total_f(240) == 1.0 and M.total_f(205) == 0.0
    assert sum(M.WEIGHTS.values()) == 100 and M._wpct("15-5") == 0.75 and M._wpct(None) is None
