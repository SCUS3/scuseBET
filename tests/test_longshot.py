from nbaprops.rules import longshot as LS


def test_proj_close_is_side_aware():
    assert LS.proj_close("over", 40.0, 34.0)[0]            # Luka 40+ with a 34 projection: 15% short, close
    assert not LS.proj_close("over", 10.5, 6.0)[0]         # Morant AST 10.5 vs 6.0: far
    assert LS.proj_close("under", 10.0, 11.5)[0]
    assert not LS.proj_close("over", 9.5, None)[0]


def _cand(**k):
    c = {"player": "Luka Doncic", "market": "PTS", "side": "over", "line": 39.5, "odds": 379, "ev": 0.08,
         "fair": 0.225, "books": 5, "tip": "", "game": "X @ Y", "source": "CNO screener"}
    c.update(k)
    return c


def _patch(monkeypatch, tmp_path, proj, dvp):
    from nbaprops.pricing import projctx as P
    monkeypatch.setattr(LS, "_ledger", lambda: str(tmp_path / "ls.csv"))
    monkeypatch.setattr(LS, "_sam", lambda d, x: "")
    monkeypatch.setattr(P, "context", lambda *a: {"proj": proj, "tag": "x", "text": ""})
    monkeypatch.setattr(P, "dvp_of", lambda *a: dvp)


def test_go_needs_dvp_help_watch_when_neutral(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, 35.0, 5)
    new = LS.consider("2026-12-03", [_cand()])
    assert new[0]["status"] == "GO" and 0 < new[0]["stake"] <= LS.LONG_CAP
    _patch(monkeypatch, tmp_path, 35.0, 15)
    assert LS.consider("2026-12-03", [_cand(player="B")])[0]["status"] == "WATCH"
    _patch(monkeypatch, tmp_path, 35.0, 28)                 # DvP hurts: not listed
    assert LS.consider("2026-12-03", [_cand(player="C")]) == []
    _patch(monkeypatch, tmp_path, 25.0, 5)                  # projection far from the line: not listed
    assert LS.consider("2026-12-03", [_cand(player="D")]) == []


def test_filters_and_dedupe(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, 35.0, 5)
    assert LS.consider("2026-12-03", [_cand(odds=150), _cand(odds=1500), _cand(ev=0.03), _cand(books=3)]) == []
    assert len(LS.consider("2026-12-03", [_cand()])) == 1
    assert LS.consider("2026-12-03", [_cand(odds=400)]) == []      # same prop again: kept once
    assert len(LS.read("2026-12-03")) == 1


def test_grade_combo(monkeypatch, tmp_path):
    from nbaprops.sources import espn as E
    _patch(monkeypatch, tmp_path, 45.0, 5)
    LS.consider("2026-12-03", [_cand(market="PRA", line=49.5)])
    monkeypatch.setattr(E, "finals", lambda *a, **k: {"players": {"1": {"name": "Luka Doncic", "played": True,
                                                                         "PTS": 45, "REB": 8, "AST": 6}}})
    assert LS.grade("2026-12-03") == 1
    r = LS.read("2026-12-03")[0]
    assert r["result"] == "W" and r["actual"] == "59" and float(r["flat_u"]) > 3
