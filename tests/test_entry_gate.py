"""12/14 (owner): the under-50 gate uses the Sam score frozen at entry; a prop that later scores 50+ is logged as a NEW
entry at that time and FanDuel's price (the old entry stays paper); a red-DvP alt rung is paper."""
from nbaprops.pricing import samscore as SS
from nbaprops.rules import conflicts as CF
from nbaprops.rules import ledger as L
from nbaprops.rules import tonight as T

D = "2099-01-02"


def _x(**k):
    best = {"date": D, "strategy": "bet_only", "player": "Cam Spencer", "market": "REB", "side": "under", "line": "3.5",
            "tip": "2099-01-03T01:00:00Z", "latest_price": "120", "latest_fair": "0.5", "latest_fd_line": "3.5", "latest_at": "2099-01-02T22:50:00Z",
            "sources": "6", "score_entry": "37.2", "kelly_u": "0.88"}
    best.update(k.pop("best", {}))
    x = {"player": "Cam Spencer", "market": "REB", "side": "under", "line": 3.5, "price": 112.0, "ev": 0.079, "sources": 6,
         "stake": 0.88, "stake_raw": 0.88, "from": "BET", "tip": best["tip"], "game": "g", "held": "", "case": "",
         "flags": "", "rows": [best], "best": best, "reentry": False, "dvp_tag": ""}
    x.update(k)
    return x


def test_reentry_row_uses_current_price_and_needs_edge():
    x = dict(_x(), score_entry=37.2)
    r = T.reentry_row(x, {"score": 57.6, "tier": "B"}, "2099-01-02T23:00:00Z")
    assert r["reentry"] == "1" and r["entry_price"] == 120.0 and r["score_entry"] == 57.6 and r["kelly_u"] > 0
    assert r["entry_at"] == r["pulled_at"] == "2099-01-02T23:00:00Z"
    x = dict(_x(best={"latest_price": "-128", "latest_fair": "0.5121"}), score_entry=37.2)
    assert T.reentry_row(x, {"score": 57.6, "tier": "B"}, "2099-01-02T23:00:00Z") is None   # no edge at the current price
    x = dict(_x(), score_entry=37.2)
    assert T.reentry_row(x, {"score": 57.6, "tier": "B"}, "2099-01-03T01:00:00Z") is None   # price over 60 min old


def _setup(monkeypatch, tmp_path, items, latest=57.6):
    monkeypatch.setattr(L, "LEDGER", str(tmp_path / "led.csv"))
    L._write(L.LEDGER, [], L.LEDGER_FIELDS)
    monkeypatch.setattr(T, "candidates", lambda date, led=None: [dict(i, rows=list(i["rows"])) for i in items()])
    monkeypatch.setattr(T, "live_candidates", lambda date: [])
    monkeypatch.setattr(L, "load_rotowire", lambda date: [])
    monkeypatch.setattr(T, "load_removed", lambda date: {})
    monkeypatch.setattr(T, "load_decisions", lambda date: {})
    monkeypatch.setattr(T, "save_decisions", lambda date, dec: None)
    monkeypatch.setattr(T, "_save_listed", lambda *a: None)
    monkeypatch.setattr(T, "_save_pre", lambda *a: None)
    monkeypatch.setattr(T, "sam_gate_on", lambda date: True)
    monkeypatch.setattr(CF, "find", lambda out: ([], []))
    monkeypatch.setattr(CF, "load", lambda date: {})
    monkeypatch.setattr(SS, "stores", lambda date: ({}, {}))
    monkeypatch.setattr(SS, "score", lambda row, **k: {"score": latest, "tier": SS.tier(latest), "parts": {}, "flags": []})


def test_gate_uses_entry_score_and_logs_reentry(monkeypatch, tmp_path):
    state = {"re": False}

    def items():
        out = [_x(score_entry=37.2)]
        if state["re"]:
            out = [_x(reentry=True, best={"score_entry": "57.6", "reentry": "1"}, price=120.0, stake=0.5, stake_raw=0.5)]
        return out
    _setup(monkeypatch, tmp_path, items)
    orig_write = L._write

    def w(path, rows, fields):
        orig_write(path, rows, fields)
        state["re"] = any(r.get("reentry") for r in rows)
    monkeypatch.setattr(L, "_write", w)
    out = T.build(D)
    new = [r for r in L._read(L.LEDGER) if r.get("reentry")]
    assert len(new) == 1 and float(new[0]["entry_price"]) == 120.0           # NEW entry at the current price
    assert out[0]["stake"] > 0                                                 # the re-entry is staked


def test_paper_entry_stays_paper_without_edge(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, lambda: [_x(best={"latest_price": "-128", "latest_fair": "0.5121"}, score_entry=37.2)])
    out = T.build(D)
    assert out[0]["stake"] == 0 and out[0]["held"].startswith("entry Sam 37.2 under 40")
    assert not [r for r in L._read(L.LEDGER) if r.get("reentry")]


def test_alt_rung_with_red_dvp_is_paper(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, lambda: [_x(**{"from": "Alt BET", "dvp_tag": "hurts"}, best={"score_entry": "52"})])
    out = T.build(D)
    assert out[0]["stake"] == 0 and out[0]["held"] == "paper: alt rung, DvP hurts the side"


def test_entry_score_pending_until_board_and_context(monkeypatch):
    calls = {"missing": ["script", "total"], "board": False}
    monkeypatch.setattr(SS, "score", lambda row, **k: {"score": 55.0, "tier": "C", "parts": {}, "fractions": {}, "flags": [],
                                                      "missing": list(calls["missing"])})
    monkeypatch.setattr(SS, "board_has", lambda d, p: calls["board"])
    r = {"date": D, "player": "A", "tip": "2099-01-03T01:00:00Z"}
    assert SS.freeze_when_ready(r) == "pending" and r["score_tier"] == "pending" and "score_entry" not in r
    assert "board" in r["score_flags"] and "script" in r["score_flags"]
    calls.update(board=True, missing=[])
    assert SS.freeze_when_ready(r) == "frozen" and r["score_entry"] == 55.0 and "scored after pending" in r["score_flags"]
    r2 = {"date": "2000-01-01", "player": "A", "tip": "2000-01-02T01:00:00Z", "score_tier": "pending"}
    assert SS.freeze_when_ready(r2) == "pending" and "score_entry" not in r2   # tipped while pending: never scored


def test_pending_row_is_held_on_tonights_list(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, lambda: [_x(best={"score_entry": "", "score_tier": "pending",
                                                   "score_flags": "pending score: board, script"}, score_entry=None)])
    monkeypatch.setattr(SS, "score", lambda row, **k: {"score": 60.0, "tier": "C", "parts": {}, "flags": []})
    out = T.build(D)
    assert out[0]["stake"] == 0 and out[0]["held"].startswith("pending score")


def test_missing_parts_stored_as_null_from_v25(monkeypatch):
    import json
    monkeypatch.setattr(SS, "score", lambda row, **k: {"score": 45.0, "tier": "paper", "parts": {}, "flags": [],
                                                      "fractions": {"dvp": 0.3, "form": 0.4, "edge": 0.5},
                                                      "missing": ["form"]})
    monkeypatch.setattr(SS, "board_has", lambda d, p: True)
    r = {"date": D, "player": "A", "tip": "2099-01-03T01:00:00Z", "rule_version": "v2.5"}
    assert SS.freeze_when_ready(r) == "frozen"
    fr = json.loads(r["score_fracs"])
    assert fr["form"] is None and fr["dvp"] == 0.3                       # missing form = null; a real neutral DvP stays 0.3
    r = {"date": D, "player": "A", "tip": "2099-01-03T01:00:00Z", "rule_version": "v2.4"}
    SS.freeze_when_ready(r)
    assert json.loads(r["score_fracs"])["form"] == 0.4                    # earlier versions unchanged


def test_v25_gate_and_tier_d():
    assert L.stake_min("v2.5") == 40 and L.stake_min("v2.4") == 50 and L.stake_min("v2.3") == 50
    assert SS.tier(45, "v2.5") == "D" and SS.tier(45, "v2.4") == "paper" and SS.tier(45) == "paper"
    assert SS.tier(39.9, "v2.5") == "paper" and SS.tier(55, "v2.5") == "C"


def test_scans_record_latest_for_alt_rows_and_nightly_finalizes(monkeypatch, tmp_path):
    from nbaprops.app import value as V
    monkeypatch.setattr(L, "LEDGER", str(tmp_path / "led.csv"))
    monkeypatch.setattr(V, "HERE", str(tmp_path))
    base = {"date": D, "player": "A", "market": "AST", "side": "over", "line": "2.5", "odds": "120", "tip": "2099-01-03T01:00:00Z",
            "kelly_u": "0.5", "pulled_at": "2099-01-02T18:00:00Z"}
    L._write(L.LEDGER, [dict(base, strategy="alt_mkt"), dict(base, strategy="ua_agree", player="B")], L.LEDGER_FIELDS)
    res = {("A", "AST", "over"): {"fair_mult": 0.5, "oa_fd_line": 2.5, "oa_fd_price": 115, "ev_mult": 0.07},
           ("B", "AST", "over"): {"fair_mult": 0.48, "oa_fd_line": 2.5, "oa_fd_price": 118, "ev_mult": 0.05}}
    V.refresh_latest(D, None, None, res=res)
    led = L._read(L.LEDGER)
    assert all(r.get("latest_fair") not in (None, "") for r in led)            # alt rungs included (12/14)
    led = L._read(L.LEDGER)
    led[0]["latest_at"] = "2099-01-03T00:30:00Z"                                # 30 min before tip: a real close
    led[1]["latest_at"] = "2099-01-02T16:50:00Z"                                # 11:50 AM for a 8 PM tip: not a close
    L._write(L.LEDGER, led, L.LEDGER_FIELDS)
    V.finalize_day(D)
    a, b = L._read(L.LEDGER)
    assert a.get("close_fair") not in (None, "") and b.get("close_fair") in (None, "")
    assert a.get("clv_ev") not in (None, "")
