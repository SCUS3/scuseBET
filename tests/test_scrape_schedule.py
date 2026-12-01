import datetime as dt

from nbaprops.app import firsttip as F
from nbaprops.sources import bp_scrape as S


def test_to_page_rows_sides_by_projection_and_dedupes():
    rows = S.to_page_rows([
        "Luke Kornet|SAS|SAS @ MIL|8.5|Pts|8.0|Over|27|-106|DraftKings|0",       # label says over, projection under
        "Luke Kornet|SAS|SAS @ MIL|8.5|Pts|8.0|Over|27|-106|DraftKings|0",       # duplicate row
        "Paul Reed|DET|DEN @ DET|9.5|Pts|11.0|Over|21|-178|Kalshi|1",
        "Jusuf Nurkic|UTH|PHO @ UTH|0.5|Stl|1.0|Over|15|EVEN|Underdog|0",        # steals: skipped
    ])
    assert [(r["player"], r["bp_rec_side"]) for r in rows] == [("Luke Kornet", "under"), ("Paul Reed", "over")]
    assert rows[1]["page_dtd"] is True and rows[0]["dvp_softness"] == 4


def test_firsttip_due(monkeypatch, tmp_path):
    tip = dt.datetime(2026, 12, 1, 19, 0, tzinfo=F.ET)
    monkeypatch.setattr(F, "first_tip", lambda d: (tip, True))
    monkeypatch.setattr(F, "state_path", lambda d: str(tmp_path / "primary_run.json"))
    assert F.due(dt.datetime(2026, 12, 1, 17, 30, tzinfo=F.ET))[0] is False      # 90 min before: wait
    run, _, _, start, _ = F.due(dt.datetime(2026, 12, 1, 18, 5, tzinfo=F.ET))
    assert run and start.hour == 18 and start.minute == 0                       # one hour before first tip
    (tmp_path / "primary_run.json").write_text("{}")
    assert F.due(dt.datetime(2026, 12, 1, 18, 20, tzinfo=F.ET))[0] is False      # once a day
    monkeypatch.setattr(F, "first_tip", lambda d: (dt.datetime(2026, 12, 6, 12, 0, tzinfo=F.ET), True))
    monkeypatch.setattr(F, "state_path", lambda d: str(tmp_path / "x.json"))
    assert F.due(dt.datetime(2026, 12, 6, 10, 30, tzinfo=F.ET))[3].hour == 11   # noon tip: run at 11


def test_scan_due(monkeypatch, tmp_path):
    import json
    sp = tmp_path / "primary_run.json"
    monkeypatch.setattr(F, "state_path", lambda d: str(sp))
    monkeypatch.setattr(F, "last_open_tip", lambda d: dt.datetime(2026, 12, 1, 22, 0, tzinfo=F.ET))
    now = dt.datetime(2026, 12, 1, 18, 30, tzinfo=F.ET)
    assert F.scan_due(now)[0] is False                                    # no primary run yet
    sp.write_text(json.dumps({"started": "2026-12-01T18:00:00-05:00"}))
    assert F.scan_due(now)[0] is False                                    # 30 min after the primary run
    assert F.scan_due(dt.datetime(2026, 12, 1, 18, 50, tzinfo=F.ET))[0] is True
    sp.write_text(json.dumps({"started": "2026-12-01T18:00:00-05:00", "scans": ["2026-12-01T18:50:00-05:00"]}))
    assert F.scan_due(dt.datetime(2026, 12, 1, 19, 10, tzinfo=F.ET))[0] is False
    assert F.scan_due(dt.datetime(2026, 12, 1, 22, 5, tzinfo=F.ET))[0] is False   # last game tipped
    sp.write_text(json.dumps({"started": "manual: skipped"}))
    assert F.scan_due(dt.datetime(2026, 12, 1, 20, 0, tzinfo=F.ET))[0] is False


def test_lineup_check_flags():
    from nbaprops.rules import lineupcheck as LC
    before = [{"name": "Ausar Thompson", "team": "DET", "status": ""}, {"name": "Kevin Huerter", "team": "DET", "status": ""},
              {"name": "Jayson Tatum", "team": "BOS", "status": ""}]
    now = [{"name": "Ausar Thompson", "team": "DET", "status": ""}, {"name": "Kevin Huerter", "team": "DET", "status": "Out"},
           {"name": "Jayson Tatum", "team": "BOS", "status": "Ques"}]
    bets = [{"player": "Ausar Thompson", "market": "AST", "side": "under", "line": 5.5, "stake": 0.2, "team": "DET"},
            {"player": "Jayson Tatum", "market": "PTS", "side": "over", "line": 24.5, "stake": 0.4, "team": "BOS"}]
    res = {r["player"]: r["flags"] for r in LC.check("2026-11-30", now_rw=now, before_rw=before, bets=bets)}
    assert "teammate out: Kevin Huerter" in res["Ausar Thompson"][0] and "hurts an under" in res["Ausar Thompson"][0]
    assert res["Jayson Tatum"] == ["player now Questionable"]


def test_lineup_check_flags_out_player_without_change():
    from nbaprops.rules import lineupcheck as LC
    rw = [{"name": "Aaron Gordon", "team": "DEN", "status": "Out"}]
    bets = [{"player": "Aaron Gordon", "market": "AST", "side": "over", "line": 2.5, "stake": 0.59, "team": "DEN"}]
    res = LC.check("2026-11-30", now_rw=rw, before_rw=rw, bets=bets)
    assert res and res[0]["flags"][0] == "player Out"


def test_monthly_bounds_and_md():
    from nbaprops.output import site as SITE
    from nbaprops.rules import monthly as M
    assert M.bounds("2026-11") == ("2026-11-01", "2026-11-30", "2026-12-01")
    assert M.bounds("2027-02")[1] == "2027-02-28"
    html = SITE._md_html("# T\n\n| A | B |\n| --: | :- |\n| 1 | **x** |\n\n- one\n- two")
    assert "<h2>T</h2>" in html and "<td><b>x</b></td>" in html and html.count("<li>") == 2


def test_earlier_complete_scrape(tmp_path, monkeypatch):
    import json
    meta = tmp_path / "meta.json"
    monkeypatch.setattr(S, "_paths", lambda d: (str(tmp_path / "rows.txt"), str(meta)))
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    meta.write_text(json.dumps({"total": 880, "on_page": 870, "scraped_at": now, "source": "chrome"}))
    assert S.earlier_complete("2026-12-01")["source"] == "chrome"
    meta.write_text(json.dumps({"total": 880, "on_page": 500, "scraped_at": now}))
    assert S.earlier_complete("2026-12-01") is None              # incomplete: not reused


def test_early_due(monkeypatch, tmp_path):
    monkeypatch.setattr(F, "early_path", lambda d: str(tmp_path / "early_run.json"))
    monkeypatch.setattr(F, "first_tip", lambda d: (dt.datetime(2026, 12, 2, 19, 0, tzinfo=F.ET), True))
    assert F.early_due(dt.datetime(2026, 12, 2, 11, 50, tzinfo=F.ET))[0] is False      # before noon
    assert F.early_due(dt.datetime(2026, 12, 2, 12, 5, tzinfo=F.ET))[0] is True
    monkeypatch.setattr(F, "first_tip", lambda d: (dt.datetime(2026, 12, 6, 13, 0, tzinfo=F.ET), True))
    assert F.early_due(dt.datetime(2026, 12, 6, 12, 5, tzinfo=F.ET))[0] is False      # 1 PM tip: primary covers it
    (tmp_path / "early_run.json").write_text("{}")
    monkeypatch.setattr(F, "first_tip", lambda d: (dt.datetime(2026, 12, 2, 19, 0, tzinfo=F.ET), True))
    assert F.early_due(dt.datetime(2026, 12, 2, 13, 0, tzinfo=F.ET))[0] is False      # once a day


def test_fallback_shift_and_dk_two_way():
    from nbaprops.pricing import fallback as FB
    assert abs(FB._shift(0.5, 20.5, 20.5) - 0.5) < 1e-9
    assert FB._shift(0.5, 19.5, 20.5) < 0.5 < FB._shift(0.5, 21.5, 20.5)          # higher line -> lower over chance
    raw = [{"player_name": "VJ Edgecombe", "market_type": "player_points_+_rebounds", "selection_type": "over", "line": 19.5, "odds_american": -110},
           {"player_name": "VJ Edgecombe", "market_type": "player_points_+_rebounds", "selection_type": "under", "line": 19.5, "odds_american": -110},
           {"player_name": "Only Over", "market_type": "player_points", "selection_type": "over", "line": 9.5, "odds_american": 120}]
    dk = FB.dk_two_way(raw)
    assert list(dk) == [("vj edgecombe", "P+R", 19.5)] and abs(dk[("vj edgecombe", "P+R", 19.5)] - 0.5) < 1e-9
