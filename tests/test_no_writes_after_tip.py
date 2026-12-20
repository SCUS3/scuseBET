"""Tonight's bug: a scan after the last tip rewrote the Unabated EV file with nothing, and closes were overwritten
by later scans. These pin the fixes."""
import json

from nbaprops.app import value as V
from nbaprops.rules import ledger as L
from nbaprops.rules import tipoff as T


def _ledger(tmp_path, monkeypatch, rows):
    monkeypatch.setattr(L, "LEDGER", str(tmp_path / "ledger.csv"))
    L._write(L.LEDGER, rows, L.LEDGER_FIELDS)
    return L._read(L.LEDGER)


def test_watch_stops_after_the_last_close(monkeypatch):
    monkeypatch.setattr(V, "slate_lines", lambda data, date, d=None: [{"tip": "2026-11-24T03:00:00Z"}])
    monkeypatch.setattr(L, "_read", lambda path: [])
    tip = T._t("2026-11-24T03:00:00Z")
    assert V.tips_to_close("2026-11-23", {}, {}, tip) == ["2026-11-24T03:00:00Z"]           # at tip: close still due
    assert V.tips_to_close("2026-11-23", {}, {}, tip + T.CLOSE_AFTER) == []                  # at tip + 5: nothing left


def test_entry_snapshot_is_frozen(tmp_path, monkeypatch):
    led = _ledger(tmp_path, monkeypatch, [{"date": "2026-11-24", "strategy": "bet_only", "player": "A", "market": "PTS",
                                           "side": "over", "line": "10.5", "odds": "110", "oa_ev": "0.03", "oa_fair": "0.49",
                                           "pulled_at": "2026-11-24T22:00:00Z", "sources": "5"}])
    assert led[0]["entry_price"] == "110" and led[0]["entry_ev"] == "0.03"
    led[0]["odds"], led[0]["oa_ev"] = "-120", "0.0"                                          # a later change elsewhere
    L._write(L.LEDGER, led, L.LEDGER_FIELDS)
    again = L._read(L.LEDGER)[0]
    assert again["entry_price"] == "110" and again["entry_ev"] == "0.03"                     # entry never changes


def test_close_is_a_one_time_copy_of_the_last_pregame_observation(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "HERE", str(tmp_path))
    led = _ledger(tmp_path, monkeypatch, [{"date": "2026-11-24", "strategy": "bet_only", "player": "A", "market": "PTS",
                                           "side": "over", "line": "10.5", "odds": "110", "tip": "2026-11-25T00:00:00Z"}])
    res = {("A", "PTS", "over"): {"fair_mult": 0.5, "ev_mult": 0.04, "oa_fd_line": 10.5, "oa_fd_price": 108}}
    V.record_latest(led, led, res, "2026-11-24T23:55:00Z")
    V.finalize_close("2026-11-24", led, led)
    r = L._read(L.LEDGER)[0]
    assert r["close_at"] == "2026-11-24T23:55:00Z" and float(r["clv_ev"]) == round(0.5 * 2.1 - 1, 4)
    led = L._read(L.LEDGER)
    led[0]["latest_fair"], led[0]["latest_at"] = "0.40", "2026-11-25T00:20:00Z"             # anything later is ignored
    V.finalize_close("2026-11-24", led, led)
    assert L._read(L.LEDGER)[0]["close_at"] == "2026-11-24T23:55:00Z"


def test_store_never_touches_a_started_game(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "HERE", str(tmp_path))
    monkeypatch.setattr(V.bp_learn, "LEDGER", str(tmp_path / "ledger.csv"))      # never the real ledger (All +EV writes)
    started = {"player": "A", "market": "PTS", "line": 10.5, "tip": "2026-11-24T00:00:00Z", "team": "X"}
    upcoming = {"player": "B", "market": "REB", "line": 6.5, "tip": "2026-11-24T03:00:00Z", "team": "Y"}
    ua = {("A", "PTS", "over"): {"ev_mult": 0.03, "fair_mult": 0.5, "price_used": 110, "books": 4},
          ("B", "REB", "over"): {"ev_mult": 0.02, "fair_mult": 0.5, "price_used": 105, "books": 5}}
    monkeypatch.setattr(V, "_open", lambda r, now=None: True)
    V.save_ua_store("2026-11-23", [started, upcoming], ua)                                    # pregame: both saved
    monkeypatch.setattr(V, "_open", lambda r, now=None: r["player"] == "B")                   # A has tipped
    ua[("A", "PTS", "over")] = {"ev_mult": -0.5, "fair_mult": 0.1, "price_used": -900, "books": 4}
    V.save_ua_store("2026-11-23", [upcoming], {k: v for k, v in ua.items() if k[0] == "B"})   # scan after A's tip
    store = json.load(open(V.ua_store_path("2026-11-23")))
    assert store["A|PTS|over|10.5"]["ev"] == 0.03                                            # kept, not overwritten
    assert store["A|PTS|over|10.5"]["entry_price"] == 110 and len(store) == 2


def test_unpriced_close_does_not_block_a_later_close(tmp_path, monkeypatch):
    """12/19: the 6:30 close stamped close_at on BETs Unabated could not price, so the later scan's observation was
    never copied in (CLV coverage stuck near 40%). An unpriced close must leave the row open for finalize_close."""
    monkeypatch.setattr(V, "HERE", str(tmp_path))
    led = _ledger(tmp_path, monkeypatch, [{"date": "2026-11-24", "strategy": "bet_only", "player": "A", "market": "PTS",
                                           "side": "over", "line": "10.5", "odds": "110", "tip": "2026-11-25T01:00:00Z"}])
    V.apply_close("2026-11-24", led, led, {}, "2026-11-24T23:30:00Z")                      # not on the board at 6:30
    led = L._read(L.LEDGER)
    assert led[0]["close_at"] in (None, "")
    res = {("A", "PTS", "over"): {"fair_mult": 0.5, "ev_mult": 0.04, "oa_fd_line": 10.5, "oa_fd_price": 108}}
    V.record_latest(led, led, res, "2026-11-25T00:15:00Z")                                   # the 7:15 PM scan prices it
    V.finalize_close("2026-11-24", led, led)
    r = L._read(L.LEDGER)[0]
    assert r["close_at"] == "2026-11-25T00:15:00Z" and float(r["clv_ev"]) == round(0.5 * 2.1 - 1, 4)


def test_rows_at_different_lines_keep_their_own_close(tmp_path, monkeypatch):
    """12/20: prices were keyed (player, market, side), so a main-line row and an alt rung on the same side got the
    same fair (whichever pick came last) and one of them a wrong CLV. Keyed with the line, each keeps its own."""
    monkeypatch.setattr(V, "HERE", str(tmp_path))
    led = _ledger(tmp_path, monkeypatch, [
        {"date": "2026-11-24", "strategy": "bet_only", "player": "A", "market": "PTS", "side": "over", "line": "10.5",
         "odds": "110", "tip": "2026-11-25T01:00:00Z"},
        {"date": "2026-11-24", "strategy": "alt_mkt", "player": "A", "market": "PTS", "side": "over", "line": "14.5",
         "odds": "250", "tip": "2026-11-25T01:00:00Z"}])
    main = {"fair_mult": 0.5, "ev_mult": 0.05, "oa_fd_line": 10.5, "oa_fd_price": 110}
    alt = {"fair_mult": 0.3, "ev_mult": 0.05, "oa_fd_line": 10.5, "oa_fd_price": 110}
    res = {("A", "PTS", "over"): alt, ("A", "PTS", "over", 10.5): main, ("A", "PTS", "over", 14.5): alt}
    V.record_latest(led, led, res, "2026-11-25T00:15:00Z")
    V.apply_close("2026-11-24", led, led, res, "2026-11-25T00:15:00Z")
    a, b = L._read(L.LEDGER)
    assert float(a["latest_fair"]) == 0.5 and float(a["close_fair"]) == 0.5
    assert float(a["clv_ev"]) == round(0.5 * 2.1 - 1, 4)
    assert float(b["latest_fair"]) == 0.3 and float(b["clv_ev"]) == round(0.3 * 3.5 - 1, 4)
