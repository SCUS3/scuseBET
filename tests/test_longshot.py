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


def _patch(monkeypatch, tmp_path, proj, dvp, ceil=2, tm=""):
    from nbaprops.pricing import projctx as P
    monkeypatch.setattr(LS, "_ledger", lambda: str(tmp_path / "ls.csv"))
    monkeypatch.setattr(LS, "_sam", lambda d, x: "")
    monkeypatch.setattr(P, "context", lambda *a: {"proj": proj, "tag": "x", "text": ""})
    monkeypatch.setattr(P, "dvp_of", lambda *a: dvp)
    monkeypatch.setattr(LS, "ceiling", lambda *a: (ceil, 10))
    monkeypatch.setattr(LS, "teammates_out", lambda *a: tm)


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


def test_ceiling_boosts_and_caps(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, 35.0, 15, ceil=0)                 # never cleared in 10: not listed
    assert LS.consider("2026-12-03", [_cand()]) == []
    _patch(monkeypatch, tmp_path, 35.0, 15, ceil=4)                 # 4 of 10 is a boost: GO without DvP help
    assert LS.consider("2026-12-03", [_cand(player="E")])[0]["status"] == "GO"
    _patch(monkeypatch, tmp_path, 35.0, 15, tm="Kyrie Irving")      # teammate out is a boost
    assert LS.consider("2026-12-03", [_cand(player="F")])[0]["status"] == "GO"
    _patch(monkeypatch, tmp_path, 35.0, 5)
    second = LS.consider("2026-12-03", [_cand(player="F", market="AST", line=9.5)])
    assert second and second[0]["status"] == "WATCH"              # one GO per player
    assert LS.consider("2026-12-03", [_cand(player="G", ev=0.30)]) == []   # stale price


def test_ceiling_counts_games(monkeypatch, tmp_path):
    import json
    from nbaprops.rules import ledger as L
    monkeypatch.setattr(L, "HERE", str(tmp_path))
    (tmp_path / "history" / "2026-12-03").mkdir(parents=True)
    logs = [{"PTS": p, "REB": 5, "AST": 5, "3PM": 1} for p in (41, 30, 45, 28, 33, 20, 25, 30, 31, 22, 50)]
    json.dump({"luka doncic": logs}, open(tmp_path / "history" / "2026-12-03" / "espn_form_2026-12-03.json", "w"))
    assert LS.ceiling("2026-12-03", "Luka Doncic", "PTS", "over", 39.5) == (2, 10)
    assert LS.ceiling("2026-12-03", "Luka Doncic", "PRA", "over", 49.5) == (2, 10)


def test_ledger_drops_other_slate_rows():
    from nbaprops.rules import ledger as L
    rows = [{"date": "2026-12-03", "tip": "2026-12-05T02:30:00Z", "player": "Stephon Castle", "market": "AST"},
            {"date": "2026-12-03", "tip": "2026-12-04T03:00:00Z", "player": "Late game", "market": "PTS"},
            {"date": "2026-12-03", "tip": "", "player": "No tip", "market": "PTS"}]
    assert [r["player"] for r in L.drop_other_slate(rows)] == ["Late game", "No tip"]


def test_candidates_listed_with_reasons(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, 25.0, 28)
    monkeypatch.setattr(LS, "_near_path", lambda d: str(tmp_path / "near.json"))
    assert LS.consider("2026-12-03", [_cand(ev=0.03), _cand(player="B"), _cand(player="C", odds=150)]) == []
    near = {r["player"]: r["why"] for r in LS.near_rows("2026-12-03")}
    assert set(near) == {"Luka Doncic", "B"}                       # +150 is not long odds: not a candidate
    assert "EV 3.0%" in near["Luka Doncic"] and "DvP hurts" in near["B"] and "from the line" in near["B"]


def test_over_600_needs_big_ev_or_dvp(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, 35.0, 15, ceil=4)                       # boost from 4/10, DvP neutral
    assert LS.consider("2026-12-03", [_cand(odds=800, ev=0.06)])[0]["status"] == "WATCH"
    assert LS.consider("2026-12-03", [_cand(player="B", odds=800, ev=0.12)])[0]["status"] == "GO"
    _patch(monkeypatch, tmp_path, 35.0, 5, ceil=4)                        # DvP helps
    assert LS.consider("2026-12-03", [_cand(player="C", odds=800, ev=0.06)])[0]["status"] == "GO"
    _patch(monkeypatch, tmp_path, 35.0, 15, ceil=4)
    assert LS.consider("2026-12-03", [_cand(player="D", odds=500, ev=0.06)])[0]["status"] == "GO"
