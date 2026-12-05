from nbaprops.rules import steam as ST
from nbaprops.rules import tonight as TN


def test_sources_by_rule_version():
    old, new = TN.sources_for("2026-11-27"), TN.sources_for("2026-11-28")
    assert "triple" in old and "cno_scr" not in old
    assert "cno_scr" in new and "triple" not in new and {"bet_agree", "alt_mkt", "my_rule"} <= set(new)


def test_sam_gate_waits_for_sample(monkeypatch):
    from nbaprops.pricing import samscore as SS
    monkeypatch.setattr(SS, "graded_n", lambda rows=None: 50)
    assert TN.sam_gate_on("2026-11-27") and not TN.sam_gate_on("2026-11-28")
    monkeypatch.setattr(SS, "graded_n", lambda rows=None: 200)
    assert TN.sam_gate_on("2026-11-28")


def test_steam_needs_ev_and_a_move_toward_the_side():
    base = {"player": "A", "market": "PTS", "side": "over", "line": 20.5, "odds": 110, "books": 6}
    cno = [dict(base, entry_fair=0.48, fair=0.50, ev=0.03),                      # +2 pts toward, +EV -> steam
           dict(base, player="B", entry_fair=0.48, fair=0.485, ev=0.03),          # only +0.5 pt
           dict(base, player="C", entry_fair=0.48, fair=0.52, ev=-0.01),          # moved, but not +EV
           dict(base, player="D", entry_fair=0.52, fair=0.48, ev=0.02)]           # moved against
    got = ST.candidates(cno, [])
    assert [x["player"] for x in got] == ["A"] and got[0]["move"] == 0.02 and got[0]["src"] == "CNO"
    assert ST.log("2026-11-27", cno, []) == []                                   # starts with the 11/28 slate


def test_period_records_split_last_night_week_all(monkeypatch):
    from nbaprops.rules import ledger as L
    from nbaprops.rules import livepastes as LP
    mk = lambda d, res, p: {"date": d, "strategy": "cno_scr", "player": f"P{d}", "market": "PTS", "side": "over", "line": "10.5",
                            "event_id": "", "result": res, "profit_u": str(p), "profit_kelly": "", "kelly_u": "", "tip": ""}
    rows = [mk("2026-11-27", "W", 1.0), mk("2026-11-24", "L", -1.0), mk("2026-11-10", "W", 0.9)]
    monkeypatch.setattr(L, "_read", lambda path: rows)
    monkeypatch.setattr(L, "counted_flags", lambda led: ([True] * len(led), [None] * len(led)))
    monkeypatch.setattr(TN, "record_rows", lambda version=None: ([], []))
    monkeypatch.setattr(LP, "read", lambda date=None: [])
    scr = next(x for x in L.period_records("2026-11-28") if x["label"] == "CNO screener")
    assert (scr["last"]["w"], scr["last"]["l"]) == (1, 0)
    assert (scr["week"]["w"], scr["week"]["l"]) == (1, 1)
    assert (scr["all"]["w"], scr["all"]["l"]) == (1, 1)          # 11/10 is before v2 (11/24)


def test_player_cap_joins_name_variants():
    from nbaprops.app import value as V
    from nbaprops.sources.rotowire import norm
    c = [{"player": norm(n), "game": "NO@POR", "ev": e, "stake": s}
         for n, e, s in (("Trey Murphy III", 0.069, 1.47), ("Trey Murphy", 0.046, 1.07))]
    V.apply_exposure(c, [], lambda r: r["game"])
    assert round(sum(x["stake"] for x in c), 2) <= 1.5


def test_live_rows_run_through_algorithms():
    from nbaprops.rules import livepastes as LP
    r = {"date": "2026-11-29", "player": "Jayson Tatum", "market": "PTS", "side": "over", "line": "24.5", "odds": "+235",
         "ev": "4.49", "books": "8"}
    assert LP.algos(r, "agrees", "hurts") == ["allev", "rule", "scr", "two3"]
    assert LP.algos(dict(r, ev="10.87", odds="+194"), "disagrees", None) == ["allev", "scr", "ev10"]
    assert LP.algos(dict(r, ev="2.5", books="3"), "none", "helps") == ["allev", "two3"]      # 3 books: not the screener
    assert LP.algos(dict(r, ev="-1"), "agrees", "helps") == []
    assert "scr" not in LP.algos(dict(r, odds="+600"), "agrees", None)                        # longer than +500


def test_parse_parlay():
    from nbaprops.app import value as V
    b = V.parse_parlay("parlay Jayson Tatum PTS o24.5; Bam Adebayo PTS o14.5; Donovan Mitchell 3PM o2.5 +5072 1u")
    assert b["odds"] == 5072 and b["stake"] == 1
    assert [(g["market"], g["side"], g["line"]) for g in b["legs"]] == [("PTS", "over", 24.5), ("PTS", "over", 14.5), ("3PM", "over", 2.5)]


def test_projection_beats_label(tmp_path, monkeypatch):
    from nbaprops.pricing import projctx as P
    monkeypatch.setattr(P, "load", lambda d: ({("trey murphy", "R+A"): {"bp_proj": "8.0", "bp_lean": "under"}}, {"R+A"}, "now"))
    assert P.context("2026-11-29", "Trey Murphy III", "R+A", "under", 7.5)["tag"] == "lean disagrees"
    on_line = P.context("2026-11-29", "Trey Murphy III", "R+A", "under", 8.0)
    assert on_line["tag"] == "none"                     # exactly on the line: no side, the label is ignored


def test_live_sam_v1(monkeypatch):
    from nbaprops.rules import livepastes as LP
    monkeypatch.setattr(LP, "tags", lambda r: ("agrees", "hurts"))
    monkeypatch.setattr(LP, "live_weights", lambda: {"edge": 25, "proj": 20, "discount": 15, "game": 15, "fouls": 10, "minutes": 10, "books": 5})
    tatum = {"date": "2026-11-29", "player": "Jayson Tatum", "market": "PTS", "side": "over", "line": "24.5", "odds": "+250",
             "ev": "4.07", "books": "7", "bp_proj": "25", "live_now": "4", "elapsed": "19.7", "margin": "5", "period": "2", "pf": "0", "min": "15"}
    p = LP.live_parts(tatum)
    assert p["discount"] == 1.0 and p["game"] == 1.0 and p["fouls"] == 1.0 and p["minutes"] == 1.0
    assert LP.live_sam(tatum)[1] == "A"
    blow = dict(tatum, margin="22", pf="4", period="3")         # blowout + foul trouble drags it down
    assert LP.live_sam(blow)[0] < LP.live_sam(tatum)[0] - 20
    bench = dict(tatum, min="9", elapsed="26")
    assert LP.live_parts(bench, prev=dict(tatum, min="9", elapsed="18"))["minutes"] == 0.0     # minutes frozen = benched


def test_elapsed_min():
    from nbaprops.rules import livepastes as LP
    assert LP.elapsed_min(2, "4:17 - 2nd") == 12 + 12 - (4 + 17 / 60)
    assert LP.elapsed_min(2, "Halftime") == 24.0 and LP.elapsed_min(1, "End of 1st") == 12.0


def test_inject_live_into_sections(monkeypatch):
    from nbaprops.output import note as N
    from nbaprops.rules import livepastes as LP
    row = {"date": "2026-11-29", "player": "Jayson Tatum", "market": "PTS", "side": "over", "line": "24.5", "odds": "+250",
           "ev": "4.07", "fair": "+236", "books": "7", "bp_proj": "25", "live_now": "4", "clock": "4:17 - 2nd", "result": ""}
    monkeypatch.setattr(LP, "algo_rows", lambda d, latest=False: {"rule": [row], "scr": [row], "two3": []})
    monkeypatch.setattr(LP, "live_sam", lambda r, prev=None: (90.5, "A"))
    lines = ["## 2. Top 10 by your score", "text", "## 3. CNO screener", "x", "## 4. 2 of 3: ...", "y"]
    out = N.inject_live(lines, "2026-11-29", lambda s: s.title(), lambda o: str(o), lambda r: "🟢")
    txt = "\n".join(out)
    assert txt.count("**Live (in-game pastes):**") == 2 and "90 (A)" in txt


def test_live_candidates_gate(monkeypatch):
    from nbaprops.rules import livepastes as LP
    from nbaprops.rules import tonight as T
    base = {"date": "2026-11-29", "at": "2026-11-29T22:01:00Z", "market": "PTS", "side": "over", "books": "8", "game": "BOS @ SAS"}
    good = dict(base, player="Jayson Tatum", line="24.5", odds="+250", ev="4.07", fair="+236")
    thin = dict(base, player="Luka Doncic", line="29.5", odds="-420", ev="0.23", fair="-425")
    lowsam = dict(base, player="Cam Spencer", line="9.5", odds="+150", ev="3.0", fair="+140")
    rows = {"rule": [good, thin], "scr": [lowsam]}
    monkeypatch.setattr(LP, "algo_rows", lambda d, latest=False: rows)
    monkeypatch.setattr(LP, "tags", lambda r: ("agrees", None))
    monkeypatch.setattr(LP, "live_sam", lambda r, prev=None: (90.5, "A") if r["player"] == "Jayson Tatum" else (40.0, "paper"))
    monkeypatch.setattr(LP, "qualified_record", lambda *a, **k: {"n": 29})
    assert T.live_candidates("2026-12-06") == []                    # gate (slates from 12/05): under 30 forward qualifiers -> paper
    assert T.live_candidates("2026-11-29")                          # earlier slates keep the rule they were staked under
    monkeypatch.setattr(LP, "qualified_record", lambda *a, **k: {"n": 30})
    got = T.live_candidates("2026-11-29")
    assert [x["player"] for x in got] == ["Jayson Tatum"]          # thin EV and low live Sam are not staked
    assert got[0]["stake"] > 0 and got[0]["live"] and got[0]["records"] == ["Your rule (live)"]


def test_record_rows_with_live_bets(monkeypatch):
    from nbaprops.rules import tonight as T
    live = {"player": "Jayson Tatum", "market": "PTS", "side": "over", "line": 24.5, "stake": 0.42, "live": True, "rows": [],
            "held": "", "case": "", "live_row": {"player": "Jayson Tatum", "market": "PTS", "side": "over", "line": "24.5",
                                                  "odds": "+250", "fair": "+236", "result": "W", "profit_u": "2.5"}}
    monkeypatch.setattr(T, "build", lambda date, led=None, now=None: [live])
    rows, _ = T.record_rows()                          # must not crash on a live bet (no ledger rows)
    assert all(r["strategy"] == "tonight" for r in rows)


def test_bet_block_moves_down():
    from nbaprops.output import note as N
    lines = ["## Tonight's bets", "t", "## BET", "b1", "b2", "## 1. Your rule", "r", "## FanDuel line differs from x", "f", "## Points (PTS)"]
    out = N.bet_block_down(lines)
    assert out.index("## BET detail (Unabated market check)") > out.index("## 1. Your rule")
    assert out.index("## BET detail (Unabated market check)") < out.index("## FanDuel line differs from x")


def test_live_ev_capped_by_fair():
    from nbaprops.rules import livepastes as LP
    glitch = {"odds": "+124", "fair": "+142", "ev": "23.99"}
    assert LP.ev_pct(glitch) < 0                      # its own fair says -EV
    ok = {"odds": "-110", "fair": "-120", "ev": "4.20"}
    assert 3.5 < LP.ev_pct(ok) <= 4.2


def test_live_bet_uses_newest_paste_across_algorithms(monkeypatch):
    from nbaprops.rules import livepastes as LP
    from nbaprops.rules import tonight as T
    base = {"date": "2026-11-30", "player": "Alperen Sengun", "market": "PTS", "side": "over", "line": "14.5", "books": "5",
            "game": "LAL @ HOU"}
    old = dict(base, at="2026-12-01T01:00:00Z", odds="-320", ev="3.44", fair="-372")
    new = dict(base, at="2026-12-01T01:10:00Z", odds="-310", ev="0.63", fair="-318")
    monkeypatch.setattr(LP, "algo_rows", lambda d, latest=False: {"rule": [new if latest else old], "scr": [old]})
    monkeypatch.setattr(LP, "read", lambda d=None: [old, new])
    monkeypatch.setattr(LP, "tags", lambda r: ("agrees", None))
    monkeypatch.setattr(LP, "live_sam", lambda r, prev=None: (81.6, "A"))
    assert T.live_candidates("2026-11-30") == []          # newest paste is +0.6%: under the +2% bar, not staked


def test_live_game_part_is_side_aware(monkeypatch):
    from nbaprops.rules import livepastes as LP
    monkeypatch.setattr(LP, "tags", lambda r: ("agrees", None))
    r = {"date": "2026-11-30", "player": "Coby White", "market": "PTS", "line": "24.5", "odds": "-140", "ev": "3.66",
         "books": "8", "bp_proj": "18", "live_now": "20", "elapsed": "34", "margin": "18", "period": "3", "pf": "0", "min": "24"}
    assert LP.live_parts(dict(r, side="under"))["game"] == 1.0      # blowout helps an under
    assert LP.live_parts(dict(r, side="over"))["game"] == 0.0       # and hurts an over


def test_live_under_past_projection_scores_low(monkeypatch):
    from nbaprops.rules import livepastes as LP
    monkeypatch.setattr(LP, "tags", lambda r: ("agrees", None))
    white = {"date": "2026-11-30", "player": "Coby White", "market": "PTS", "side": "under", "line": "24.5", "odds": "-140",
             "ev": "3.66", "fair": "-153", "books": "8", "bp_proj": "18", "live_now": "20", "elapsed": "34", "margin": "18",
             "period": "3", "pf": "0", "min": "24"}
    p = LP.live_parts(white)
    assert p["proj"] == 0.0 and p["discount"] == 0.0           # past his projection, ahead of pace
    assert LP.live_sam(white)[0] < 65                             # no longer a live bet (was 90)
    slow = dict(white, live_now="8")                              # same under with a slow start: lots of room
    assert LP.live_parts(slow)["proj"] == 1.0 and LP.live_parts(slow)["discount"] == 1.0
