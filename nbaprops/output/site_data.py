"""Data for the public site (scusebet.github.io): one JSON file per page under site/data/ (owner, 12/04 rebuild).

Public naming: "The model's staked list" (internally Tonight's bets), "Sam's rule" (internally Your rule). Never published:
BettingPros projections or DvP ranks (item 11: their terms bar republishing), the owner's placed bets, anything logged after
tip. Every units figure carries its basis (flat 1u or ¼K). Home tiles and the Records page read the same record.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import os

from nbaprops import config as C
from nbaprops.rules import ledger as L

LIVE_FORWARD_FROM = C.LIVE_FORWARD_FROM  # forward-only live record; earlier live rows are backfilled research
PUBLIC_NAMES = {"Tonight's bets (what you bet)": "The model's staked list", "Your rule: CNO +EV + BP agrees": "Sam's rule",
                "Near misses to your rule (not taken, flat 1u)": "Near misses to Sam's rule (not taken, flat 1u)",
                "Compare: Your rule": "Compare: Sam's rule", "Compare: Your rule without DvP green": "Compare: Sam's rule without DvP green"}
MAIN_KEYS = ["tonight", "cno_scr", "bets_all", "alt_mkt", "early_scan"]          # shown first on Records
HIDE_KEYS = {"ext_pick"}                                              # outside cards: not public
PART_LABELS = {"edge": "Market edge", "quality": "Market quality", "bp": "Projection Model", "dvp": "Matchup (DvP)",
               "move": "Line movement", "role": "Role", "form": "Form", "consensus": "Consensus", "price": "Price band",
               "script": "Game script", "minutes": "Minutes security", "total": "Game total", "rest": "Rest"}


def _n(v):
    return L._num(v)


def _dec(a):
    a = float(a)
    return 1 + (a / 100 if a > 0 else 100 / -a)


def _amer(p):
    if not p or p <= 0 or p >= 1:
        return None
    d = 1 / p
    return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


def _pub(label):
    return PUBLIC_NAMES.get(label, label.replace("Your rule", "Sam's rule").replace("your rule", "Sam's rule"))


def _t(s):
    s = str(s or "")
    if not s:
        return None
    s = s.replace(" ", "T")
    if not s.endswith("Z") and "+" not in s[10:]:
        s = s[:19] + "Z"
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


# ------------------------------------------------------------------ records (single source for home + Records)
def records(version="v2"):
    rec = L.record(version)
    out = []
    for x in rec["strategies"]:
        n = x["w"] + x["l"] + x["p"]
        k = x.get("key") or ""
        if (not n and k != "early_scan") or k in HIDE_KEYS or k.startswith("sam_part_"):
            continue
        out.append({"key": k, "label": _pub(x["label"]), "group": x.get("group"), "w": x["w"], "l": x["l"], "p": x["p"], "n": n,
                    "win": round(100 * x["w"] / max(x["w"] + x["l"], 1), 1), "flat": x["units"], "kelly": x.get("kelly_units"),
                    "roi": x.get("roi"), "clv": x.get("clv"), "clv_n": x.get("clv_n"),
                    "main": k in MAIN_KEYS})
    out.sort(key=lambda r: (MAIN_KEYS.index(r["key"]) if r["key"] in MAIN_KEYS else 99))
    return out


def _latest_learns():
    from nbaprops.rules import learns_feed as LF
    f = LF.load()
    return f[0] if f else None


def _grading_delayed(date):
    """A note when last night isn't graded: the nightly entry says delayed, or no entry exists for last night after
    5 AM ET (the nightly job runs at 4)."""
    from nbaprops.rules import learns_feed as LF
    y = (dt.date.fromisoformat(date) - dt.timedelta(days=1)).isoformat()
    e = next((x for x in LF.load() if x["date"] == y), None)
    if e and e.get("grading") == "delayed":
        return f"{y} results haven't been graded yet; they'll appear after the next grading run."
    from zoneinfo import ZoneInfo
    now = dt.datetime.now(ZoneInfo("America/New_York"))
    if e is None and now.date().isoformat() == date and now.hour >= 5:
        return f"{y} results haven't been graded yet; they'll appear after the next grading run."
    return ""


def sam_band_records():
    """First entry per prop by entry Sam band (under 40 / 40-49.9 / 50+), graded, flat 1u, with CLV and n."""
    from nbaprops.output import status as ST
    out = []
    for b in ST.bands():
        n = b["n"]
        out.append({"key": "sam_band_" + b["band"], "label": f"Entry Sam {b['band']} (first entry per prop, flat 1u)",
                    "group": "band", "w": b["w"], "l": b["l"], "p": 0, "n": n,
                    "win": round(100 * b["w"] / max(n, 1), 1), "flat": b["flat"], "kelly": None, "roi": b["roi"],
                    "clv": b["clv"], "clv_n": b["clv_n"], "main": True})
    return out


def staked_rows(version="v2"):
    """Graded staked-list picks (not held), each with its basis fields."""
    from nbaprops.rules import tonight as TN
    rr, rc = TN.record_rows(version)
    out = []
    for r, v in zip(rr, rc):
        if r.get("tn_held") or not _n(r.get("kelly_u")):
            continue
        price = _n(r.get("entry_price") or r.get("odds"))
        fair = _n(r.get("entry_fair") or r.get("our_prob") or r.get("oa_fair"))
        clv = _n(r.get("clv_ev"))
        clv = None if clv is None else round(100 * clv, 2) if abs(clv) < 1 else round(clv, 2)
        close = _n(r.get("close_fair"))
        out.append({"date": r["date"], "player": r["player"], "market": r["market"], "side": r["side"], "line": _n(r["line"]),
                    "price": price, "fair": fair, "close": _amer(close) if close else None, "clv": clv,
                    "stake": round(_n(r.get("kelly_u")) or 0, 2), "units_k": round(_n(r.get("profit_kelly")) or 0, 3),
                    "units_flat": round(_n(r.get("profit_u")) or 0, 3), "result": r["result"], "actual": r.get("actual"),
                    "logged": r.get("entry_at") or r.get("pulled_at"), "tip": r.get("tip"), "live": r.get("tn_case") == "live",
                    "ev": _n(r.get("entry_ev") or r.get("oa_ev"))})
    return sorted(out, key=lambda x: (x["date"], x["logged"] or ""))


def tiles(rec, rows):
    t = next((r for r in rec if r["key"] == "tonight"), None) or {"w": 0, "l": 0, "p": 0, "kelly": 0, "flat": 0, "clv": None, "clv_n": 0}
    c = [r["clv"] for r in rows if r["clv"] is not None]
    return {"w": t["w"], "l": t["l"], "p": t["p"], "kelly": t["kelly"], "flat": t["flat"], "clv": t["clv"], "clv_n": t.get("clv_n"),
            "beat": round(100 * sum(x > 0 for x in c) / len(c)) if c else None, "beat_k": sum(x > 0 for x in c), "beat_n": len(c)}


def _split(rows, keyf):
    agg = {}
    for r in rows:
        k = keyf(r)
        if k is None:
            continue
        a = agg.setdefault(k, {"k": k, "n": 0, "w": 0, "l": 0, "flat": 0.0})
        a["n"] += 1
        a["w"] += r["result"] == "W"
        a["l"] += r["result"] == "L"
        a["flat"] += r["units_flat"]
    for a in agg.values():
        a["flat"] = round(a["flat"], 2)
        a["roi"] = round(100 * a["flat"] / a["n"], 1) if a["n"] else None
    return list(agg.values())


def band(p):
    if p is None:
        return None
    return ("-151 or shorter" if p <= -151 else "-150 to -111" if p <= -111 else "-110 to -101" if p < 100 else
            "+100 to +199" if p < 200 else "+200 to +299" if p < 300 else "+300 or longer")


def charts(rows):
    nights = {}
    for r in rows:
        n = nights.setdefault(r["date"], {"date": r["date"], "n": 0, "w": 0, "l": 0, "flat": 0.0, "kelly": 0.0, "exp": 0.0, "exp_n": 0, "clv": []})
        n["n"] += 1
        n["w"] += r["result"] == "W"
        n["l"] += r["result"] == "L"
        n["flat"] += r["units_flat"]
        n["kelly"] += r["units_k"]
        if r["fair"] and r["result"] in ("W", "L"):
            n["exp"] += r["fair"]
            n["exp_n"] += 1
        if r["clv"] is not None:
            n["clv"].append(r["clv"])
    series, cf, ck = [], 0.0, 0.0
    for d in sorted(nights):
        n = nights[d]
        cf += n["flat"]
        ck += n["kelly"]
        dec = n["w"] + n["l"]
        series.append({"date": d, "n": n["n"], "w": n["w"], "l": n["l"], "cum_flat": round(cf, 2), "cum_kelly": round(ck, 2),
                       "clv": round(sum(n["clv"]) / len(n["clv"]), 2) if n["clv"] else None, "clv_n": len(n["clv"]),
                       "win": round(100 * n["w"] / dec, 1) if dec else None,
                       "exp": round(100 * n["exp"] / n["exp_n"], 1) if n["exp_n"] else None})
    allc = [x for r in rows for x in ([r["clv"]] if r["clv"] is not None else [])]
    evb = lambda r: None if r["ev"] is None else ("0-2%" if r["ev"] < 0.02 else "2-4%" if r["ev"] < 0.04 else "4%+")  # noqa: E731
    cal = {}
    for r in rows:
        if r["fair"] and r["result"] in ("W", "L"):
            lo = math.floor(r["fair"] * 20) * 5
            c = cal.setdefault(lo, {"lo": lo, "n": 0, "pred": 0.0, "hit": 0})
            c["n"] += 1
            c["pred"] += r["fair"]
            c["hit"] += r["result"] == "W"
    calib = [{"bucket": f"{c['lo']}-{c['lo'] + 5}%", "n": c["n"], "pred": round(100 * c["pred"] / c["n"], 1),
              "actual": round(100 * c["hit"] / c["n"], 1)} for c in sorted(cal.values(), key=lambda c: c["lo"])]
    order = {"band": ["-151 or shorter", "-150 to -111", "-110 to -101", "+100 to +199", "+200 to +299", "+300 or longer"],
             "ev": ["0-2%", "2-4%", "4%+"]}
    srt = lambda xs, o=None: sorted(xs, key=lambda a: o.index(a["k"]) if o and a["k"] in o else a["k"])  # noqa: E731
    return {"series": series, "clv_avg": round(sum(allc) / len(allc), 2) if allc else None, "clv_n": len(allc),
            "by_market": srt(_split(rows, lambda r: r["market"])), "by_side": srt(_split(rows, lambda r: r["side"])),
            "by_band": srt(_split(rows, lambda r: band(r["price"])), order["band"]),
            "by_ev": srt(_split(rows, evb), order["ev"]), "calibration": calib, "cal_min": 30}


def live_records():
    """Live rows: backfilled research (before LIVE_FORWARD_FROM) vs. the forward-only record."""
    from nbaprops.rules import livepastes as LP
    out = {}
    for name, keep in (("backfilled", lambda d: d < LIVE_FORWARD_FROM), ("forward", lambda d: d >= LIVE_FORWARD_FROM)):
        seen = {}
        for r in sorted(LP.read(), key=lambda r: r["at"]):
            if not keep(r["date"]) or r.get("result") not in ("W", "L", "P") or (_n(r.get("ev")) or 0) <= 0:
                continue
            seen.setdefault((r["date"], r["player"], r["market"], r["side"], r["line"]), r)
        q = list(seen.values())
        cl = [_n(r.get("clv_ev")) for r in q if _n(r.get("clv_ev")) is not None]
        w, lo = sum(r["result"] == "W" for r in q), sum(r["result"] == "L" for r in q)
        out[name] = {"n": len(q), "w": w, "l": lo, "p": sum(r["result"] == "P" for r in q),
                     "flat": round(sum(_n(r.get("profit_u")) or 0 for r in q), 2),
                     "win": round(100 * w / max(w + lo, 1), 1), "clv": round(sum(cl) / len(cl), 2) if cl else None, "clv_n": len(cl)}
    return out


# ------------------------------------------------------------------ tonight
def _board(date):
    p = os.path.join(L.HERE, f"bp_props_{date}.csv")
    from nbaprops.sources.rotowire import norm
    return {norm(r["player"]): r for r in csv.DictReader(open(p))} if os.path.exists(p) else {}


def _rotowire(date):
    import glob
    from nbaprops.sources.rotowire import norm
    fs = sorted(glob.glob(os.path.join(L.HERE, "history", date, "rotowire_*.json")))
    try:
        return {norm(p["name"]): p.get("status") or "" for p in json.load(open(fs[-1]))} if fs else {}
    except (OSError, ValueError):
        return {}


def _form10(date, player, market, side, line):
    from nbaprops.sources import espn_form as EF
    from nbaprops.sources.rotowire import norm
    try:
        logs = json.load(open(os.path.join(L.HERE, "history", date, f"espn_form_{date}.json"))).get(norm(player)) or []
    except (OSError, ValueError):
        return None
    f = EF.form_fields(logs, market, side, float(line)).get("form_l10")
    return f.replace("-", "/") if f else None


def tonight(date, now=None):
    from nbaprops.rules import matchups as M
    from nbaprops.rules import tonight as TN
    from nbaprops.pricing import samscore as SS
    from nbaprops.sources import gamectx as G
    from nbaprops.sources.rotowire import norm
    now = now or dt.datetime.now(dt.timezone.utc)
    board, rw = _board(date), _rotowire(date)
    games = M.rank(date)
    by_team = {}
    for g in games:
        for t in (g["game"] or "").split(" @ "):
            by_team[t] = g
    w = SS.active_weights()
    try:                                               # Unabated's FanDuel lines (no board before noon): player -> game, props per game
        from nbaprops.app import value as V
        store = json.load(open(V.ua_store_path(date)))
    except Exception:  # noqa: BLE001
        store = {}
    def game_of_teams(ts):
        for t in ts or []:
            g = by_team.get(G.team(t))
            if g:
                return g
        return None
    p_game, posted = {}, {}
    for e in store.values():
        g = game_of_teams(e.get("teams"))
        if g:
            p_game.setdefault(norm(e["player"]), g)
            posted.setdefault(g["game"], set()).add((e["player"], e["market"]))
    picks, tracked = [], []
    for x in TN.payload(date):
        if not x.get("stake") or x["stake"] <= 0 or x.get("live"):
            continue                                    # in-game bets are logged after tip: never a pick here
        tip, logged = _t(x.get("tip")), _t(x.get("entry_at") or x.get("price_at"))
        if tip and logged and logged > tip:
            continue                                    # logged after tip: never a pick
        b = board.get(norm(x["player"])) or {}
        team = G.team(b.get("team"))
        g = by_team.get(team) or p_game.get(norm(x["player"])) or {}
        mn = G.minutes(x["player"], date)
        parts = x.get("score_parts") or {}
        bars = [{"k": k, "label": PART_LABELS.get(k, k), "pts": round(_n(parts.get(k)) or 0, 1), "max": w.get(k)}
                for k in PART_LABELS if w.get(k)]
        row = {"player": x["player"], "team": team, "game": g.get("game"), "market": x["market"], "side": x["side"],
               "line": x["line"], "price": x.get("price"), "price_now": x.get("price_now") or x.get("price"),
               "ev": x.get("ev"), "fair": x.get("fair_entry"), "fair_odds": _amer(x.get("fair_entry")),
               "sources": x.get("sources"), "score": x.get("score"), "tier": x.get("tier"), "bars": bars,
               "stake": x["stake"], "logged": logged.isoformat().replace("+00:00", "Z") if logged else None,
               "tip": tip.isoformat().replace("+00:00", "Z") if tip else None,
               "min_before": round((tip - logged).total_seconds() / 60) if tip and logged else None,
               "status": "upcoming" if tip and now < tip else "started",
               "injury": rw.get(norm(x["player"])) or "active", "records": [_pub(r) for r in x.get("records") or []],
               "minutes": {"avg5": round(mn[0], 1), "avg15": round(mn[1], 1) if mn[1] is not None else None,
                           "pf": round(mn[2], 1) if mn[2] is not None else None} if mn else None,
               "form10": _form10(date, x["player"], x["market"], x["side"], x["line"]),
               "matchup": {"score": g.get("score"), "tier": g.get("tier"), "lean": g.get("lean")} if g else None}
        (picks if (x.get("score") or 0) >= 50 else tracked).append(row)
    gl = []
    for g in games:
        f = g.get("facts") or {}
        gl.append({"game": g["game"], "tip": g.get("tip"), "status": g.get("status"), "spread": f.get("spread"), "total": f.get("total"),
                   "score": g["score"], "tier": g["tier"], "lean": g["lean"], "win_prob": f.get("win_prob"),
                   "out": f.get("out") or {}, "flags": f.get("flags") or [],
                   "posted": len(posted.get(g["game"], ())),
                   "qualify": sum(1 for p in picks + tracked if p.get("game") == g["game"])})
    return {"picks": picks, "tracked": tracked, "games": gl}


def matchups(date):
    from nbaprops.rules import matchups as M
    rows = M.rank(date)
    for r in rows:                                     # public: no BettingPros DvP average (their terms)
        r["facts"].pop("dvp", None)
        r["parts"].pop("defense", None)
    return {"rows": rows, "weights": {k: v for k, v in M.WEIGHTS.items()}, "labels": M.LABELS}


def method():
    from nbaprops.pricing import samscore as SS
    from nbaprops.rules import learns as LR
    w = SS.active_weights()
    from nbaprops.rules import learns_feed as LF
    feed = LF.load()[:40]                              # 12/14: the nightly learns feed (public-safe), newest first
    return {"weights": [{"k": k, "label": PART_LABELS.get(k, k), "w": w.get(k)} for k in PART_LABELS],
            "versions": [{"v": v, "from": f, "note": C.RULE_NOTES.get(v, "")} for v, f in C.RULE_VERSIONS],
            "feed": feed, "caps": {"player": 1.5, "game": 3.5, "night": 8}}


def last_night(date, rows):
    """Yesterday's staked list as it was listed (rule version of its slate), with results once graded (owner, 12/05)."""
    from nbaprops.pricing import samscore as SS
    from nbaprops.rules import tonight as TN
    y = (dt.date.fromisoformat(date) - dt.timedelta(days=1)).isoformat()
    graded = {(r["player"], r["market"], r["side"], r["line"]): r for r in rows if r["date"] == y}
    out = []
    for x in TN.payload(y):
        if not x.get("stake") or x["stake"] <= 0:
            continue
        logged, tip = _t(x.get("entry_at") or x.get("price_at")), _t(x.get("tip"))
        live = bool(x.get("live")) or (logged and tip and logged >= tip)
        g = graded.get((x["player"], x["market"], x["side"], _n(x["line"])))
        se = _n(x.get("score_entry")) if x.get("score_entry") is not None else _n(x.get("score"))
        out.append({"player": x["player"], "market": x["market"], "side": x["side"], "line": x["line"], "price": x.get("price"),
                    "ev": x.get("ev"), "stake": x["stake"], "score": se, "tier": SS.tier(se) if se is not None else "",
                    "logged": logged.isoformat().replace("+00:00", "Z") if logged else None,
                    "min_before": None if live or not (tip and logged) else round((tip - logged).total_seconds() / 60),
                    "tag": "in-game" if live else "pregame", "version": L.rule_version({"date": y}),
                    "result": g["result"] if g else None, "actual": g["actual"] if g else None,
                    "units_k": g["units_k"] if g else None})
    return {"date": y, "rows": out}


def split_staked(rows):
    """The staked list split into pregame and in-game rows: W-L, units (flat, ¼K) and CLV for each (owner, 12/05)."""
    out = []
    for tag, keep in (("pregame", lambda r: not r["live"]), ("in-game", lambda r: r["live"])):
        q = [r for r in rows if keep(r) and r["result"] in ("W", "L", "P")]
        w, lo, p = (sum(r["result"] == k for r in q) for k in ("W", "L", "P"))
        c = [r["clv"] for r in q if r["clv"] is not None]
        flat = round(sum(r["units_flat"] for r in q), 2)
        out.append({"key": "staked_" + tag, "label": f"The model's staked list: {tag}", "w": w, "l": lo, "p": p, "n": len(q),
                    "win": round(100 * w / max(w + lo, 1), 1), "flat": flat, "kelly": round(sum(r["units_k"] for r in q), 2),
                    "roi": round(100 * flat / len(q), 1) if q else None, "clv": round(sum(c) / len(c), 2) if c else None,
                    "clv_n": len(c), "main": True})
    return out


def build(date, now=None):
    rec = records("v2")
    rows = staked_rows("v2")
    hist = [dict(r, units_label="¼K") for r in rows]
    i = next((k for k, r in enumerate(rec) if r["key"] == "tonight"), -1)
    rec[i + 1:i + 1] = split_staked(rows)              # pregame / in-game right under the staked list
    rec += sam_band_records()                          # v2.5 (owner, 12/14): record by entry Sam band
    tl, ch = tiles(rec, rows), charts(rows)
    ch.update(clv_avg=tl["clv"], clv_n=tl["clv_n"])     # one CLV figure everywhere (the record's)
    return {"tonight": dict(tonight(date, now), date=date, tiles=tl, last_night=last_night(date, rows)),
            "matchups": dict(matchups(date), date=date),
            "records": {"records": rec, "tiles": tl, "charts": ch, "live": live_records(),
                        "learns": _latest_learns(), "grading_delayed": _grading_delayed(date),
                        "live_from": LIVE_FORWARD_FROM},
            "history": {"rows": hist},
            "method": method()}
