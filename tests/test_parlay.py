import json

from nbaprops.rules import parlay as PL


def test_support_labels():
    assert PL.support("over", 7.5, 6.5, 7.0, None) == "main"       # Quickley: main 6.5, proj 7 -> o7.5 (market only)
    assert PL.support("over", 9.5, 6.5, 7.0, None) is None
    assert PL.support("over", 3.5, 3.5, 3.1, "helps") == "close"
    assert PL.support("under", 8.5, 7.5, 7.0, None) == "agrees"
    assert PL.support("over", 3.5, 3.5, None, "helps") is None     # placeholder / no projection never supports


def _leg(p, g, odds, fair, sup="agrees", sam=50, dv="helps", books=8):
    return {"player": p, "market": "AST", "side": "over", "line": 3.5, "main": 3.5, "odds": odds, "fair": fair, "ev": 0.01,
            "books": books, "tip": "2026-12-15T00:00:00Z", "game": g, "proj": 4.0, "dvp": 5, "dvp_tag": dv,
            "support": sup, "sam": sam, "conf": 1.0, "score": 1}


def _iso(monkeypatch, tmp_path):
    monkeypatch.setattr(PL, "_here", lambda: str(tmp_path))


def test_boost_zero_unless_set_and_boost_alone(monkeypatch, tmp_path):
    _iso(monkeypatch, tmp_path)
    assert PL.settings("D")["boost"] == 0.0
    PL.set_day("D", 0.25, 25)
    assert PL.settings("D") == {"boost": 0.25, "cap_usd": 25.0, "unit_usd": None}
    a, b = _leg("A", "g1", 180, 1 / 2.78), _leg("B", "g2", 142, 1 / 2.40)
    d, db, p, ev, evb = PL.price([a, b], 0.25)
    assert abs(ev - 0.0156) < 0.001 and abs(evb - 0.232) < 0.002
    assert abs(PL.boost_alone(p, 0.25) - 0.25 * (1 - p)) < 1e-12       # the same parlay at exactly fair, boosted


def test_parlay_sam_uses_weakest_leg_and_agrees_only():
    a, b = _leg("A", "g1", 180, 0.36, sam=60), _leg("B", "g2", 142, 0.42, sam=35)
    s1 = PL.parlay_sam([a, b], 0.02)
    s2 = PL.parlay_sam([a, dict(b, support="main")], 0.02)
    assert abs((s1 - s2) - 10) < 0.01                                    # a market-only leg earns no projection points
    assert PL.parlay_sam([dict(a, sam=90), b], 0.02) == s1              # weakest leg, not the average


def test_leg_cap_in_top5_and_paper(monkeypatch, tmp_path):
    _iso(monkeypatch, tmp_path)
    ls = [_leg(c, f"g{i}", 150, 0.41) for i, c in enumerate("ABCDE")]
    top = PL.build("D", ls, {"boost": 0.0})
    uses = {}
    for r in top:
        for x in r["legs"]:
            uses[x["player"]] = uses.get(x["player"], 0) + 1
    assert top and max(uses.values()) <= PL.LEG_MAX_USES and all(r["stake"] == 0 for r in top)
    monkeypatch.setattr(PL, "candidates", lambda *a, **k: [dict(x, why_out="") for x in ls])
    assert PL.scan("D", [], []) == []                                    # no boost set: parlays off
    assert any("parlays off" in ln for ln in PL.note_lines("D"))
    PL.set_day("D", 0.25)
    new = PL.scan("D", [], [])
    assert new and all(r["kind"] == "top" and r["stake"] == 0 for r in new)
    assert PL.scan("D", [], []) == []


def test_pick_capped_and_logged_once(monkeypatch, tmp_path):
    _iso(monkeypatch, tmp_path)
    a, b = _leg("A", "g1", 300, 0.30), _leg("B", "g2", 300, 0.30)
    (tmp_path / "history" / "D").mkdir(parents=True)
    json.dump({"legs": [a, b], "parlays": []}, open(PL._view_path("D"), "w"))
    r = PL.pick("D", ["1", "2"], now="t")
    assert 0 < r["stake"] <= PL.PICK_CAP
    PL.set_day("D", None, 2)
    PL.set_unit(20)                                                      # $2 cap at $20/u -> 0.1u
    assert PL.pick("D", ["2", "1"], now="t", log_it=False)["stake"] <= 0.1
    PL.pick("D", ["2", "1"], now="t")
    assert len(PL.read("D")) == 1 and PL.read("D")[0]["kind"] == "pick"
    assert any("Your picks" in ln for ln in PL.note_lines("D"))


def test_grade_void_leg_and_loss(monkeypatch, tmp_path):
    from nbaprops.sources import espn as E
    _iso(monkeypatch, tmp_path)
    PL._write([{"date": "D", "kind": "top", "key": "k1", "legs": "A|AST|over|3.5|180;B|AST|over|3.5|142", "boost": 0.25,
                "stake": 0, "result": ""},
               {"date": "D", "kind": "top", "key": "k2", "legs": "A|AST|over|3.5|180;C|AST|over|3.5|150", "boost": 0,
                "stake": 0, "result": ""}])
    box = {"players": {"1": {"name": "A", "played": True, "AST": 5}, "2": {"name": "B", "played": False},
                       "3": {"name": "C", "played": True, "AST": 2}}}
    monkeypatch.setattr(E, "finals", lambda *a, **k: box)
    assert PL.grade("D", log_=lambda *a: None) == 2
    r1, r2 = PL.read("D")
    assert r1["result"] == "W" and abs(float(r1["flat_u"]) - 1.8 * 1.25) < 1e-6
    assert r2["result"] == "L"


def test_cushion_and_v1_rows_kept(monkeypatch, tmp_path):
    _iso(monkeypatch, tmp_path)
    a, b = _leg("A", "g1", 180, 1 / 2.78), _leg("B", "g2", 142, 1 / 2.40)
    r = PL.priced([a, b], {"boost": 0.25})
    assert abs(r["cushion"] - (r["ev_boost"] - r["ev_boost_alone"])) < 1e-12 and r["cushion"] > 0
    PL._write([{"date": "D", "rule": "parlay v1", "kind": "top", "key": "k", "legs": "A|AST|over|3.5|180", "result": "W",
                "flat_u": "1.8", "profit_u": "0"}])
    assert PL.record(kind="top", rule="parlay v1")["w"] == 1 and PL.record(kind="top", rule=PL.RULE)["n"] == 0


def test_reconstructed_rows_never_prove_before_tip():
    r = {"logged_at": "2026-12-14T22:36:14Z", "tip": "2026-12-15T00:00:00Z", "note": PL.RECONSTRUCTED}
    assert not PL.proven(r)
    assert PL.proven(dict(r, note=""))
    assert not PL.proven(dict(r, note="", logged_at="2026-12-15T00:05:00Z"))
