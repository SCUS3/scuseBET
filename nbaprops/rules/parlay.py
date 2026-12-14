"""Parlay candidates (owner, 12/14: "a few of those min ev legs can combine to superior boost on fd especially with typical
boost"; "they'd fail the proj but have good dvp or positive proj"; "if quickley line is 6.5 and proj 7, why not go 8").

Unboosted, a parlay's EV is about the product of its legs' EVs (small); FanDuel's parlay profit boost is what makes it big.
Ex. 12/14: Bridges AST o3.5 +180 (fair +178) x Quickley AST o7.5 +142 (fair +140) x Martin 3PM: +1948, boosted +2457 (25%).

Legs (no extra calls): today's CrazyNinja screener store and Unabated EV store, FanDuel price, game not started.
  EV > 0 (+0.01% is enough) and under LEG_MAX_EV (bigger = a stale price), odds <= LEG_MAX_ODDS,
  CNO books >= 4 or Unabated sources >= 3, DvP not hurting the side, and the projection backs the leg one of three ways:
    agrees   = projection on the bet's side of the line
    main     = projection on the bet's side of FanDuel's MAIN line and the (alt) line within LEG_STRETCH of the projection
               (Quickley main 6.5, proj 7: over 7.5 or 8 is a fair stretch)
    close    = projection short of the line by at most LEG_STRETCH of it, with DvP helping the side
  One leg per player (best leg score).
Parlays: 2 to MAX_LEGS legs from different games (same-game legs are correlated and FanDuel prices them as an SGP).
  FD = product of leg prices, fair = product of fair probabilities, boosted profit = profit x (1 + BOOST).
Parlay Sam (0-100, its own score, not the single-bet Sam):
  40 boosted EV (full at +40%) + 30 average leg Sam + 20 projection support (agrees 1, main 0.7, close 0.4 per leg)
  + 10 DvP (share of legs it helps), minus 10 if the weakest leg's Sam is under 30.
Logged once per parlay per day before its first tip (paper, flat 1u; ¼K on the boosted price shown, capped PARLAY_CAP).
Graded nightly from ESPN / NBA.com box scores: all legs win = W, any loss = L, a void leg is dropped (price recomputed).
Ledger: history/parlay_ledger.csv. Display and its own record only: not part of Tonight's bets.

    python3 -m nbaprops.rules.parlay [--date D] [--boost 0.25] [--grade D] [--record]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import itertools
import json
import os
from zoneinfo import ZoneInfo

BOOST = 0.25                 # FanDuel's usual parlay profit boost; history/D/parlay_boost.json overrides for the day
MAX_LEGS = 3
LEG_MAX_EV = 0.15
LEG_MAX_ODDS = 500
LEG_MIN_BOOKS = 4
LEG_MIN_SOURCES = 3
LEG_STRETCH = 0.15           # alt line / short projection: within 15% of the projection / line
MAX_POOL = 14                # best legs considered for combos
TOP_N = 5                    # parlays logged and shown
PARLAY_CAP = 0.25
SUPPORT = {"agrees": 1.0, "main": 0.7, "close": 0.4}
ET = ZoneInfo("America/New_York")
FIELDS = ["date", "key", "tip", "legs", "n_legs", "odds", "boosted_odds", "fair_odds", "ev", "ev_boost", "boost", "sam",
          "stake", "logged_at", "result", "actual", "profit_u", "flat_u"]
COMBO = {"PTS": ("PTS",), "REB": ("REB",), "AST": ("AST",), "3PM": ("3PM",), "P+A": ("PTS", "AST"), "P+R": ("PTS", "REB"),
         "R+A": ("REB", "AST"), "PRA": ("PTS", "REB", "AST")}


def _ledger():
    from nbaprops.rules import ledger as L
    return os.path.join(L.HERE, "history", "parlay_ledger.csv")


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


def boost_for(date):
    from nbaprops.rules import ledger as L
    try:
        return float(json.load(open(os.path.join(L.HERE, "history", date, "parlay_boost.json")))["boost"])
    except (OSError, ValueError, KeyError, TypeError):
        return BOOST


def set_boost(date, b):
    from nbaprops.rules import ledger as L
    p = os.path.join(L.HERE, "history", date, "parlay_boost.json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump({"boost": float(b)}, open(p, "w"))


def support(side, line, main, proj, dvp_tag):
    """'agrees' / 'main' / 'close' / None: how the projection backs this leg (see the module doc)."""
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
    """norm(player) -> event_id from today's board (to keep legs in different games)."""
    from nbaprops.rules import ledger as L
    from nbaprops.sources.rotowire import norm
    try:
        return {norm(r["player"]): r.get("event_id") or r.get("team") for r in csv.DictReader(open(os.path.join(L.HERE, f"bp_props_{date}.csv")))}
    except OSError:
        return {}


def _leg_sam(date, x):
    try:
        from nbaprops.pricing import samscore as SS
        sc, _ = SS.for_paste(date, {"player": x["player"], "market": x["market"], "side": x["side"], "line": x["line"],
                                    "odds": x["odds"], "ev": x["ev"], "books": x["books"]})
        return sc
    except Exception:  # noqa: BLE001
        return None


def legs(date, cno, ua):
    """Qualifying legs from the day's open store rows (best per player)."""
    from nbaprops.pricing import projctx as P
    from nbaprops.rules import screener as S
    from nbaprops.sources.rotowire import norm
    mains, games = S.fd_main_lines(date), _games(date)
    cands = [dict(e, odds=e["odds"], src="CNO") for e in cno if (e.get("books") or 0) >= LEG_MIN_BOOKS]
    cands += [dict(e, odds=e["price"], src="Unabated") for e in ua
              if e.get("price") is not None and (e.get("books") or 0) >= LEG_MIN_SOURCES]
    best = {}
    for c in cands:
        try:
            ev, odds, line = float(c["ev"]), float(c["odds"]), float(c["line"])
        except (TypeError, ValueError, KeyError):
            continue
        if not (0 < ev < LEG_MAX_EV) or odds > LEG_MAX_ODDS or c.get("fair") in (None, ""):
            continue
        pc = P.context(date, c["player"], c["market"], c["side"], line)
        proj = pc.get("proj_cal", pc.get("proj")) if pc.get("proj") is not None else None
        dv = P.dvp_of(date, c["player"], c["market"])
        tag = P.dvp_effect(c["side"], dv)
        if tag == "hurts":
            continue
        main = mains.get((norm(c["player"]), c["market"]))
        sup = support(c["side"], line, main, proj, tag)
        if not sup:
            continue
        leg = {"player": c["player"], "market": c["market"], "side": c["side"], "line": line, "main": main, "odds": odds,
               "fair": float(c["fair"]), "ev": ev, "books": c.get("books"), "src": c["src"], "tip": c.get("tip") or "",
               "game": games.get(norm(c["player"])) or c.get("event") or c["player"], "proj": proj, "dvp": dv,
               "dvp_tag": tag or "", "support": sup}
        leg["sam"] = _leg_sam(date, leg)
        leg["score"] = (leg["sam"] or 0) / 100 + SUPPORT[sup] + (0.3 if tag == "helps" else 0) + 5 * ev
        k = norm(c["player"])
        if k not in best or leg["score"] > best[k]["score"]:
            best[k] = leg
    return sorted(best.values(), key=lambda x: -x["score"])


def price(ls, boost):
    d = 1.0
    p = 1.0
    for x in ls:
        d *= _dec(x["odds"])
        p *= x["fair"]
    db = 1 + (d - 1) * (1 + boost)
    return d, db, p, p * d - 1, p * db - 1


def parlay_sam(ls, ev_boost):
    sams = [x["sam"] for x in ls if x.get("sam") is not None]
    avg = sum(sams) / len(sams) if sams else 0
    s = (40 * max(0.0, min(ev_boost / 0.40, 1.0)) + 30 * avg / 100
         + 20 * sum(SUPPORT[x["support"]] for x in ls) / len(ls)
         + 10 * sum(x.get("dvp_tag") == "helps" for x in ls) / len(ls))
    if sams and min(sams) < 30:
        s -= 10
    return round(max(0.0, s), 1)


def build(date, lg, boost):
    pool, out = lg[:MAX_POOL], []
    for n in range(2, MAX_LEGS + 1):
        for combo in itertools.combinations(pool, n):
            if len({x["game"] for x in combo}) < n:
                continue
            d, db, p, ev, evb = price(combo, boost)
            if evb <= 0:
                continue
            k = (p * db - 1) / (db - 1) / 4 * 100
            out.append({"legs": list(combo), "odds": _amer(d), "boosted_odds": _amer(db), "fair_odds": _amer(1 / p),
                        "ev": ev, "ev_boost": evb, "sam": parlay_sam(combo, evb),
                        "stake": round(max(0.0, min(k, PARLAY_CAP)), 2),
                        "tip": min((x["tip"] for x in combo if x["tip"]), default="")})
    out.sort(key=lambda r: (-r["sam"], -r["ev_boost"]))
    best, used = [], set()
    for r in out:                                       # top N, no two with the same leg set
        key = _key(r["legs"])
        if key not in used:
            used.add(key)
            best.append(r)
        if len(best) == TOP_N:
            break
    return best


def _leg_txt(x):
    return f"{x['player']}|{x['market']}|{x['side']}|{float(x['line']):g}|{float(x['odds']):g}"


def _key(ls):
    return " + ".join(sorted(f"{x['player']} {x['market']} {x['side'][0]}{float(x['line']):g}" for x in ls))


def scan(date, cno, ua, now=None):
    """Build today's top parlays and log new ones (first sighting, before the first leg tips). -> new rows."""
    from nbaprops.rules import ledger as L
    now = now or L.utc_now()
    boost = boost_for(date)
    top = build(date, legs(date, cno, ua), boost)
    _save_view(date, top, boost, now)
    rows = read()
    have = {(r["date"], r["key"]) for r in rows}
    new = []
    for r in top:
        k = _key(r["legs"])
        if (date, k) in have:
            continue
        new.append({"date": date, "key": k, "tip": r["tip"], "legs": ";".join(_leg_txt(x) for x in r["legs"]),
                    "n_legs": len(r["legs"]), "odds": r["odds"], "boosted_odds": r["boosted_odds"], "fair_odds": r["fair_odds"],
                    "ev": round(r["ev"], 4), "ev_boost": round(r["ev_boost"], 4), "boost": boost, "sam": r["sam"],
                    "stake": r["stake"], "logged_at": now, "result": "", "actual": "", "profit_u": "", "flat_u": ""})
    if new:
        _write(rows + new)
    return new


def _view_path(date):
    from nbaprops.rules import ledger as L
    return os.path.join(L.HERE, "history", date, f"parlay_view_{date}.json")


def _save_view(date, top, boost, now):
    p = _view_path(date)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump({"at": now, "boost": boost, "parlays": top}, open(p, "w"), indent=1, default=str)


def view(date):
    try:
        return json.load(open(_view_path(date)))
    except (OSError, ValueError):
        return {}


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
        win = (1 + (d - 1) * (1 + float(r["boost"] or 0))) - 1
        st = float(r["stake"] or 0)
        r.update(result=res, actual=" / ".join(acts),
                 profit_u=f"{st * win if res == 'W' else -st if res == 'L' else 0:.4f}",
                 flat_u=f"{win if res == 'W' else -1 if res == 'L' else 0:.4f}")
        n += 1
    _write(rows)
    return n


def record(rows=None):
    rows = [r for r in (rows if rows is not None else read()) if r["result"] in ("W", "L")]
    w = sum(r["result"] == "W" for r in rows)
    return {"n": len(rows), "w": w, "l": len(rows) - w, "units": round(sum(float(r["profit_u"] or 0) for r in rows), 2),
            "flat_u": round(sum(float(r["flat_u"] or 0) for r in rows), 2)}


def note_lines(date):
    from nbaprops.output.note import md_table
    v = view(date)
    rec = record()
    boost = v.get("boost", boost_for(date))
    lines = ["## Parlay candidates", "",
             f"_Small +EV legs the projection or matchup backs, combined across games and priced with FanDuel's "
             f"{100 * boost:g}% profit boost. Parlay Sam is its own score. Paper only, separate from Tonight's bets. "
             f"Record: {rec['w']}-{rec['l']} ({rec['flat_u']:+.2f}u flat)._", ""]
    done = {r["key"]: r for r in read(date)}
    pars = v.get("parlays") or []
    if not pars:
        return lines + ["_No parlay candidates yet (needs 2+ qualifying legs in different games)._", ""]
    rows = []
    for i, r in enumerate(pars, 1):
        lt = []
        for x in r["legs"]:
            ln = f"{x['side'][0]}{float(x['line']):g}"
            alt = x.get("main") is not None and float(x["main"]) != float(x["line"])
            pj = "–" if x.get("proj") is None else f"{float(x['proj']):g}"
            dv = ""
            if x.get("dvp") is not None:
                dv = " " + ({"helps": "🟢", "hurts": "🔴"}.get(x.get("dvp_tag"), "") + f"{float(x['dvp']):g}")
            lt.append(f"{x['player']} {x['market']} {ln}{' (alt)' if alt else ''} {float(x['odds']):+g} · proj {pj}{dv}")
        g = done.get(_key(r["legs"])) or {}
        res = {"W": "✅", "L": "❌", "P": "void"}.get(g.get("result"), "–")
        rows.append([str(i), "<br>".join(lt), f"{r['odds']:+d}", f"{r['boosted_odds']:+d}", f"{r['fair_odds']:+d}",
                     f"{100 * r['ev']:+.1f}%", f"{100 * r['ev_boost']:+.1f}%", f"{r['sam']:g}", f"{r['stake']:.2f}u", res])
    lines += md_table([("#", "r"), ("Legs", "l"), ("FD", "r"), ("Boosted", "r"), ("Fair", "r"), ("EV", "r"),
                       ("EV boosted", "r"), ("Parlay Sam", "r"), ("¼K", "r"), ("Result", "c")], rows) + [""]
    lines += [f"_Legs: EV above 0 (under {100 * LEG_MAX_EV:g}%), FD up to +{LEG_MAX_ODDS}, DvP not hurting, and the projection "
              f"on the bet's side of the line, or of FanDuel's main line with the alt within {100 * LEG_STRETCH:g}% of it, or "
              f"within {100 * LEG_STRETCH:g}% short with DvP helping. 2–{MAX_LEGS} legs, different games. Parlay Sam = 40 boosted "
              f"EV + 30 leg Sam + 20 projection support + 10 DvP, −10 for a leg under Sam 30. ¼K capped {PARLAY_CAP:g}u._", ""]
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    ap.add_argument("--boost", type=float, help="set today's FanDuel profit boost (0.25 = 25%%) and rescan")
    ap.add_argument("--grade", metavar="DATE")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args()
    if a.grade:
        print(f"Parlays: graded {grade(a.grade)} for {a.grade}. Record {record()}")
        return
    if a.record:
        print(record())
        return
    if a.boost is not None:
        set_boost(a.date, a.boost)
    from nbaprops.rules import reeval as RE
    cno, ua = RE.stores(a.date)
    new = scan(a.date, cno, ua)
    for r in view(a.date).get("parlays", []):
        print(f"  Sam {r['sam']:>5}  {r['odds']:+d} -> {r['boosted_odds']:+d} (fair {r['fair_odds']:+d}), EV "
              f"{100 * r['ev']:+.1f}% / boosted {100 * r['ev_boost']:+.1f}%:  "
              + " + ".join(f"{x['player']} {x['market']} {x['side'][0]}{x['line']:g} {x['odds']:+g} [{x['support']}]" for x in r["legs"]))
    print(f"Parlays: {len(new)} newly logged.")


if __name__ == "__main__":
    main()
