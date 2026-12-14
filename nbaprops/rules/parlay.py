"""Parlay candidates (owner, 12/14). FanDuel legs combined across games, built only on a day the owner sets a profit boost.

Rules v3 (owner, 12/14 third pass; rows logged before it keep their rule tag, "parlay v1" / "parlay v2"):
- No boost set: no parlays ("no boost today, parlays off"). Boost set: legs need EV >= LEG_MIN_EV (-1%) with
  LEG_MIN_SOURCES (3)+ sources, no outlier flag (EV over C.OUTLIER_EV with under C.OUTLIER_MIN_SOURCES sources) or stale
  flag (EV LEG_MAX_EV+ or the price unseen for FRESH_ZERO_MIN min), Sam 30+, DvP not hurting, projection support as v2.
  "High confidence" = +0.5% EV with 5+ sources (HC_MIN_EV / HC_MIN_SOURCES); a parlay is HC when every leg is.
- Boost cushion = boosted EV minus the boost-alone EV: what the legs add (+) or cost (-) on top of the boost.
- Picks: ¼K capped PICK_CAP until PICK_CAP_N graded parlays; after that, if their average CLV is above 0, ¼K capped at
  the boost's $ max (--cap-usd / --unit-usd), else PICK_CAP. CLV = the legs' last fair price before tip (CNO / Unabated
  stores) against the price taken.
v2 rules below (kept for history; the leg EV / sources lines are replaced by v3 above):

Rules (owner, 12/14 second pass):
1. Boost: 0% unless set for the day (`--boost 0.25`). When set, each parlay shows unboosted EV, boosted EV and the boost
   alone (the same parlay at exactly fair: boost x (1 - fair probability)). `--cap-usd` = FanDuel's max stake on the
   boost; with `--unit-usd` (dollars per 1u) a stake never goes over it.
2. Legs: EV at least LEG_MIN_EV with LEG_MIN_SOURCES+ sources (CNO books or Unabated sources); below that the EV is inside
   the fair-price error. Under LEG_MAX_EV (bigger = a stale price), FD up to +LEG_MAX_ODDS, DvP not hurting the side.
   Leg Sam under SAM_OUT is out; under SAM_PAPER is marked "paper-grade". One leg per player.
3. Projection: only "agrees" (a real projection on the bet's side of the bet line) earns projection points.
   "proj beats main" (the projection beats FanDuel's main line, the alt within LEG_STRETCH of it) and "close + DvP"
   (within LEG_STRETCH short, DvP helping) still qualify on market EV, labelled "market only", 0 projection points.
   A placeholder projection (Proj*) never counts as support.
4. Parlay Sam (0-100, its own score): 25 unboosted EV (full at +EV_FULL) + 15 fair-price confidence (the weakest leg's
   sources and freshness) + 30 weakest-leg Sam + 20 projection (share of legs that agree) + 10 DvP (share it helps).
5. Best combos: 2 to MAX_LEGS legs from different games; each leg in at most LEG_MAX_USES of the top TOP_N.
6. Stakes: the generated top 5 are paper (0u, flat 1u record). The owner's picks (`--pick 1,3,5`) log at ¼K on the
   (boosted) price, capped PICK_CAP until the parlay record has PICK_CAP_N graded entries.
Graded nightly from ESPN / NBA.com box scores: all legs win = W, any loss = L, a void leg is dropped (price recomputed).
Ledger: history/parlay_ledger.csv. Display and its own record only: not part of Tonight's bets.

    python3 -m nbaprops.rules.parlay [--date D] [--boost 0.25] [--cap-usd 25] [--unit-usd 10] [--pick 1,3,5]
                                     [--grade D] [--record]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import itertools
import json
import os
from zoneinfo import ZoneInfo

RULE = "parlay v3"
MAX_LEGS = 3
LEG_MIN_EV = -0.01
LEG_MIN_SOURCES = 3
HC_MIN_EV = 0.005
HC_MIN_SOURCES = 5
LEG_MAX_EV = 0.15
LEG_MAX_ODDS = 500
LEG_STRETCH = 0.15
SAM_OUT = 30
SAM_PAPER = 50
EV_FULL = 0.05               # unboosted parlay EV that earns the full 25
FRESH_FULL_MIN, FRESH_ZERO_MIN = 60, 240
MAX_POOL = 14
TOP_N = 5
LEG_MAX_USES = 2
PICK_CAP = 0.25
PICK_CAP_N = 30
ET = ZoneInfo("America/New_York")
FIELDS = ["date", "rule", "kind", "key", "tip", "legs", "n_legs", "odds", "boosted_odds", "fair_odds", "ev", "ev_boost",
          "ev_boost_alone", "cushion", "hc", "boost", "cap_usd", "sam", "stake", "logged_at", "result", "actual", "profit_u",
          "flat_u", "clv_ev", "note"]
RECONSTRUCTED = "reconstructed (time approximated)"   # 12/14: the 5 v1 rows restored from the session output
COMBO = {"PTS": ("PTS",), "REB": ("REB",), "AST": ("AST",), "3PM": ("3PM",), "P+A": ("PTS", "AST"), "P+R": ("PTS", "REB"),
         "R+A": ("REB", "AST"), "PRA": ("PTS", "REB", "AST")}
LABEL = {"agrees": "proj agrees", "main": "market only (proj beats main)", "close": "market only (close + DvP)"}


def _here():
    from nbaprops.rules import ledger as L
    return L.HERE


def _ledger():
    return os.path.join(_here(), "history", "parlay_ledger.csv")


def read(date=None):
    try:
        rows = list(csv.DictReader(open(_ledger())))
    except OSError:
        return []
    return [r for r in rows if date is None or r["date"] == date]


def _write(rows):
    p = _ledger()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _dec(a):
    a = float(a)
    return 1 + (a / 100 if a > 0 else 100 / -a)


def _amer(d):
    return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


# ------------------------------------------------------------------ settings
def _day_path(date):
    return os.path.join(_here(), "history", date, "parlay_boost.json")


def _global_path():
    return os.path.join(_here(), "history", "parlay_settings.json")


def _load(p):
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        return {}


def settings(date):
    """{'boost': 0.0 unless set for the day, 'cap_usd': None, 'unit_usd': None}."""
    d, g = _load(_day_path(date)), _load(_global_path())
    return {"boost": float(d.get("boost") or 0.0), "cap_usd": d.get("cap_usd"), "unit_usd": g.get("unit_usd")}


def set_day(date, boost=None, cap_usd=None):
    d = _load(_day_path(date))
    if boost is not None:
        d["boost"] = float(boost)
    if cap_usd is not None:
        d["cap_usd"] = float(cap_usd)
    os.makedirs(os.path.dirname(_day_path(date)), exist_ok=True)
    json.dump(d, open(_day_path(date), "w"))


def set_unit(usd):
    g = _load(_global_path())
    g["unit_usd"] = float(usd)
    os.makedirs(os.path.dirname(_global_path()), exist_ok=True)
    json.dump(g, open(_global_path(), "w"))


# ------------------------------------------------------------------ legs
def support(side, line, main, proj, dvp_tag):
    """'agrees' / 'main' / 'close' / None (see the module doc). proj None = no real projection."""
    if proj is None:
        return None
    s = 1 if side == "over" else -1
    if s * (proj - line) > 0:
        return "agrees"
    if main is not None and s * (proj - main) > 0 and abs(line - proj) <= LEG_STRETCH * max(proj, 0.5):
        return "main"
    if dvp_tag == "helps" and abs(line - proj) <= LEG_STRETCH * line:
        return "close"
    return None


def _games(date):
    from nbaprops.sources.rotowire import norm
    try:
        return {norm(r["player"]): r.get("event_id") or r.get("team")
                for r in csv.DictReader(open(os.path.join(_here(), f"bp_props_{date}.csv")))}
    except OSError:
        return {}


def _placeholder(date, player, market):
    try:
        from nbaprops.pricing import projctx as P
        from nbaprops.sources.rotowire import norm
        r = P.load(date)[0].get((norm(player), market)) or {}
        return str(r.get("placeholder") or "").lower() in ("1", "true", "yes")      # the board's Proj* flag
    except Exception:  # noqa: BLE001
        return False


def _leg_sam(date, x):
    try:
        from nbaprops.pricing import samscore as SS
        sc, _ = SS.for_paste(date, {"player": x["player"], "market": x["market"], "side": x["side"], "line": x["line"],
                                    "odds": x["odds"], "ev": x["ev"], "books": x["books"]})
        return sc
    except Exception:  # noqa: BLE001
        return None


def freshness(seen, now=None):
    """1 if the price was seen in the last hour, falling to 0 at four hours; 0.5 if unknown."""
    if not seen:
        return 0.5
    now = now or dt.datetime.now(dt.UTC)
    try:
        t = dt.datetime.strptime(str(seen)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.UTC)
    except ValueError:
        return 0.5
    m = (now - t).total_seconds() / 60
    return max(0.0, min(1.0, (FRESH_ZERO_MIN - m) / (FRESH_ZERO_MIN - FRESH_FULL_MIN)))


def confidence(x, now=None):
    return round(0.5 * min((x.get("books") or 0) / 10, 1.0) + 0.5 * freshness(x.get("seen"), now), 3)


def candidates(date, cno, ua, now=None):
    """Every FanDuel leg with EV > 0 from the day's open stores, classified: -> list with 'why_out' ('' = qualifies)."""
    from nbaprops.pricing import projctx as P
    from nbaprops.rules import screener as S
    from nbaprops.sources.rotowire import norm
    mains, games = S.fd_main_lines(date), _games(date)
    raw = [dict(e, odds=e.get("odds"), src="CNO", seen=e.get("last_seen")) for e in cno]
    raw += [dict(e, odds=e.get("price"), src="Unabated", seen=e.get("at")) for e in ua if e.get("price") is not None]
    out = []
    for c in raw:
        try:
            ev, odds, line = float(c["ev"]), float(c["odds"]), float(c["line"])
        except (TypeError, ValueError, KeyError):
            continue
        if ev < LEG_MIN_EV or int(c.get("books") or 0) < LEG_MIN_SOURCES or c.get("fair") in (None, ""):
            continue
        pc = P.context(date, c["player"], c["market"], c["side"], line)
        proj = pc.get("proj_cal", pc.get("proj")) if pc.get("proj") is not None else None
        ph = proj is not None and _placeholder(date, c["player"], c["market"])
        dv = P.dvp_of(date, c["player"], c["market"])
        tag = P.dvp_effect(c["side"], dv)
        main = mains.get((norm(c["player"]), c["market"]))
        sup = support(c["side"], line, main, None if ph else proj, tag)
        x = {"player": c["player"], "market": c["market"], "side": c["side"], "line": line, "main": main, "odds": odds,
             "fair": float(c["fair"]), "ev": ev, "books": int(c.get("books") or 0), "src": c["src"], "tip": c.get("tip") or "",
             "game": games.get(norm(c["player"])) or c.get("event") or c["player"], "proj": proj, "placeholder": ph,
             "dvp": dv, "dvp_tag": tag or "", "support": sup, "seen": c.get("seen")}
        x["sam"] = _leg_sam(date, x)
        x["conf"] = confidence(x, now)
        from nbaprops import config as C
        x["hc"] = ev >= HC_MIN_EV and x["books"] >= HC_MIN_SOURCES
        why = []
        if ev >= LEG_MAX_EV or freshness(x["seen"], now) == 0:
            why.append("stale price")
        if ev > C.OUTLIER_EV and x["books"] < C.OUTLIER_MIN_SOURCES:
            why.append("outlier EV")
        if odds > LEG_MAX_ODDS:
            why.append(f"over +{LEG_MAX_ODDS}")
        if tag == "hurts":
            why.append("DvP hurts")
        if not sup:
            why.append("placeholder projection" if ph else "projection against it")
        if x["sam"] is None or x["sam"] < SAM_OUT:
            why.append(f"Sam {x['sam'] if x['sam'] is not None else '–'} (needs {SAM_OUT})")
        x["why_out"] = "; ".join(why)
        x["score"] = (x["sam"] or 0) / 100 + (1 if sup == "agrees" else 0) + (0.3 if tag == "helps" else 0) + 5 * ev
        out.append(x)
    best = {}
    for x in sorted(out, key=lambda x: (bool(x["why_out"]), -x["score"])):  # one per player, a qualifying leg first
        best.setdefault(norm(x["player"]), x)
    return sorted(best.values(), key=lambda x: (bool(x["why_out"]), -x["score"]))


def legs(date, cno, ua, now=None):
    return [x for x in candidates(date, cno, ua, now) if not x["why_out"]]


# ------------------------------------------------------------------ pricing and score
def price(ls, boost):
    d = p = 1.0
    for x in ls:
        d *= _dec(x["odds"])
        p *= x["fair"]
    db = 1 + (d - 1) * (1 + boost)
    return d, db, p, p * d - 1, p * db - 1


def boost_alone(p, boost):
    """EV the boost gives the same parlay priced at exactly fair."""
    return boost * (1 - p)


def parlay_sam(ls, ev):
    sams = [x["sam"] for x in ls if x.get("sam") is not None]
    s = (25 * max(0.0, min(ev / EV_FULL, 1.0)) + 15 * min(x.get("conf", 0.5) for x in ls)
         + 30 * (min(sams) if sams else 0) / 100
         + 20 * sum(x["support"] == "agrees" for x in ls) / len(ls)
         + 10 * sum(x.get("dvp_tag") == "helps" for x in ls) / len(ls))
    return round(s, 1)


def priced(ls, st, stake_fn=None):
    d, db, p, ev, evb = price(ls, st["boost"])
    r = {"legs": list(ls), "odds": _amer(d), "boosted_odds": _amer(db), "fair_odds": _amer(1 / p), "ev": ev, "ev_boost": evb,
         "ev_boost_alone": boost_alone(p, st["boost"]), "cushion": evb - boost_alone(p, st["boost"]),
         "hc": all(x.get("hc") for x in ls), "boost": st["boost"], "sam": parlay_sam(ls, ev),
         "tip": min((x["tip"] for x in ls if x["tip"]), default=""), "stake": 0.0}
    if stake_fn:
        r["stake"] = stake_fn(p, db)
    return r


def build(date, lg, st):
    pool, out = lg[:MAX_POOL], []
    for n in range(2, MAX_LEGS + 1):
        for combo in itertools.combinations(pool, n):
            if len({x["game"] for x in combo}) < n:
                continue
            r = priced(combo, st)
            if r["ev_boost"] > 0:
                out.append(r)
    out.sort(key=lambda r: (-r["sam"], -r["ev"]))
    best, uses = [], {}
    for r in out:
        ids = [_lid(x) for x in r["legs"]]
        if any(uses.get(i, 0) >= LEG_MAX_USES for i in ids):
            continue
        for i in ids:
            uses[i] = uses.get(i, 0) + 1
        best.append(r)
        if len(best) == TOP_N:
            break
    return best


def _lid(x):
    return (x["player"], x["market"], x["side"], float(x["line"]))


def _leg_txt(x):
    return f"{x['player']}|{x['market']}|{x['side']}|{float(x['line']):g}|{float(x['odds']):g}"


def _key(ls):
    return " + ".join(sorted(f"{x['player']} {x['market']} {x['side'][0]}{float(x['line']):g}" for x in ls))


def _short(x):
    parts = [w for w in x["player"].split() if w.rstrip(".").lower() not in ("jr", "sr", "ii", "iii", "iv")]
    return f"{parts[-1] if len(parts) > 1 else x['player']} {x['market']} {x['side'][0]}{float(x['line']):g}"


def _row(date, kind, r, st, now):
    return {"date": date, "rule": RULE, "kind": kind, "key": ("PICK: " if kind == "pick" else "") + _key(r["legs"]), "tip": r["tip"],
            "legs": ";".join(_leg_txt(x) for x in r["legs"]), "n_legs": len(r["legs"]), "odds": r["odds"],
            "boosted_odds": r["boosted_odds"], "fair_odds": r["fair_odds"], "ev": round(r["ev"], 4),
            "ev_boost": round(r["ev_boost"], 4), "ev_boost_alone": round(r["ev_boost_alone"], 4), "cushion": round(r["cushion"], 4),
            "hc": "HC" if r["hc"] else "", "boost": st["boost"],
            "cap_usd": st.get("cap_usd") or "", "sam": r["sam"], "stake": r["stake"], "logged_at": now, "result": "",
            "actual": "", "profit_u": "", "flat_u": ""}


# ------------------------------------------------------------------ logging
def _view_path(date):
    return os.path.join(_here(), "history", date, f"parlay_view_{date}.json")


def view(date):
    return _load(_view_path(date))


def _save_view(date, v):
    os.makedirs(os.path.dirname(_view_path(date)), exist_ok=True)
    json.dump(v, open(_view_path(date), "w"), indent=1, default=str)


def scan(date, cno, ua, now=None):
    """Build the leg list and today's top combos; log new combos as paper (first sighting). -> new ledger rows."""
    from nbaprops.rules import ledger as L
    now = now or L.utc_now()
    st = settings(date)
    v = view(date)
    if not st["boost"]:
        _save_view(date, {"at": now, "settings": st, "off": True, "legs": [], "parlays": [], "picked": v.get("picked", [])})
        return []
    cands = candidates(date, cno, ua)
    lg = [x for x in cands if not x["why_out"]]
    top = build(date, lg, st)
    _save_view(date, {"at": now, "settings": st, "legs": lg, "out": [x for x in cands if x["why_out"]][:15],
                      "parlays": top, "picked": v.get("picked", [])})
    rows = read()
    have = {(r["date"], r["key"]) for r in rows}
    new = [_row(date, "top", r, st, now) for r in top if (date, _key(r["legs"])) not in have]
    if new:
        _write(rows + new)
    return new


def proven(r):
    """Logged before its first tip on a real timestamp. Reconstructed rows never count as before-tip proof."""
    if RECONSTRUCTED in (r.get("note") or "") or not r.get("logged_at") or not r.get("tip"):
        return False
    return str(r["logged_at"])[:19] < str(r["tip"])[:19]


def graded_count():
    return sum(r["result"] in ("W", "L") for r in read())


def avg_clv():
    v = [float(r["clv_ev"]) for r in read() if r["result"] in ("W", "L") and r.get("clv_ev") not in (None, "")]
    return sum(v) / len(v) if v else None


def pick_stake(p, db, st):
    """¼K on the (boosted) price, capped PICK_CAP until PICK_CAP_N graded, and at the boost's $ cap when known."""
    k = (p * db - 1) / (db - 1) / 4 * 100 if db > 1 else 0
    usd_cap = float(st["cap_usd"]) / float(st["unit_usd"]) if st.get("cap_usd") and st.get("unit_usd") else None
    clv = avg_clv() if graded_count() >= PICK_CAP_N else None
    cap = usd_cap if (clv is not None and clv > 0 and usd_cap is not None) else PICK_CAP
    s = max(0.0, min(k, cap))
    if usd_cap is not None:
        s = min(s, usd_cap)
    return round(s, 2)


def _resolve(date, tokens, now=None):
    """Leg numbers (1-based in today's leg list) or player names -> legs; a name may pick a leg that misses the rules."""
    from nbaprops.rules import reeval as RE
    from nbaprops.sources.rotowire import norm
    v = view(date)
    lg = v.get("legs") or []
    pool = None
    out = []
    for t in tokens:
        t = str(t).strip()
        if t.isdigit():
            i = int(t)
            if not 1 <= i <= len(lg):
                raise SystemExit(f"leg numbers must be 1..{len(lg)}")
            out.append(lg[i - 1])
            continue
        if pool is None:
            pool = candidates(date, *RE.stores(date), now=now)
        hit = [x for x in pool if norm(t) in norm(x["player"])]
        if len(hit) != 1:
            raise SystemExit(f"'{t}': {len(hit)} matching +EV legs today")
        out.append(hit[0])
    return out


def pick(date, tokens, log_it=True, now=None, legs_=None):
    """Price the owner's own parlay and (by default) log it as a pick."""
    from nbaprops.rules import ledger as L
    now = now or L.utc_now()
    st = settings(date)
    chosen = legs_ or _resolve(date, tokens, now)
    r = priced(chosen, st, lambda p, db: pick_stake(p, db, st))
    r["same_game"] = len({x["game"] for x in chosen}) < len(chosen)
    if log_it:
        rows = read()
        if (date, "PICK: " + _key(chosen)) not in {(x["date"], x["key"]) for x in rows}:
            _write(rows + [_row(date, "pick", r, st, now)])
        v = view(date)
        v.setdefault("picked", [])
        if all(_key(q["legs"]) != _key(chosen) for q in v["picked"]):
            v["picked"].append(r)
            _save_view(date, v)
    return r


# ------------------------------------------------------------------ grading
def grade(date, log_=print):
    from nbaprops.rules import longshot as LS
    from nbaprops.sources import espn as E
    rows = read()
    todo = [r for r in rows if r["date"] == date and not r["result"]]
    if not todo:
        return 0
    box = E.finals(date, refresh=True, log=log_)
    n = 0
    for r in todo:
        res, d, acts, ok = "W", 1.0, [], True
        for t in r["legs"].split(";"):
            player, mk, side, line, odds = t.split("|")
            p = LS._find(box, player)
            if p is None:
                ok = False
                break
            if not p.get("played"):
                acts.append("DNP")
                continue                                 # void leg: dropped from the price
            a = sum(p.get(k) or 0 for k in COMBO[mk])
            acts.append(f"{a:g}")
            ln = float(line)
            if a == ln:
                continue
            if (a > ln) != (side == "over"):
                res = "L"
            d *= _dec(odds)
        if not ok:
            continue
        if res == "W" and d == 1.0:
            res = "P"
        r["clv_ev"] = _clv(date, r["legs"])
        win = (1 + (d - 1) * (1 + float(r.get("boost") or 0))) - 1
        st = float(r.get("stake") or 0)
        r.update(result=res, actual=" / ".join(acts),
                 profit_u=f"{st * win if res == 'W' else -st if res == 'L' else 0:.4f}",
                 flat_u=f"{win if res == 'W' else -1 if res == 'L' else 0:.4f}")
        n += 1
    _write(rows)
    return n


def _clv(date, legs_txt):
    """Closing EV of the price taken: product of each leg's last pre-tip fair (CNO / Unabated store) x the parlay's
    unboosted FanDuel price, minus 1. '' if a leg has no closing fair."""
    from nbaprops.rules import screener as S
    from nbaprops.app import value as V
    st = dict(_load(V.ua_store_path(date)))
    st.update(S.store(date))
    p = d = 1.0
    for t in legs_txt.split(";"):
        player, mk, side, line, odds = t.split("|")
        e = st.get(f"{player}|{mk}|{side}|{float(line):g}")
        if not e or e.get("fair") in (None, ""):
            return ""
        p *= float(e["fair"])
        d *= _dec(odds)
    return f"{p * d - 1:.4f}"


def record(rows=None, kind=None, rule=None):
    rows = [r for r in (rows if rows is not None else read()) if r["result"] in ("W", "L")
            and (kind is None or (r.get("kind") or "top") == kind) and (rule is None or (r.get("rule") or "parlay v1") == rule)]
    w = sum(r["result"] == "W" for r in rows)
    return {"n": len(rows), "w": w, "l": len(rows) - w, "units": round(sum(float(r["profit_u"] or 0) for r in rows), 2),
            "flat_u": round(sum(float(r["flat_u"] or 0) for r in rows), 2)}


# ------------------------------------------------------------------ note
def note_lines(date):
    """Leg list (numbered), your picks and the best combos (leg numbers), the rules at the bottom."""
    from nbaprops.output.note import md_table
    from nbaprops.pricing import projctx as P
    v = view(date)
    st = v.get("settings") or settings(date)
    boost = float(st.get("boost") or 0)
    top, pk = record(kind="top", rule=RULE), record(kind="pick")
    recs = " · ".join(f"{rl} combos {x['w']}-{x['l']} ({x['flat_u']:+.2f}u flat{', reconstructed, not before-tip proof' if rl == 'parlay v1' else ''})"
                      for rl in ("parlay v1", "parlay v2")
                      for x in [record(kind="top", rule=rl)] if x["n"])
    lines = ["## Parlay candidates", "",
             f"_Record: combos {top['w']}-{top['l']} ({top['flat_u']:+.2f}u flat, paper) · your picks {pk['w']}-{pk['l']} "
             f"({pk['units']:+.2f}u)" + (f" · {recs}" if recs else "") + ". Separate from Tonight's bets._", ""]
    if not boost:
        lines += ["**No boost today, parlays off.** Set the day's FanDuel boost to build them: "
                  "`python3 -m nbaprops.rules.parlay --boost 0.25 --cap-usd 25`.", ""]
        if not v.get("picked"):
            return lines
    else:
        lines += [f"_FanDuel's {100 * boost:g}% profit boost" + (f" (max ${float(st['cap_usd']):g})" if st.get("cap_usd") else "")
                  + f". Legs: EV {100 * LEG_MIN_EV:g}%+ with {LEG_MIN_SOURCES}+ sources, no outlier or stale flag, Sam "
                  f"{SAM_OUT}+. HC = +{100 * HC_MIN_EV:g}% EV with {HC_MIN_SOURCES}+ sources._", ""]
    lg = v.get("legs") or []
    if boost and not lg:
        return lines + ["_No qualifying legs yet._", ""]
    num = {_lid(x): i for i, x in enumerate(lg, 1)}
    rows = []
    for i, x in enumerate(lg, 1):
        alt = x.get("main") is not None and float(x["main"]) != float(x["line"])
        line = f"{float(x['line']):g}" + (f" (main {float(x['main']):g})" if alt else "")
        pj = "–" if x.get("proj") is None else (f"{float(x['proj']):g}{'*' if x.get('placeholder') else ''} "
                                                f"({float(x['proj']) - float(x['line']):+.1f})")
        sam = "–" if x.get("sam") is None else f"{float(x['sam']):g}" + (" paper-grade" if float(x["sam"]) < SAM_PAPER else "")
        sam += " · HC" if x.get("hc") else ""
        rows.append([str(i), x["player"], x["market"], x["side"].title(), line, f"{float(x['odds']):+g}",
                     f"{100 * float(x['ev']):+.2f}%", str(x.get("books") or "–"), pj, P.dvp_dot(x["side"], x.get("dvp")) or "–",
                     LABEL[x["support"]], sam])
    lines += (["**Legs**", ""] if lg else []) + (md_table([("#", "r"), ("Player", "l"), ("Mkt", "l"), ("Side", "l"), ("Line", "r"),
                                          ("FD", "r"), ("EV", "r"), ("Src", "r"), ("Proj (gap)", "r"), ("DvP", "r"),
                                          ("Support", "l"), ("Sam", "l")], rows) + [""] if lg else [])
    done = {r["key"]: r for r in read(date)}

    def combo_rows(pars, pref=""):
        out = []
        for i, r in enumerate(pars, 1):
            ids = " + ".join(f"#{num[_lid(x)]}" if _lid(x) in num else _short(x) + " (out)" for x in r["legs"])
            g = done.get(pref + _key(r["legs"])) or {}
            row = [str(i), ids, f"{r['odds']:+d}"]
            if boost:
                row.append(f"{r['boosted_odds']:+d}")
            row += [f"{r['fair_odds']:+d}", f"{100 * r['ev']:+.1f}%"]
            if boost:
                row += [f"{100 * r['ev_boost']:+.1f}%", f"{100 * r['ev_boost_alone']:+.1f}%",
                        f"{100 * r.get('cushion', r['ev_boost'] - r['ev_boost_alone']):+.1f}%"]
            row.append("HC" if r.get("hc") else "–")
            row += [f"{r['sam']:g}", f"{float(r.get('stake') or 0):.2f}u",
                    {"W": "✅", "L": "❌", "P": "void"}.get(g.get("result"), "–")]
            out.append(row)
        return out
    cols = [("#", "r"), ("Legs", "l"), ("FD", "r")] + ([("Boosted", "r")] if boost else []) + [("Fair", "r"), ("EV", "r")]
    cols += [("Boosted EV", "r"), ("Boost alone", "r"), ("Cushion", "r")] if boost else []
    cols += [("Conf", "c")]
    cols += [("Parlay Sam", "r"), ("Stake", "r"), ("Result", "c")]
    if v.get("picked"):
        lines += ["**Your picks**", ""] + md_table(cols, combo_rows(v["picked"], "PICK: ")) + [""]
    if v.get("parlays"):
        lines += [f"**Best combos** (paper; different games; each leg in at most {LEG_MAX_USES})", ""]
        lines += md_table(cols, combo_rows(v["parlays"])) + [""]
    lines += [f"_Legs: EV {100 * LEG_MIN_EV:g}% to {100 * LEG_MAX_EV:g}% with {LEG_MIN_SOURCES}+ sources, FD up to "
              f"+{LEG_MAX_ODDS}, DvP not hurting, Sam {SAM_OUT}+ (under {SAM_PAPER} = paper-grade). Cushion = boosted EV minus "
              f"the boost alone (what the legs add or cost). Only \"proj agrees\" "
              f"earns projection points; \"market only\" legs qualify on EV alone; Proj* (placeholder) never counts. "
              f"Parlay Sam = 25 unboosted EV (full at +{100 * EV_FULL:g}%) + 15 fair-price confidence (sources, freshness) "
              f"+ 30 weakest-leg Sam + 20 projection + 10 DvP. Boost alone = the boost's EV on the same parlay at exactly "
              f"fair. Your picks: ¼K capped {PICK_CAP:g}u until {PICK_CAP_N} graded parlays, then capped at the boost's $ max "
              f"if their average CLV is above 0. "
              f"`python3 -m nbaprops.rules.parlay --pick 1,3,5`._", ""]
    return lines


def _say(r):
    b = r["boost"]
    s = (f"{' + '.join(_short(x) for x in r['legs'])}: {r['odds']:+d}" + (f" -> {r['boosted_odds']:+d}" if b else "")
         + f" (fair {r['fair_odds']:+d}), EV {100 * r['ev']:+.1f}%")
    if b:
        s += (f", boosted {100 * r['ev_boost']:+.1f}% (boost alone {100 * r['ev_boost_alone']:+.1f}%, cushion "
              f"{100 * r['cushion']:+.1f}%)")
    s += " · HC" if r.get("hc") else ""
    return s + f", Parlay Sam {r['sam']}, stake {float(r.get('stake') or 0):.2f}u"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    ap.add_argument("--boost", type=float, help="set today's FanDuel profit boost (0.25 = 25%%)")
    ap.add_argument("--cap-usd", type=float, help="FanDuel's max stake on today's boost, in dollars")
    ap.add_argument("--unit-usd", type=float, help="dollars per 1u (kept for every day)")
    ap.add_argument("--pick", help="price and log your own parlay: leg numbers or names, e.g. 1,3,5")
    ap.add_argument("--grade", metavar="DATE")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args()
    if a.grade:
        print(f"Parlays: graded {grade(a.grade)} for {a.grade}. Combos {record(kind='top', rule=RULE)}, picks "
              f"{record(kind='pick')}, v1 {record(kind='top', rule='parlay v1')}, v2 {record(kind='top', rule='parlay v2')}")
        return
    if a.record:
        print(f"Combos {record(kind='top')}, picks {record(kind='pick')}")
        return
    if a.boost is not None or a.cap_usd is not None:
        set_day(a.date, a.boost, a.cap_usd)
    if a.unit_usd is not None:
        set_unit(a.unit_usd)
    from nbaprops.rules import reeval as RE
    new = scan(a.date, *RE.stores(a.date))
    if a.pick:
        r = pick(a.date, a.pick.split(","))
        print("  PICK " + _say(r) + ("  (two legs share a game: FanDuel prices that as a same-game parlay)" if r["same_game"] else ""))
        return
    for r in view(a.date).get("parlays", []):
        print("  " + _say(r))
    print(f"Parlays: {len(new)} newly logged (paper).")


if __name__ == "__main__":
    main()
