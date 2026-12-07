"""Longshots: long-odds +EV props worth a look (owner, 12/03: "proj being close to line, if dvp is in favor, it might be a
go. this is similar to ladder"; he bet Luka 40+ +379 live after seeing it pregame as a long-odds bet).

Sources (no extra calls): CrazyNinja screener pastes (every FanDuel row, alt lines and odds over +500 included) and the
Unabated alt-ladder scan (every FanDuel rung, not only <= +300).
  candidate = FanDuel price LONG_MIN_ODDS..LONG_MAX_ODDS, EV >= LONG_MIN_EV, books >= LONG_MIN_BOOKS (CNO's Books column)
              or >= LONG_MIN_SOURCES two-sided Unabated sources, game not started
              and EV under LONG_MAX_EV (bigger = a stale FanDuel price)
  proj close = BettingPros' projection on the bet's side, or short of the line by at most LONG_PROJ_GAP of it
  ceiling  = the line cleared in at least LONG_CEIL_MIN of the last 10 games (ESPN logs; a ceiling never shown = no)
  boost    = DvP helps the side, a teammate is out (overs), or the line cleared in LONG_CEIL_STRONG+ of the last 10
  status   GO    = proj close + ceiling + a boost, DvP not hurting -> ¼K on the fair, capped LONG_CAP; one GO per
                   player, LONG_NIGHT_CAP a night (extra ones become WATCH)
           WATCH = proj close + ceiling (or no logs), DvP not hurting, no boost -> listed, 0u (tracked flat 1u)
           (proj far from the line, DvP hurting, ceiling never shown, or no projection: not listed)
Logged once per prop per day before tip (the first sighting's price and EV are kept; a WATCH that turns GO before tip is
upgraded). Graded nightly from the ESPN / NBA.com box score. Ledger: history/longshot_ledger.csv. Display and its own
record only: not part of Tonight's bets.

    python3 -m nbaprops.rules.longshot [--date D] [--grade D] [--record]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import os
import re
from zoneinfo import ZoneInfo

LONG_MIN_ODDS = 200
LONG_MAX_ODDS = 1000
LONG_MIN_EV = 0.05
LONG_MIN_BOOKS = 4          # CNO screener's Books column
LONG_MIN_SOURCES = 3        # Unabated: two-sided sources at the rung (as the alt ladder)
LONG_PROJ_GAP = 0.20        # projection may be short of the line by up to 20% of the line
LONG_CAP = 0.5
LONG_MAX_EV = 0.25          # bigger is a FanDuel price that hasn't moved yet, not an edge (as the double-double rule)
LONG_CEIL_N = 10            # ceiling check over the last 10 games (ESPN game logs, free)
LONG_CEIL_MIN = 1           # GO and WATCH need the line cleared at least once in those 10
LONG_CEIL_STRONG = 3        # 3+ of 10 counts as a boost, like a helpful DvP
LONG_NIGHT_CAP = 1.5        # GO stakes per night (one GO per player)
LONG_GO_MAX_ODDS = 600       # owner, 12/04: GO staked +200 to +600; +600 to +1000 only with huge EV and/or a favorable matchup
LONG_BIG_EV = 0.10           # "huge EV" above +600
ET = ZoneInfo("America/New_York")
FIELDS = ["date", "tip", "game", "player", "market", "side", "line", "main", "odds", "fair", "ev", "books", "source",
          "proj", "proj_gap_pct", "dvp", "dvp_tag", "ceiling", "tm_out", "boosts", "status", "stake", "sam", "logged_at", "last_odds", "last_ev", "last_at",
          "result", "actual", "profit_u", "flat_u"]
COMBO = {"PTS": ("PTS",), "REB": ("REB",), "AST": ("AST",), "3PM": ("3PM",), "P+A": ("PTS", "AST"), "P+R": ("PTS", "REB"),
         "R+A": ("REB", "AST"), "PRA": ("PTS", "REB", "AST")}


def _ledger():
    from nbaprops.rules import ledger as L
    return os.path.join(L.HERE, "history", "longshot_ledger.csv")


def read(date=None):
    try:
        rows = list(csv.DictReader(open(_ledger())))
    except OSError:
        return []
    return [r for r in rows if date is None or r["date"] == date]


def _write(rows):
    os.makedirs(os.path.dirname(_ledger()), exist_ok=True)
    with open(_ledger(), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _dec(a):
    a = float(a)
    return 1 + (a / 100 if a > 0 else 100 / -a)


def proj_close(side, line, proj):
    """(close?, gap as % of the line, signed toward the side: + = projection beyond the line on the bet's side)."""
    if proj is None or not line:
        return False, None
    g = (proj - line) / line if side == "over" else (line - proj) / line
    return g >= -LONG_PROJ_GAP, round(100 * g, 1)


def ceiling(date, player, market, side, line):
    """(games of the last LONG_CEIL_N that cleared `line` on `side`, games counted) from ESPN game logs; (None, 0) if none."""
    import json
    from nbaprops.rules import ledger as L
    from nbaprops.sources.rotowire import norm
    try:
        logs = json.load(open(os.path.join(L.HERE, "history", date, f"espn_form_{date}.json"))).get(norm(player)) or []
    except (OSError, ValueError):
        return None, 0
    games = [g for g in logs if all(g.get(k) is not None for k in COMBO[market])][:LONG_CEIL_N]
    if not games:
        return None, 0
    vals = [sum(g[k] for k in COMBO[market]) for g in games]
    return sum((v > line) if side == "over" else (v < line) for v in vals), len(games)


def teammates_out(date, player):
    """Names of teammates ruled out (the board's tm_out_names), '' if none."""
    from nbaprops.rules import ledger as L
    from nbaprops.sources.rotowire import norm
    try:
        for r in csv.DictReader(open(os.path.join(L.HERE, f"bp_props_{date}.csv"))):
            if norm(r["player"]) == norm(player) and r.get("tm_out_names"):
                return r["tm_out_names"]
    except OSError:
        pass
    return ""


def classify(date, c):
    """Adds proj / dvp / ceiling / teammates out / status / stake to a candidate.
    GO    = projection close, the line cleared at least once in the last 10, nothing hurting (DvP), and a boost:
            DvP helps the side, a teammate is out (more usage; overs), or the line cleared in 3+ of the last 10
    WATCH = projection close, cleared at least once in 10 (or no logs), DvP not hurting, no boost
    """
    from nbaprops.pricing import projctx as P
    pc = P.context(date, c["player"], c["market"], c["side"], c["line"])
    proj = pc.get("proj_cal", pc.get("proj")) if pc.get("proj") is not None else None
    close, gap = proj_close(c["side"], float(c["line"]), proj)
    dv = P.dvp_of(date, c["player"], c["market"])
    tag = P.dvp_effect(c["side"], dv) or "unknown"
    hits, n = ceiling(date, c["player"], c["market"], c["side"], float(c["line"]))
    tm = teammates_out(date, c["player"]) if c["side"] == "over" else ""
    boosts = [b for b, on in (("DvP", tag == "helps"), ("teammate out", bool(tm)),
                              (f"{hits}/{n} L{n}", hits is not None and hits >= LONG_CEIL_STRONG)) if on]
    ceil_ok = hits is None or hits >= LONG_CEIL_MIN
    ok = close and ceil_ok and tag != "hurts"
    status = ("GO" if ok and boosts and hits is not None else "WATCH" if ok else None)
    if status == "GO" and float(c["odds"]) > LONG_GO_MAX_ODDS and not (float(c["ev"]) >= LONG_BIG_EV or tag == "helps"):
        status = "WATCH"                               # above +600: GO only with 10%+ EV or DvP helping
        boosts.append(f"over +{LONG_GO_MAX_ODDS}: needs {100 * LONG_BIG_EV:g}%+ EV or DvP help to stake")
    stake = 0.0
    if status == "GO":
        p, d = float(c["fair"]), _dec(c["odds"])
        k = (p * d - 1) / (d - 1) / 4 * 100           # ¼ Kelly, 1u = 1% of bankroll
        stake = round(max(0.0, min(k, LONG_CAP)), 2)
    c.update(proj=proj, proj_gap_pct=gap, dvp=dv, dvp_tag=tag, ceiling="" if hits is None else f"{hits}/{n}",
             tm_out=tm, boosts=", ".join(boosts), status=status, stake=stake)
    return c


def candidate(c, min_books):
    o = float(c["odds"])
    return (LONG_MIN_ODDS <= o <= LONG_MAX_ODDS and LONG_MIN_EV <= float(c["ev"]) < LONG_MAX_EV
            and c.get("books") is not None and int(c["books"]) >= min_books)


def _sam(date, x):
    try:
        from nbaprops.pricing import samscore as SS
        sc, _ = SS.for_paste(date, {"player": x["player"], "market": x["market"], "side": x["side"], "line": x["line"],
                                    "odds": x["odds"], "ev": x["ev"], "books": x["books"]})
        return "" if sc is None else f"{sc:g}"
    except Exception:  # noqa: BLE001
        return ""


def consider(date, cands, now=None, min_books=LONG_MIN_BOOKS):
    """Classify candidates and log GO / WATCH ones (pregame only). -> the rows newly logged or upgraded."""
    from nbaprops.rules import ledger as L
    from nbaprops.rules import tipoff as T
    now = now or L.utc_now()
    rows = read()
    idx = {(r["date"], r["player"], r["market"], r["side"], f"{float(r['line']):g}"): r for r in rows}
    out, near = [], []
    for c in cands:
        if c.get("tip") and not T.is_open(c["tip"], c.get("game"), now):
            continue
        if not candidate(c, min_books):
            if is_near(c):                             # long odds, +EV, but short of the EV or books bar: shown, not logged
                classify(date, c)
                near.append(dict(c, status="", stake=0.0, why=why_not(c, min_books), sam=_sam(date, c)))
            continue
        classify(date, c)
        if not c["status"]:
            near.append(dict(c, why=why_not(c, min_books), sam=_sam(date, c)))
            continue
        k = (date, c["player"], c["market"], c["side"], f"{float(c['line']):g}")
        if c["status"] == "GO":                        # one GO per player, LONG_NIGHT_CAP a night
            others = [r for r in rows if r["date"] == date and r["status"] == "GO" and r is not idx.get(k)]
            used = sum(float(r["stake"] or 0) for r in others)
            if any(r["player"] == c["player"] for r in others) or used >= LONG_NIGHT_CAP:
                c.update(status="WATCH", stake=0.0, boosts=(c["boosts"] + "; " if c["boosts"] else "")
                         + ("one GO per player" if any(r["player"] == c["player"] for r in others) else "nightly cap"))
            else:
                c["stake"] = round(min(c["stake"], LONG_NIGHT_CAP - used), 2)
        old = idx.get(k)
        if old:
            old.update(last_odds=c["odds"], last_ev=round(float(c["ev"]), 4), last_at=now)
            if old["status"] == "WATCH" and c["status"] == "GO" and not old.get("result"):
                old.update(status="GO", stake=c["stake"], dvp=c["dvp"], dvp_tag=c["dvp_tag"], boosts=c["boosts"])
                out.append(old)
            continue
        r = {"date": date, "tip": c.get("tip") or "", "game": c.get("game") or "", "player": c["player"],
             "market": c["market"], "side": c["side"], "line": f"{float(c['line']):g}",
             "main": "" if c.get("main") is None else f"{float(c['main']):g}", "odds": f"{float(c['odds']):g}",
             "fair": round(float(c["fair"]), 4), "ev": round(float(c["ev"]), 4), "books": c["books"], "source": c["source"],
             "proj": "" if c["proj"] is None else f"{c['proj']:g}", "proj_gap_pct": c["proj_gap_pct"],
             "dvp": "" if c["dvp"] is None else f"{c['dvp']:g}", "dvp_tag": c["dvp_tag"], "ceiling": c["ceiling"],
             "tm_out": c["tm_out"], "boosts": c["boosts"], "status": c["status"],
             "stake": c["stake"], "sam": _sam(date, c), "logged_at": now, "last_odds": f"{float(c['odds']):g}",
             "last_ev": round(float(c["ev"]), 4), "last_at": now, "result": "", "actual": "", "profit_u": "", "flat_u": ""}
        rows.append(r)
        idx[k] = r
        out.append(r)
    if cands:
        _write(rows)
    if near:
        save_near(date, near, now)
    return out


CAND_MIN_EV = 0.02                                     # candidates list: long odds at +2% EV or more (display only)


def is_near(c):
    try:
        return LONG_MIN_ODDS <= float(c["odds"]) <= LONG_MAX_ODDS and CAND_MIN_EV <= float(c["ev"]) < LONG_MAX_EV
    except (TypeError, ValueError, KeyError):
        return False


def why_not(c, min_books):
    """Plain reasons a long-odds +EV prop isn't a GO / WATCH."""
    w = []
    if float(c["ev"]) < LONG_MIN_EV:
        w.append(f"EV {100 * float(c['ev']):.1f}% (needs {100 * LONG_MIN_EV:g}%)")
    if c.get("books") is None or int(c["books"]) < min_books:
        w.append(f"{c.get('books') or 0} books (needs {min_books})")
    if c.get("proj") is None:
        w.append("no projection")
    elif not proj_close(c["side"], float(c["line"]), c["proj"])[0]:
        w.append(f"projection {c['proj']:g} is {c.get('proj_gap_pct')}% from the line (needs within {100 * LONG_PROJ_GAP:g}%)")
    if c.get("ceiling"):
        h = int(str(c["ceiling"]).split("/")[0])
        if h < LONG_CEIL_MIN:
            w.append(f"never cleared in the last {str(c['ceiling']).split('/')[1]}")
    if c.get("dvp_tag") == "hurts":
        w.append(f"DvP hurts ({c.get('dvp'):g})" if c.get("dvp") is not None else "DvP hurts")
    return "; ".join(w) or "no boost"


def _near_path(date):
    from nbaprops.rules import ledger as L
    return os.path.join(L.HERE, "history", date, f"longshot_candidates_{date}.json")


def save_near(date, near, now):
    """Latest sighting of each long-odds candidate that isn't a GO / WATCH (display only, never graded)."""
    import json
    p = _near_path(date)
    try:
        have = json.load(open(p))
    except (OSError, ValueError):
        have = {}
    for c in near:
        k = f"{c['player']}|{c['market']}|{c['side']}|{float(c['line']):g}"
        have[k] = {"player": c["player"], "market": c["market"], "side": c["side"], "line": float(c["line"]),
                   "main": c.get("main"), "odds": float(c["odds"]), "ev": round(float(c["ev"]), 4), "books": c.get("books"),
                   "source": c.get("source"), "proj": c.get("proj"), "proj_gap_pct": c.get("proj_gap_pct"),
                   "dvp": c.get("dvp"), "dvp_tag": c.get("dvp_tag"), "ceiling": c.get("ceiling"), "why": c["why"], "sam": c.get("sam", ""),
                   "tip": c.get("tip") or "", "at": now}
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(have, open(p, "w"), indent=1)


def near_rows(date):
    import json
    try:
        return list(json.load(open(_near_path(date))).values())
    except (OSError, ValueError):
        return []


def from_cno(text, date):
    """Every FanDuel NBA player-prop row in a CrazyNinja screener paste (no EV / odds / alt filters) -> candidates."""
    from nbaprops.rules import screener as S
    from nbaprops.sources.rotowire import norm
    tbl = S._table(text) or []
    names = {norm(n): n for n in S.known_players(date)}
    mains = S.fd_main_lines(date)
    out = []
    for g in tbl:
        if "NBA" not in (g.get("league") or g.get("sport") or "").upper() or "fanduel" not in (g.get("book") or "").lower():
            continue
        mk_txt = (g.get("market") or "").lower()
        if re.search(S.SKIP_WORDS, mk_txt) or not mk_txt.startswith("player"):
            continue
        mk = next((m for pat, m in S.MARKETS if re.search(pat, mk_txt)), None)
        sm = S.SIDE.search(g.get("bet") or "")
        if not mk or not sm:
            continue
        try:
            odds = float(g.get("odds"))
            ev = float(str(g.get("ev")).rstrip("%")) / 100
            books = int(g.get("books"))
        except (TypeError, ValueError):
            continue
        try:
            fair = 1 / _dec(float(g.get("fair")))
        except (TypeError, ValueError):
            fair = (1 + ev) / _dec(odds)
        tip = S._when(g.get("date"), date)
        player = names.get(norm((g.get("bet") or "")[:sm.start()].strip()), (g.get("bet") or "")[:sm.start()].strip())
        out.append({"player": player, "market": mk, "side": "over" if sm.group(1).lower().startswith("o") else "under",
                    "line": float(sm.group(2)), "odds": odds, "ev": ev, "fair": fair, "books": books, "tip": tip,
                    "game": g.get("event") or "", "main": mains.get((norm(player), mk)), "source": "CNO screener"})
    return out


def _same_slate(tip, date):
    """A UTC tip belongs to `date`'s ET slate (late games tip after midnight UTC)."""
    t = dt.datetime.strptime(tip[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.UTC).astimezone(ET)
    return t.date().isoformat() == date


def run_cno(text, date, log=print):
    new = consider(date, [c for c in from_cno(text, date) if not c["tip"] or _same_slate(c["tip"], date)])
    for r in new:
        log(f"  LONGSHOT {r['status']} {r['player']} {r['market']} {r['side']} {r['line']} {float(r['odds']):+g}: "
            f"EV {100 * float(r['ev']):+.1f}%, {r['books']} books, proj {r['proj'] or '–'} "
            f"({r['proj_gap_pct']}% vs the line), DvP {r['dvp'] or '–'} ({r['dvp_tag']}), L10 {r['ceiling'] or '–'}, "
            f"boosts: {r['boosts'] or 'none'}, {r['stake']}u")
    return new


def _find(box, player, team=None):
    from nbaprops.sources.rotowire import norm
    hits = [p for p in box.get("players", {}).values() if norm(p["name"]) == norm(player)]
    return hits[0] if len(hits) == 1 else None


def grade(date, log_=print):
    from nbaprops.sources import espn as E
    rows = read()
    todo = [r for r in rows if r["date"] == date and not r["result"]]
    if not todo:
        return 0
    box = E.finals(date, refresh=True, log=log_)
    n = 0
    for r in todo:
        p = _find(box, r["player"])
        if p is None:
            continue
        if not p.get("played"):
            r.update(result="P", actual="DNP", profit_u="0", flat_u="0")
        else:
            a = sum(p.get(k) or 0 for k in COMBO[r["market"]])
            ln = float(r["line"])
            res = "P" if a == ln else ("W" if (a > ln) == (r["side"] == "over") else "L")
            st = float(r["stake"] or 0)
            win = _dec(r["odds"]) - 1
            r.update(result=res, actual=f"{a:g}",
                     profit_u=f"{st * win if res == 'W' else -st if res == 'L' else 0:.4f}",
                     flat_u=f"{win if res == 'W' else -1 if res == 'L' else 0:.4f}")
        n += 1
    _write(rows)
    return n


def record(rows=None, status=None):
    rows = [r for r in (rows if rows is not None else read()) if r["result"] in ("W", "L")
            and (status is None or r["status"] == status)]
    w = sum(r["result"] == "W" for r in rows)
    staked = sum(float(r["stake"] or 0) for r in rows)
    units = sum(float(r["profit_u"] or 0) for r in rows)
    flat = sum(float(r["flat_u"] or 0) for r in rows)
    return {"n": len(rows), "w": w, "l": len(rows) - w, "units": round(units, 2), "staked": round(staked, 2),
            "flat_u": round(flat, 2), "roi": round(100 * units / staked, 1) if staked else None}


def _short_why(why):
    """'projection 7 is -51.7% from the line (needs within 20%); DvP hurts (27)' -> 'proj 52% under line; DvP hurts (27)'."""
    out = []
    for part in str(why or "").split("; "):
        m = re.match(r"projection [\d.]+ is ([+-]?[\d.]+)% from the line", part)
        if m:
            v = float(m.group(1))
            part = f"proj {abs(v):.0f}% {'under' if v < 0 else 'over'} line"
        out.append(part)
    return "; ".join(out) or "–"


def note_lines(date):
    """Longshots section (owner, 12/06: "clean up longshots too, top 10 by props is clean"): picks and near misses as
    aligned, numbered tables like the Top 10 lists; the rules in one short paragraph at the bottom."""
    from nbaprops.output.note import md_table
    picks = read(date)
    go, wa = record(status="GO"), record(status="WATCH")
    lines = ["## Longshots", "",
             f"_Plus-money props (+{LONG_MIN_ODDS} to +{LONG_MAX_ODDS}) with real EV that the projection doesn't rule out. "
             f"GO = staked (up to {LONG_CAP:g}u), WATCH = tracked (0u). Separate from Tonight's bets. "
             f"Record: GO {go['w']}-{go['l']} ({go['units']:+.2f}u) · WATCH {wa['w']}-{wa['l']} ({wa['flat_u']:+.2f}u flat)._", ""]

    def line_txt(r):
        main = r.get("main")
        try:
            alt = main not in (None, "") and float(main) != float(r["line"])
        except (TypeError, ValueError):
            alt = False
        return f"{float(r['line']):g}" + (f" (main {float(main):g})" if alt else "")

    def proj_txt(r):
        p = r.get("proj")
        if p in (None, ""):
            return "–"
        g = float(p) - float(r["line"])
        return f"{float(p):g} ({g:+.1f})"
    dot = {"helps": "🟢 ", "hurts": "🔴 "}
    if picks:
        rows = []
        for i, r in enumerate(sorted(picks, key=lambda r: (r["status"] != "GO", -float(r["ev"]))), 1):
            res = {"W": "✅", "L": "❌", "P": "void"}.get(r.get("result"), "")
            rows.append([str(i), r["status"], r["player"], r["market"], r["side"].title(), line_txt(r),
                         f"{float(r['odds']):+g}", f"{100 * float(r['ev']):+.1f}%", proj_txt(r),
                         f"{dot.get(r.get('dvp_tag'), '')}{r.get('dvp') or '–'}", r.get("ceiling") or "–",
                         r.get("boosts") or "–", f"{r['sam']}" if r.get("sam") not in (None, "") else "–",
                         f"{float(r['stake']):.2f}u", f"{res} {r.get('actual') or ''}".strip() or "–"])
        lines += md_table([("#", "r"), ("Status", "l"), ("Player", "l"), ("Mkt", "l"), ("Side", "l"), ("Line", "r"),
                           ("FD", "r"), ("EV", "r"), ("Proj", "r"), ("DvP", "r"), ("L10", "c"), ("Boost", "l"),
                           ("Sam", "r"), ("Stake", "r"), ("Result", "l")], rows) + [""]
    else:
        lines += ["_No GO or WATCH longshots today._", ""]
    cand = [r for r in near_rows(date) if not r.get("tip") or _same_slate(r["tip"], date)]
    try:                                               # projection saved as missing at scan time: look it up on today's board
        from nbaprops.pricing import projctx as _P
        from nbaprops.sources.rotowire import norm as _n
        idx = _P.load(date)[0]
        for r in cand:
            b = idx.get((_n(r["player"]), r["market"])) if r.get("proj") in (None, "") else None
            if b and b.get("bp_proj") not in (None, ""):
                r["proj"] = float(b["bp_proj"])
                pct = 100 * (r["proj"] - float(r["line"])) / float(r["line"])
                rest = [w for w in str(r.get("why") or "").split("; ") if w and w != "no projection"]
                if abs(pct) > 100 * LONG_PROJ_GAP:
                    rest.insert(0, f"projection {r['proj']:g} is {pct:+.1f}% from the line")
                r["why"] = "; ".join(rest) or "–"
    except Exception:  # noqa: BLE001
        pass
    cand = sorted(cand, key=lambda r: -float(r["ev"]))[:10]
    if cand:
        lines += ["**Near misses: top 10 by EV** (missing one rule; not staked)", ""]
        rows = [[str(i), r["player"], r["market"], r["side"].title(), line_txt(r), f"{float(r['odds']):+g}",
                 f"{100 * float(r['ev']):+.1f}%", proj_txt(r), f"{r['sam']}" if r.get("sam") not in (None, "") else "–",
                 _short_why(r.get("why"))] for i, r in enumerate(cand, 1)]
        lines += md_table([("#", "r"), ("Player", "l"), ("Mkt", "l"), ("Side", "l"), ("Line", "r"), ("FD", "r"),
                           ("EV", "r"), ("Proj", "r"), ("Sam", "r"), ("Missing", "l")], rows) + [""]
    lines += [f"_Rules: EV +{100 * LONG_MIN_EV:g}% to +{100 * LONG_MAX_EV:g}% ({LONG_MIN_BOOKS}+ CNO books or "
              f"{LONG_MIN_SOURCES}+ Unabated sources); projection within {100 * LONG_PROJ_GAP:g}% of the line; cleared it at "
              f"least once in the last {LONG_CEIL_N}; DvP not hurting. GO also needs a boost (DvP helps, a teammate out, or "
              f"cleared {LONG_CEIL_STRONG}+ of {LONG_CEIL_N}); over +{LONG_GO_MAX_ODDS} it needs {100 * LONG_BIG_EV:g}%+ EV "
              f"or DvP helping. Stakes ¼K, one per player, {LONG_NIGHT_CAP:g}u a night. Proj (gap) = projection and "
              f"projection minus line; L10 = times cleared in the last {LONG_CEIL_N}._", ""]
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    ap.add_argument("--grade", metavar="DATE")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args()
    if a.grade:
        print(f"Longshots: graded {grade(a.grade)} for {a.grade}. GO {record(status='GO')}, WATCH {record(status='WATCH')}")
    elif a.record:
        print({"GO": record(status="GO"), "WATCH": record(status="WATCH")})
    else:
        print("\n".join(note_lines(a.date)))


if __name__ == "__main__":
    main()
