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
