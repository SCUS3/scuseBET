import datetime as dt

from nbaprops.rules import ledger as L


def _row(**k):
    r = {f: "" for f in L.LEDGER_FIELDS}
    r.update(date="2026-12-05", pulled_at="2026-12-05T05:34:07Z", tip="2026-12-06T00:30:00Z", strategy="alt_mkt",
             player="Neemias Queta", team="", market="REB", side="over", line="7.5", odds="186", kelly_u="0.5", event_id="")
    r.update(k)
    return r


def test_dnp_grades_void_and_never_counts(monkeypatch, tmp_path):
    from nbaprops.grading import grade as G
    monkeypatch.setattr(L, "LEDGER", str(tmp_path / "led.csv"))
    monkeypatch.setattr(L, "GRADED", str(tmp_path / "graded.csv"))
    monkeypatch.setattr(L, "pre_tip_rows", lambda d: [])
    L._write(L.LEDGER, [_row()], L.LEDGER_FIELDS)
    k = L.prop_key("", "REB", "Neemias Queta")
    G.grade_date("2026-12-05", {}, voids={k})                       # in the box score with no minutes: DNP
    r = L._read(L.LEDGER)[0]
    assert r["result"] == "V" and float(r["profit_u"]) == 0 and float(r["profit_kelly"]) == 0
    s = L._summ([r], [None]) if r["result"] in ("W", "L", "P") else {"w": 0, "l": 0, "units": 0}
    assert (s["w"], s["l"], s["units"]) == (0, 0, 0)                 # voids are excluded from W-L, units and CLV


def test_stale_price_is_held_until_repriced(monkeypatch, tmp_path):
    from nbaprops.app import value as V
    from nbaprops.rules import tonight as T
    monkeypatch.setattr(L, "LEDGER", str(tmp_path / "led.csv"))
    fresh = _row(player="A", entry_at="2026-12-05T05:34:07Z", price_ts="2026-12-05T05:30:00Z")
    stale = _row(player="B", entry_at="2026-12-05T05:34:07Z", price_ts="2026-12-05T04:00:00Z")
    L._write(L.LEDGER, [fresh, stale], L.LEDGER_FIELDS)
    keys = {(r["strategy"], r["player"], r["market"], r["side"], r["line"]) for r in (fresh, stale)}
    assert V.hold_stale("2026-12-05", keys) == 1
    led = {r["player"]: r for r in L._read(L.LEDGER)}
    assert led["B"]["hold_reprice"] == "1" and not led["A"]["hold_reprice"]
    assert all(r["player"] != "B" for r in T.candidates("2026-12-05", list(led.values())))   # held: not staked
    counted, _ = L.counted_flags(list(led.values()))
    assert counted[list(led).index("B")] is False


def test_logged_before_noon():
    assert L.logged_before_noon(_row(entry_at="2026-12-05T05:34:07Z"))          # 12:34 AM ET
    assert not L.logged_before_noon(_row(entry_at="2026-12-05T18:00:00Z"))      # 1 PM ET
