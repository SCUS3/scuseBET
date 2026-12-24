"""12/14 (owner): nightly learns feed, public-safe, with a 'Grading delayed' entry when grading fails."""
import datetime as dt

from nbaprops.rules import learns_feed as LF


def test_public_filter_drops_private_lines():
    keep = LF.public(["Market edge 24 → 0", "owner placed 2u on X", "boost cap $25", "unit_usd 10", "you should bet",
                      "BET: +EV only reached 100 graded picks", "pasted from CNO"])
    assert keep == ["Market edge 24 → 0", "BET: +EV only reached 100 graded picks"]


def test_grading_failed_entry_says_delayed(monkeypatch):
    monkeypatch.setattr(LF, "fixes", lambda d: [])
    e = LF.write("2026-12-13", grading_ok=False)
    assert e["grading"] == "delayed" and e["results"] == [] and e["notes"][0].startswith("Grading delayed")
    assert any(x["date"] == "2026-12-13" and x["grading"] == "delayed" for x in LF.load()) and LF.lines(e)[0] == "- **Grading delayed**"


def test_site_shows_grading_delayed(monkeypatch):
    from nbaprops.output import site_data as SD
    monkeypatch.setattr(LF, "load", lambda: [{"date": "2026-12-13", "grading": "delayed"}])
    assert "2026-12-13" in SD._grading_delayed("2026-12-14")
    monkeypatch.setattr(LF, "load", lambda: [{"date": "2026-12-13", "grading": "ok"}])
    assert SD._grading_delayed("2026-12-14") == ""


def test_feed_entries_are_public_safe():
    import re
    for e in LF.load():
        for k in ("weights", "versions", "milestones", "results", "fixes", "notes"):
            for t in e.get(k) or []:
                assert not re.search(r"\$\s?\d|unit_usd|placed|owner|paste|Tonight's bets|Your rule", t, re.I), t


def test_public_names_replace_internal_ones():
    assert LF.public(["Tonight's bets: 4-3", "Your rule: CNO +EV + BP agrees: 0-1"]) == ["The staked list: 4-3", "Sam's rule: 0-1"]
