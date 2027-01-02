"""1/2: the 1/1 slate stayed ungraded and the feed read "ok" (the nightly grades only yesterday; a run that graded
nothing still exited 0)."""
import csv

from nbaprops.app import props as P
from nbaprops.grading import grade as G
from nbaprops.rules import ledger as L


def test_grading_failed_only_when_nothing_graded_and_picks_pending():
    assert P.grading_failed(0, 15)
    assert not P.grading_failed(3, 2)      # partial grade is still progress
    assert not P.grading_failed(0, 0)      # no picks that night


def test_open_pick_dates_lists_recent_nights_with_open_picks(tmp_path, monkeypatch):
    path = tmp_path / "ledger.csv"
    rows = [{"date": "2026-12-28", "result": ""}, {"date": "2026-12-31", "result": "W"},
            {"date": "2027-01-01", "result": ""}, {"date": "2027-01-01", "result": "L"},
            {"date": "2027-01-02", "result": ""}]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "result"])
        w.writeheader()
        w.writerows(rows)
    monkeypatch.setattr(L, "LEDGER", str(path))
    assert G.open_pick_dates("2027-01-02") == ["2027-01-01"]          # 12/28 is outside 3 days; 1/2 is tonight's own grade
    assert G.open_pick_dates("2027-01-02", days=5) == ["2026-12-28", "2027-01-01"]
