import json

import pytest

from nbaprops.pricing import projctx as P
from nbaprops.pricing import samscore as SS
from nbaprops.rules import ledger as L


OLD_W = {"edge": 30, "quality": 10, "bp": 20, "dvp": 10, "move": 10, "role": 10, "form": 5, "consensus": 5, "threes": 0}


@pytest.fixture
def env(monkeypatch):
    st = {"ctx": {"tag": "agrees", "proj": 5.0, "gap": 2.5}, "board": {}, "ua": {}, "cno": {}, "proven": set()}
    monkeypatch.setattr(P, "context", lambda d, pl, m, s, ln: dict(st["ctx"], text=""))
    monkeypatch.setattr(SS, "board_row", lambda d, pl, m: st["board"])
    monkeypatch.setattr(SS, "stores", lambda d: (st["ua"], st["cno"]))
    monkeypatch.setattr(SS, "_proven_today", lambda d, RP: st["proven"])
    monkeypatch.setattr(SS.C, "SAM_WEIGHTS", OLD_W)                # these tests pin the original 8 parts
    monkeypatch.setattr(SS, "context_parts", lambda *a: {})
    monkeypatch.setattr(SS, "active_weights", lambda: SS.C.SAM_WEIGHTS)
    return st


def row(**kw):
    return dict({"date": "2026-11-24", "player": "Jalen Brunson", "market": "3PM", "side": "over", "line": "2.5",
                 "entry_price": "-110", "entry_ev": "0.06", "entry_sources": "8", "cno_ev": "0.01", "strategy": "bet_only"}, **kw)


def test_full_marks_and_parts(env):
    env["board"] = {"dvp_softness": "3", "starter": "True", "lineup": "expected", "tm_out": "1", "form_rate": "0.65",
                    "rec_side": "over", "line": "2.5", "injury": ""}
    env["ua"] = {"Jalen Brunson|3PM|over|2.5": {"ev": 0.05, "exchange": True, "entry_at": "2026-11-24T20:00:00Z", "line": 2.5,
                                                "entry_price": 120, "player": "Jalen Brunson", "market": "3PM", "side": "over"}}
    env["cno"] = {"Jalen Brunson|3PM|over|2.5": {"ev": 0.02, "seen": 2}}
    env["proven"] = {("jalen brunson", "3PM", "over")}
    s = SS.score(row())                                             # price -110 vs first seen +120: moved toward the over
    assert s["parts"] == {"edge": 30, "quality": 10, "bp": 20, "dvp": 10, "move": 10, "role": 10, "form": 5, "consensus": 5, "threes": 0}
    assert s["score"] == 100 and s["tier"] == "A" and s["flags"] == []


def test_levels_and_penalties(env):
    env["board"] = {"dvp_softness": "8", "starter": "False", "lineup": "expected", "tm_out": "0", "form_rate": "0.55",
                    "rec_side": "under", "line": "2.5", "injury": "DTD"}          # our over: form 45% -> 0
    env["ctx"] = {"tag": "lean agrees", "proj": 25.0, "gap": 0.5}
    s = SS.score(row(market="PTS", line="24.5", entry_ev="0.03", entry_sources="4", cno_ev="", entry_price="+210"))
    p = s["parts"]
    assert (p["edge"], p["quality"], p["bp"], p["dvp"], p["move"], p["role"], p["form"]) == (15, 0, 8, 6, 5, 0, 0)
    assert set(s["penalties"]) == {"long_odds", "dtd"} and s["score"] == 34 - 20 and s["tier"] == "paper"


def test_missing_data_is_neutral_and_tagged(env):
    env["ctx"] = {"tag": "none", "proj": None, "gap": None}
    s = SS.score(row(entry_ev="0.06", entry_sources="3", cno_ev=""))               # no board row: no DvP, role, form
    p = s["parts"]
    assert (p["bp"], p["dvp"], p["role"], p["form"]) == (4, 3, 3, 2)
    assert "partial data" in s["flags"] and s["score"] == 30 + 4 + 3 + 5 + 3 + 2


def test_outlier_and_unverified_penalties(env):
    s = SS.score(row(entry_ev="0.15", entry_sources="3"), unverified=True)
    assert {"outlier", "unverified"} <= set(s["penalties"])


def test_movement_directions():
    assert SS.movement("over", (9.5, -110), (10.5, -110)) == "toward"
    assert SS.movement("under", (9.5, -110), (10.5, -110)) == "against"
    assert SS.movement("under", (9.5, -110), (9.5, -130)) == "toward"
    assert SS.movement("over", (9.5, -110), (9.5, -112)) == "none"


def test_score_entry_frozen_at_first_write(env, monkeypatch, tmp_path):
    monkeypatch.setattr(L, "LEDGER", str(tmp_path / "ledger.csv"))
    r = row(odds="-110", oa_ev="0.06", sources="8", pulled_at="2026-11-24T22:00:00Z")
    L._write(L.LEDGER, [r], L.LEDGER_FIELDS)
    first = (r["score_entry"], r["score_parts"])
    assert first[0] not in (None, "") and json.loads(first[1])["edge"] == 30
    env["ctx"] = {"tag": "disagrees", "proj": 1.0, "gap": -1.5}                     # later: BettingPros flips
    rows = L._read(L.LEDGER)
    L._write(L.LEDGER, rows, L.LEDGER_FIELDS)
    again = L._read(L.LEDGER)[0]
    assert (float(again["score_entry"]), again["score_parts"]) == (float(first[0]), first[1])   # never rescored
    assert SS.score(again)["parts"]["bp"] == 0                                                   # the latest score moves


def test_bp_scaled_by_gap_in_sd_for_3pm(env):
    env["ctx"] = {"tag": "agrees", "proj": 4.0, "gap": 1.5}         # SD = 1.1 * sqrt(4) = 2.2 -> 1.5 / 2.2 = 0.68 of 20
    assert SS.score(row())["parts"]["bp"] == 13.6


def test_adapt_shrinks_toward_fit_without_sign_flips(monkeypatch):
    import random
    from nbaprops.pricing import samfit as SF
    random.seed(1)
    rows = []
    for _i in range(300):                                  # DvP hurts results, line movement helps
        x = [random.random() for _ in SS.PARTS]
        z = 1.5 * (x[SS.PARTS.index("move")] - 0.5) - 1.5 * (x[SS.PARTS.index("dvp")] - 0.5)
        y = 1.0 if random.random() < 1 / (1 + 2.718 ** -z) else 0.0
        rows.append({"x": x, "y": y, "w": 1.0, "nv": 0.5, "score": 50, "date": "2026-11-24"})
    monkeypatch.setattr(SF, "dataset", lambda fd_only=True, version=None: rows)
    import tempfile
    from nbaprops.rules import ledger as L
    monkeypatch.setattr(L, "HERE", tempfile.mkdtemp())
    from nbaprops.rules import learns as _LR
    monkeypatch.setattr(_LR, "HIST", str(__import__("pathlib").Path(L.HERE) / "hist.json"))
    monkeypatch.setattr(SS, "rescore_summary", lambda: {})
    for night in ("2026-12-14", "2026-12-15"):                # 12/14: 95% CI must exclude 0 three nights in a row
        SF.adapt(write=True, date=night)
    res = SF.adapt(write=True, date="2026-12-16")
    w = res["weights"]
    assert 0 <= w["dvp"] < SS.C.SAM_WEIGHTS["dvp"] and w["move"] > SS.C.SAM_WEIGHTS["move"]
    assert 0 < res["s"] < 1
    # 12/14: no rescale; parts that didn't move keep their hand-set value (no points handed between parts)
    assert all(w[p] == float(SS.C.SAM_WEIGHTS[p]) for p in SS.PARTS if p not in res["moved"])


def test_score_label_format():
    assert SS.label(51.2, "C") == "51.2 (C)" and SS.label(51, None) == "51 (C)" and SS.label(44.4) == "44.4 (Bench)"
    assert SS.label(None) == "" and SS.label_row({"score_entry": "80", "score_tier": "A"}) == " | Sam 80 (A)"


def test_learned_rescores_frozen_fractions_with_current_weights():
    import json
    from nbaprops import config as C
    from nbaprops.pricing import samscore as SS
    fr = {k: 0.0 for k in C.SAM_WEIGHTS}
    fr.update(edge=1.0, bp=0.5)
    row = {"date": "2026-11-27", "score_fracs": json.dumps(fr), "score_flags": "long_odds"}
    w = dict(C.SAM_WEIGHTS, edge=20.0, bp=16.0)
    assert SS.learned(row, w) == 20.0 + 8.0 - 10          # edge full + half of BP, minus the long-odds penalty
    old = {"date": "2026-11-20", "score_parts": json.dumps({"edge": 15.0, "bp": 20.0}), "score_flags": ""}
    assert SS.learned(old, dict(C.SAM_WEIGHTS, edge=20.0, bp=10.0)) == 10.0 + 10.0   # parts / hand weights x new weights
    assert SS.learned({"date": "2026-11-27"}) is None


def test_context_parts_12_04():
    assert SS.price_part(150) == 0.5 or SS.band_active()                # neutral until every bucket has 100 graded bets
    assert SS.script_part("over", -3) == 1.0 and SS.script_part("over", 12) == 0.0 and SS.script_part("under", 12) == 1.0
    assert SS.script_part("over", 12, avg_min=18) == 1.0                # bench players gain minutes in blowouts
    assert SS.total_part("over", 240) == 1.0 and SS.total_part("under", 210) == 1.0
    assert SS.minutes_part("over", (34, 33, 2)) == 1.0 and SS.minutes_part("over", (20, 27, 4)) == 0.0
    assert SS.minutes_part("under", (20, 27, 4)) == 1.0
    assert SS.rest_part("over", "b2b") == 0.0 and SS.rest_part("under", "b2b") == 1.0 and SS.rest_part("over", "3in4") == 0.5


def test_context_missing_is_neutral(monkeypatch):
    from nbaprops.sources import gamectx as G
    monkeypatch.setattr(G, "lines", lambda *a, **k: {})
    monkeypatch.setattr(G, "rest", lambda *a, **k: {})
    monkeypatch.setattr(G, "minutes", lambda *a: None)
    miss = []
    out = SS.context_parts("2026-11-24", "X", "PTS", "over", 150, {"team": "BOS"}, miss)
    assert out == {"price": 0.5, "script": 0.5, "total": 0.5, "minutes": 0.5, "rest": 0.5, "oppdef": 0.5}
    assert miss == ["script", "total", "minutes", "rest", "oppdef"]
    assert sum(SS.C.SAM_WEIGHTS.values()) == 100


def test_price_band_curve_when_active(monkeypatch):
    st = {b: (120, roi) for (b, _, _), roi in zip(SS.PRICE_BUCKETS, (0.0, -0.2, 0.0, 0.2, 0.05, -0.1))}
    monkeypatch.setattr(SS, "price_band_stats", lambda: st)
    assert SS.band_active()
    assert SS.price_part(150) > SS.price_part(-130)                     # smooth curve from bucket ROI
    assert abs(SS.price_part(-101) - SS.price_part(100)) < 0.3          # no cliff at even money


def test_adapt_error_fails_loudly_and_leaves_weights_unchanged(monkeypatch, tmp_path):
    import json
    import pytest
    from nbaprops.pricing import samfit as SF
    from nbaprops.rules import ledger as L
    monkeypatch.setattr(L, "HERE", str(tmp_path))
    from nbaprops.rules import learns as _LR
    monkeypatch.setattr(_LR, "HIST", str(tmp_path / "hist.json"))
    p = tmp_path / "sam_weights.json"
    p.write_text(json.dumps({"weights": dict(SS.C.SAM_WEIGHTS)}))
    before = p.read_text()

    def boom(*a, **k):
        raise NameError("name 'adapt_live' is not defined")
    monkeypatch.setattr(SF, "dataset", boom)
    with pytest.raises(SF.AdaptError):
        SF.adapt(write=True)
    assert p.read_text() == before
    rows = [{"x": [0.5] * len(SS.PARTS), "y": 1.0, "w": 1.0, "nv": 0.5, "score": 50, "date": "2026-11-24"}] * 40
    monkeypatch.setattr(SF, "dataset", lambda **k: rows)
    monkeypatch.setattr(SF, "fit", lambda *a, **k: {"coef": [float("nan")] * len(SS.PARTS), "se": [0.0001] * len(SS.PARTS)})
    with pytest.raises(SF.AdaptError):
        SF.adapt(write=True)                              # NaN weights: refused, nothing written
    assert p.read_text() == before


def test_one_part_moving_never_takes_points_from_another():
    """12/12: edge's 24 points went to form (4 -> 28) through the old rescale."""
    import inspect
    from nbaprops.pricing import samfit as SF
    assert "total - fixed" not in inspect.getsource(SF._adapt)
