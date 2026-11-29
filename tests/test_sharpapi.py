import csv

from nbaprops.sources import sharpapi as S


def _raw(name, mt, line, o, u):
    t = "2026-11-29T20:30Z"
    return [{"player_name": name, "market_type": mt, "selection_type": "over", "line": line, "odds_american": o, "event_start_time": t},
            {"player_name": name, "market_type": mt, "selection_type": "under", "line": line, "odds_american": u, "event_start_time": t}]


def test_lines_needs_both_sides():
    raw = _raw("Sam Merrill", "player_made_threes", 1.5, -172, 130) + _raw("Cam Spencer", "player_points", 11.5, -110, -110)[:1]
    fd = S.lines(raw)
    assert list(fd) == [("sam merrill", "3PM")]
    assert fd[("sam merrill", "3PM")]["over_odds"] == -172


def test_fill_prices_and_moves_line(tmp_path, monkeypatch):
    from nbaprops.rules import ledger as L
    monkeypatch.setattr(L, "HERE", str(tmp_path))
    p = tmp_path / "bp_props_2026-11-29.csv"
    rows = [{"player": "Sam Merrill", "market": "3PM", "rec_side": "over", "line": "1.5", "bp_proj": "2.6", "fd_odds_rec": "",
             "price_is_fanduel": "False", "bp_line": "1.5", "diff": "1.1", "pct_gap": "73.3"},
            {"player": "Ty Jerome", "market": "PTS", "rec_side": "under", "line": "22.5", "bp_proj": "22.0", "fd_odds_rec": "",
             "price_is_fanduel": "False", "bp_line": "22.5", "diff": "-0.5", "pct_gap": "-2.2"},
            {"player": "Nobody", "market": "AST", "rec_side": "over", "line": "2.5", "bp_proj": "3.0", "fd_odds_rec": "",
             "price_is_fanduel": "False", "bp_line": "2.5", "diff": "0.5", "pct_gap": "20"}]
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    fd = S.lines(_raw("Sam Merrill", "player_made_threes", 1.5, -172, 130) + _raw("Ty Jerome", "player_points", 21.5, -115, -105))
    assert S.fill("2026-11-29", fd) == (2, 1, 1)
    out = {r["player"]: r for r in csv.DictReader(open(p))}
    assert out["Sam Merrill"]["fd_odds_rec"] == "-172.0" and out["Sam Merrill"]["price_is_fanduel"] == "True"
    tj = out["Ty Jerome"]                     # FanDuel's 21.5 < proj 22.0: moved and re-sided to the over
    assert tj["line"] == "21.5" and tj["rec_side"] == "over" and tj["fd_odds_rec"] == "-115.0" and tj["bp_line"] == "22.5"
    assert out["Nobody"]["price_is_fanduel"] == "False"


def test_screener_alt_gap_by_market():
    from nbaprops.rules import screener as SC
    assert SC.alt_gap("3PM") == 1.0          # Harper 3PM main 0.5, paste 1.5: alt
    assert SC.alt_gap("AST") == 2.0          # Giannis AST main 5.5, paste 7.5: alt; a 1-point move is not
    assert SC.alt_gap("PTS") == 2.0
