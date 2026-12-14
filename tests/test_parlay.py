from nbaprops.rules import parlay as PL


def test_support_main_line_stretch():
    assert PL.support("over", 7.5, 6.5, 7.0, None) == "main"       # Quickley: main 6.5, proj 7 -> o7.5 is a fair stretch
    assert PL.support("over", 8.0, 6.5, 7.0, None) == "main"       # o8 still within 15% of 7
    assert PL.support("over", 9.5, 6.5, 7.0, None) is None         # too far past the projection
    assert PL.support("over", 3.5, 3.5, 3.0, None) is None         # Bridges: projection under the main, DvP neutral
    assert PL.support("over", 3.5, 3.5, 3.1, "helps") == "close"   # short of the line but DvP helps
    assert PL.support("under", 8.5, 7.5, 7.0, None) == "agrees"
    assert PL.support("over", 3.5, 3.5, None, "helps") is None


def _leg(p, g, odds, fair, sup="agrees", sam=50, dv="helps"):
    return {"player": p, "market": "AST", "side": "over", "line": 3.5, "main": 3.5, "odds": odds, "fair": fair, "ev": 0.01,
            "tip": "2026-12-15T00:00:00Z", "game": g, "proj": 4.0, "dvp": 5, "dvp_tag": dv, "support": sup, "sam": sam, "score": 1}


def test_boost_math_and_different_games(monkeypatch, tmp_path):
    a, b, c = _leg("A", "g1", 180, 1 / 2.78), _leg("B", "g2", 142, 1 / 2.40), _leg("C", "g1", 150, 0.41)
    d, db, p, ev, evb = PL.price([a, b], 0.25)
    assert abs(ev - 0.0156) < 0.001 and abs(evb - 0.232) < 0.002   # +1.6% unboosted, about +23% with a 25% boost
    out = PL.build("2026-12-14", [a, b, c], 0.25)
    assert out and all(len({x["game"] for x in r["legs"]}) == len(r["legs"]) for r in out)
    monkeypatch.setattr(PL, "_ledger", lambda: str(tmp_path / "p.csv"))
    monkeypatch.setattr(PL, "_view_path", lambda d: str(tmp_path / "v.json"))
    monkeypatch.setattr(PL, "legs", lambda *x: [a, b, c])
    assert len(PL.scan("2026-12-14", [], [])) == len(out)
    assert PL.scan("2026-12-14", [], []) == []                     # logged once per day


def test_grade_void_leg_and_loss(monkeypatch, tmp_path):
    from nbaprops.sources import espn as E
    monkeypatch.setattr(PL, "_ledger", lambda: str(tmp_path / "p.csv"))
    PL._write([{"date": "D", "key": "k1", "legs": "A|AST|over|3.5|180;B|AST|over|3.5|142", "boost": 0.25, "stake": 0.2,
                "result": ""},
               {"date": "D", "key": "k2", "legs": "A|AST|over|3.5|180;C|AST|over|3.5|150", "boost": 0.25, "stake": 0.2,
                "result": ""}])
    box = {"players": {"1": {"name": "A", "played": True, "AST": 5}, "2": {"name": "B", "played": False},
                       "3": {"name": "C", "played": True, "AST": 2}}}
    monkeypatch.setattr(E, "finals", lambda *a, **k: box)
    assert PL.grade("D", log_=lambda *a: None) == 2
    r1, r2 = PL.read("D")
    assert r1["result"] == "W" and abs(float(r1["flat_u"]) - 1.8 * 1.25) < 1e-6   # B void: A alone at +180, boosted
    assert r2["result"] == "L"


def test_pick_by_leg_number(monkeypatch, tmp_path):
    import json
    a, b = _leg("A", "g1", 180, 1 / 2.78), _leg("B", "g2", 142, 1 / 2.40)
    monkeypatch.setattr(PL, "_ledger", lambda: str(tmp_path / "p.csv"))
    monkeypatch.setattr(PL, "_view_path", lambda d: str(tmp_path / "v.json"))
    json.dump({"boost": 0.25, "legs": [a, b], "parlays": []}, open(tmp_path / "v.json", "w"))
    r = PL.pick("D", ["1", "2"], now="t")
    assert r["odds"] == 578 and abs(r["ev_boost"] - 0.232) < 0.002
    assert PL.read("D")[0]["key"].startswith("PICK: ")
    PL.pick("D", ["2", "1"], now="t")
    assert len(PL.read("D")) == 1                                  # same legs: logged once
    assert any("Your picks" in ln for ln in PL.note_lines("D"))
