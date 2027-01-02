"""1/2: status/debug/<date>.md gives the cloud check-in the ledger rows, staked list and log lines it can't see,
with no prices (public repo; provider data can't be redistributed)."""
import csv
import os
import re

from nbaprops.output import status as ST
from nbaprops.rules import ledger as L
from nbaprops.rules import tonight as T

BAD = [re.compile(r"\$\s?\d"), re.compile(r"unit_usd"), re.compile(r"\b(sk|pk|rk)_(live|test)_\w{6,}"),
       re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")]


def _setup(tmp_path, monkeypatch, nightly_lines=None):
    led = tmp_path / "bp_ledger.csv"
    rows = [
        {"date": "2026-12-31", "strategy": "bet_only", "player": "Dejounte Murray", "market": "AST", "side": "under", "line": "3.5",
         "odds": "-112", "kelly_u": "1.41", "reentry": "1", "result": "", "tip": "2027-01-01T00:00:00Z",
         "event_id": "a" * 40, "entry_price": "-118", "oa_fair": "0.5731", "entry_ev": "0.0312", "close_fair": "0.5512",
         "close_at": "2027-01-01T00:05:00Z", "clv_ev": "2.41", "cap_note": "re-entry at +104, EV 3.1% (fair 0.5123)"},
        {"date": "2026-12-31", "strategy": "all_ev", "player": "Research Only", "market": "PTS", "side": "over", "line": "9.5"},
        {"date": "2027-01-01", "strategy": "alt_mkt", "player": "Anthony Black", "market": "AST", "side": "over", "line": "5.5",
         "odds": "240", "kelly_u": "0.43"},
        {"date": "2026-12-20", "strategy": "bet_only", "player": "Old Row", "market": "REB", "side": "over", "line": "4.5"},
    ]
    with open(led, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=L.LEDGER_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "pregame.log").write_text(
        "=== pregame primary 2026-12-31 (Thu Dec 31 12:04:00 EST 2026) ===\nscrape ok: page total 1087, loaded 1087\n"
        "boost cap $25 today\nBET Jaren Jackson 3PM u0.5 +148 fair +132 EV +6.8%\nsome chatter line\n"
        "Traceback: KeyError at -130\n"
        "=== done primary (Thu Dec 31 12:40:00 EST 2026) ===\n"
        "=== pregame close 2026-12-30 (Wed Dec 30 18:30:00 EST 2026) ===\nother day\n")
    (logs / "nightly.log").write_text("\n".join(nightly_lines or [
        "=== nightly 2026-12-31 (Fri Jan 1 04:00:00 EST 2027) ===", "samfit: AdaptError: singular", "=== done ==="]) + "\n")
    (tmp_path / "sam_weights.json").write_text('{"at": "2026-12-24T09:01:56Z", "mode": "shrunk", "gate": {"night": "2026-12-23"}}')
    (tmp_path / "sam_weights_history.json").write_text('[{"date": "2026-12-14", "at": "2026-12-15T09:00:50Z"}]')
    monkeypatch.setattr(L, "LEDGER", str(led))
    monkeypatch.setattr(ST, "HERE", str(tmp_path))
    monkeypatch.setattr(T, "build", lambda d, write=False: [
        {"player": "Dejounte Murray", "market": "AST", "side": "under", "line": 3.5, "price": -112, "stake": 1.41,
         "reentry": True, "held": "EV 1.2% at -125 below the 2% bar"}] if d == "2026-12-31" else [])


def test_debug_export_has_ledger_staked_list_weights_and_logs(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    t = ST.debug_export("2027-01-01", "nightly")
    assert "Dejounte Murray" in t and "Anthony Black" in t
    assert "Research Only" not in t and "Old Row" not in t          # staked strategies and the two days only
    assert "## Staked list as built, 2026-12-31 (1 props" in t
    assert "sam_weights.json: at 2026-12-24T09:01:56Z" in t and "last 2026-12-14" in t
    assert "AdaptError: singular" in t and "page total 1087" in t and "other day" not in t
    assert "Traceback: KeyError at ±odds" in t and "some chatter line" not in t
    for pat in BAD:
        assert not pat.search(t), pat.pattern                       # event_id not exported; $ line scrubbed


def test_debug_export_has_no_prices(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    t = ST.debug_export("2027-01-01", "nightly")
    for price in ("-112", "-118", "+148", "+132", "240", "-125", "+104", "0.57", "0.55", "0.51", "0.03", "2.41", "6.8", "3.1%", "1.2%"):
        assert price not in t, price
    assert "| yes |" in t                                           # a close is shown as yes/no only
    assert "re-entry at ±odds, EV x% (fair x)" in t and "EV x% at ±odds below the x% bar" in t
    assert "| 3.5 |" in t and "| 1.41 |" in t                       # lines and stakes stay


def test_long_log_blocks_are_capped_but_keep_errors(tmp_path, monkeypatch):
    body = [f"graded row {i}" for i in range(500)]
    body[250] = "Traceback (most recent call last): boom"
    _setup(tmp_path, monkeypatch, ["=== nightly 2026-12-31 (Fri Jan 1 04:00:00 EST 2027) ==="] + body)
    t = ST.debug_export("2027-01-01", "nightly")
    assert "graded row 48\n" in t and "graded row 499" in t and "graded row 100\n" not in t
    assert "more kept lines cut" in t and "Traceback (most recent call last): boom" in t


def test_write_creates_debug_file_and_survives_export_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(ST, "DIR", str(tmp_path / "status"))
    monkeypatch.setattr(ST, "DEBUG_DIR", str(tmp_path / "status" / "debug"))
    monkeypatch.setattr(ST, "build", lambda d, w="primary": "# status\n")
    monkeypatch.setattr(ST, "debug_export", lambda d, w="primary": f"# debug {ST.NO_PRICES}\n")
    ST.write("2027-01-01", "nightly", git=False)
    assert (tmp_path / "status" / "debug" / "2027-01-01.md").read_text() == f"# debug {ST.NO_PRICES}\n"

    def boom(d, w="primary"):
        raise RuntimeError("x")
    monkeypatch.setattr(ST, "debug_export", boom)
    p = ST.write("2027-01-02", "nightly", git=False)
    assert os.path.exists(p) and not (tmp_path / "status" / "debug" / "2027-01-02.md").exists()


def test_write_removes_debug_files_that_are_not_price_free(tmp_path, monkeypatch):
    dbg = tmp_path / "status" / "debug"
    dbg.mkdir(parents=True)
    (dbg / "2027-01-01.md").write_text("# old export\n| -112 | 0.5731 |\n")     # written before prices were stripped
    (dbg / "notes.txt").write_text("x")
    monkeypatch.setattr(ST, "DIR", str(tmp_path / "status"))
    monkeypatch.setattr(ST, "DEBUG_DIR", str(dbg))
    monkeypatch.setattr(ST, "build", lambda d, w="primary": "# status\n")
    monkeypatch.setattr(ST, "debug_export", lambda d, w="primary": f"# debug\n_{ST.NO_PRICES}_\n")
    ST.write("2027-01-02", "nightly", git=False)
    assert sorted(os.listdir(dbg)) == ["2027-01-02.md"]


def test_unprice_masks_every_known_price_format():
    cases = {"re-entered at +124.": "re-entered at ±odds.", "FD+148 now": "FD±odds now", "odds 2.48 taken": "odds x taken",
             "took 2.48 there": "took x.xx there", "Kalshi 48¢": "Kalshi x¢", "fair 52% -> 56% (+4.1 pts)": "fair x% -> x% (x pts)",
             "CLV 2.35 EV": "CLV x EV", "EV: +0.0312": "EV: x", "p=0.4307": "p=x.xx"}
    for raw, want in cases.items():
        assert ST.unprice(raw) == want, raw


def test_unprice_leaves_debugging_values():
    for keep in ("graded 289-305 on 2026-12-31", "at 2026-12-24T09:01:56Z", "u24.5 stake 1.41u", "page total 1858, loaded 1400",
                 "=== done primary (Thu Dec 31 12:40:00 EST 2026) ==="):
        assert ST.unprice(keep) == keep


def test_log_filter_matches_whole_words():
    assert ST._trim(["=== h ===", "Sheldon -120 line", "held: under the gate"]) == \
        ["=== h ===", "held: under the gate", "(1 other lines left out: board rows and prices)"]
