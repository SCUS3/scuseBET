"""12/22: a scrape or double-double line printed while a close run is open belongs to the open primary run."""
import nbaprops.output.status as S


def test_double_double_line_goes_to_primary_not_close(tmp_path, monkeypatch):
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "pregame.log").write_text("\n".join([
        "=== pregame primary 2026-12-21 (Mon Dec 21 18:09:00 EST 2026) ===",
        "Scrape 2026-12-21: page total 1178, loaded 1178 (complete), 948 usable",
        "=== pregame close 2026-12-21 (Mon Dec 21 18:30:00 EST 2026) ===",
        "Double-double page 2026-12-21: stopped (double-double scrape over 8 min); nothing saved.",
        "Closes: 12 priced",
        "=== done close (Mon Dec 21 18:33:00 EST 2026) ===",
        "=== done primary (Mon Dec 21 18:40:00 EST 2026) ===",
    ]) + "\n")
    monkeypatch.setattr(S, "HERE", str(tmp_path))
    runs = {r["job"]: r for r in S._pregame_runs("2026-12-21")}
    assert any("Double-double page" in ln for ln in runs["primary"]["body"])
    assert not any("Double-double page" in ln for ln in runs["close"]["body"])
    assert "Closes: 12 priced" in runs["close"]["body"]


def test_stopped_fallback_pull_counts_its_requests(tmp_path, monkeypatch):
    """12/24: the 12/23 primary fallback stopped on the budget after 39 requests; status must not say 0."""
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "pregame.log").write_text("\n".join([
        "=== pregame primary 2026-12-23 (Wed Dec 23 18:12:00 EST 2026) ===",
        "Scrape 2026-12-23: page total 1858, loaded 1400 (INCOMPLETE), 1383 unique rows, 1080 usable props",
        "Scrape not used (exit 3): BettingPros API pull as the fallback.",
        "Stopped: this run needs ~130 but only 100 are left today. 39 used so far this run.",
    ]) + "\n")
    monkeypatch.setattr(S, "HERE", str(tmp_path))
    monkeypatch.setattr(S, "_sections", lambda *a, **k: [])
    r = next(x for x in S.runs("2026-12-23") if x["job"] == "primary")
    assert "39 BettingPros API requests" in r["bp"]
    assert "0 API requests" not in r["bp"]


def test_dead_run_does_not_take_later_done_lines(tmp_path, monkeypatch):
    """1/2: one early run with no done line (12/28) made every later early run read "no": each done line closed
    the oldest open early run instead of that day's."""
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "pregame.log").write_text("\n".join([
        "=== pregame early 2026-12-28 (Mon Dec 28 12:07:00 EST 2026) ===",
        "Scrape 2026-12-28: page total 600, loaded 600 (complete), 500 usable",
        "=== pregame early 2026-12-29 (Tue Dec 29 12:07:00 EST 2026) ===",
        "=== done early (Tue Dec 29 12:20:00 EST 2026) ===",
        "=== pregame early 2026-12-30 (Wed Dec 30 12:07:00 EST 2026) ===",
        "=== done early (Wed Dec 30 12:21:00 EST 2026) ===",
    ]) + "\n")
    monkeypatch.setattr(S, "HERE", str(tmp_path))
    assert S._pregame_runs("2026-12-28")[0]["end"] == "–"
    assert S._pregame_runs("2026-12-29")[0]["end"] != "–"
    assert S._pregame_runs("2026-12-30")[0]["end"] != "–"
