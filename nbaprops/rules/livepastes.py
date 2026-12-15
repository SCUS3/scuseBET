"""Live paste log: every screener row pasted while its game was under way (display only when pasted, never staked).

Each row keeps the paste time, FanDuel price, CrazyNinja EV and fair odds, books, BettingPros' pregame projection, the
halftime expected final and the live stat at that moment. After the games: graded from the final box score (flat 1u at
the pasted price), and CLV = the same prop's fair odds in your NEXT paste (fair_next x decimal(your price) - 1).
Stored in live_pastes.csv. Saved paste files (history/<date>/cno_paste_*.txt, half_paste_*.txt) can be backfilled.

    python3 -m nbaprops.rules.livepastes --backfill 2026-11-24   # rebuild a date from its saved paste files
    python3 -m nbaprops.rules.livepastes --grade 2026-11-25      # grade from box scores and set CLV
"""
from __future__ import annotations

import csv
import datetime as dt
import glob
import os
import re

from nbaprops.rules import ledger as L
from nbaprops.sources.rotowire import norm

PATH = os.path.join(L.HERE, "live_pastes.csv")
FIELDS = ["date", "at", "game", "player", "market", "side", "line", "odds", "ev", "fair", "books", "bp_proj", "bp_tag",
          "half_exp", "live_now", "clock", "source", "result", "actual", "profit_u", "clv_ev", "next_at",
          "min", "pf", "margin", "period", "elapsed", "live_score", "live_parts"]


def _num(v):
    try:
        return None if v in (None, "") else float(str(v).replace("%", "").replace("+", ""))
    except ValueError:
        return None


def _dec(a):
    a = float(a)
    return 1 + (a / 100 if a > 0 else 100 / -a)


def read(date=None):
    try:
        rows = list(csv.DictReader(open(PATH)))
    except OSError:
        return []
    return [r for r in rows if date is None or r["date"] == date]


def _write(rows):
    with open(PATH, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["date"], r["at"], r["player"], r["market"])))


def key(r):
    """Same prop, same minute AND same price/EV = a repeat (an updated price in the same minute is kept)."""
    return (r["date"], r["at"][:16], norm(r["player"]), r["market"], r["side"], str(_num(r["line"])),
            str(_num(r.get("odds"))), str(_num(r.get("ev"))))


def add(date, rows, at, source="screener"):
    """Append live rows (dicts with player, market, side, line, odds, ev, fair, books, bp_proj, bp_tag, half_exp, live_now,
    clock, game); a row already logged for the same minute is skipped."""
    old = read()
    have = {key(r) for r in old}
    new = []
    import json
    for x in rows:
        r = {k: x.get(k, "") for k in FIELDS}
        r.update(date=date, at=at, source=source)
        if r.get("elapsed") in ("", None) and r.get("period") not in ("", None):
            e = elapsed_min(r.get("period"), r.get("clock"))
            r["elapsed"] = "" if e is None else round(e, 1)
        if r.get("live_parts") in ("", None) and r.get("period") not in ("", None):
            prev = next((o for o in reversed(old + new) if o["date"] == date and norm(o["player"]) == norm(r["player"])
                         and o.get("min") not in ("", None)), None)
            try:
                parts = live_parts(dict(r, flags=x.get("flags", "")), prev)
                r["live_parts"] = json.dumps(parts)
                r["live_score"] = live_sam(dict(r, flags=x.get("flags", "")))[0]
            except Exception:  # noqa: BLE001
                pass
        if key(r) not in have:
            have.add(key(r))
            new.append(r)
    if new:
        _write(old + new)
    return new


def _paste_time(date, path):
    """UTC ISO time from a saved paste file name (..._HHMMSS.txt, UTC clock on the evening of ET date `date`)."""
    m = re.search(r"_(\d{6})(?:_hdr)?\.txt$", path)
    if not m:
        return None
    hh, mm, ss = int(m.group(1)[:2]), int(m.group(1)[2:4]), int(m.group(1)[4:])
    d = dt.date.fromisoformat(date) + dt.timedelta(days=1 if hh < 12 else 0)
    return f"{d.isoformat()}T{hh:02d}:{mm:02d}:{ss:02d}Z"


def parse_rows(text, date):
    """Screener rows (with or without the header) -> [{player, market, side, line, odds, ev, fair, books, game, tip}]."""
    from nbaprops.rules import screener as S
    out = []
    for t in (S._table(text) or S._loose_table(text)):
        if "fanduel" not in (t.get("book") or "").lower():
            continue
        mk = next((m for pat, m in S.MARKETS if re.search(pat, (t.get("market") or "").lower())), None)
        sm = S.SIDE.search(t.get("bet") or "")
        if not mk or not sm:
            continue
        names = S.names_map(date)
        pl = t["bet"][:sm.start()].strip()
        out.append({"player": names.get(norm(pl), pl), "market": mk, "side": "over" if sm.group(1).lower().startswith("o") else "under",
                    "line": float(sm.group(2)), "odds": t.get("odds"), "ev": _num(t.get("ev")), "fair": t.get("fair"),
                    "books": t.get("books"), "game": t.get("event"), "tip": S._when(t.get("date"), date)})
    return out


def backfill(date) -> int:
    """Rebuild a date's live rows from its saved paste files: rows whose game had tipped when the paste was saved."""
    from nbaprops.pricing import projctx as P
    files = sorted(f for f in glob.glob(os.path.join(L.HERE, "history", date, "*paste_*.txt")) if not f.endswith("_hdr.txt"))
    keep = [r for r in read() if r["date"] != date or r.get("source") not in ("screener", "backfill")]
    rows = []
    for f in files:
        at = _paste_time(date, f)
        if not at:
            continue
        for r in parse_rows(open(f).read(), date):
            if not r["tip"] or at <= r["tip"]:
                continue                                        # pregame row: logged by the pregame records instead
            c = P.context(date, r["player"], r["market"], r["side"], r["line"])
            rows.append(dict(r, date=date, at=at, source="backfill", bp_proj=c.get("proj") or "", bp_tag=c.get("tag") or ""))
    seen, out = set(), []
    for r in rows:
        k = key(r)
        if k not in seen:
            seen.add(k)
            out.append({k2: r.get(k2, "") for k2 in FIELDS})
    _write(keep + out)
    return len(out)


_SUMMARY: dict = {}


def _summary(game_id):
    from nbaprops.sources import espn as BX
    if game_id not in _SUMMARY:
        _SUMMARY[game_id] = BX._get(f"{BX.ESPN}/summary?event={game_id}")
    return _SUMMARY[game_id]


def stats_at(game_id, at_iso):
    """{norm name: {PTS, REB, AST, 3PM}} from ESPN's play-by-play up to a wall-clock time, and the game clock then."""
    j = _summary(game_id)
    names = {}
    for t in (j.get("boxscore") or {}).get("players", []):
        for st in t.get("statistics", [])[:1]:
            for a in st.get("athletes", []):
                names[str(a.get("athlete", {}).get("id"))] = a.get("athlete", {}).get("displayName", "")
    st: dict = {}
    clock = ""
    for p in j.get("plays", []):
        wc = p.get("wallclock") or ""
        if not wc or wc > at_iso:
            break
        per = (p.get("period") or {}).get("number") or 1
        clock = f"{(p.get('clock') or {}).get('displayValue', '')} Q{per}" if per <= 4 else f"{(p.get('clock') or {}).get('displayValue', '')} OT"
        typ = ((p.get("type") or {}).get("text") or "").lower()
        txt = (p.get("text") or "").lower()
        parts = [str(x.get("athlete", {}).get("id")) for x in p.get("participants") or []]
        get = lambda a: st.setdefault(norm(names.get(a, "")), {"PTS": 0, "REB": 0, "AST": 0, "3PM": 0})
        if p.get("scoringPlay") and parts:
            v = int(p.get("scoreValue") or 0)
            get(parts[0])["PTS"] += v
            if v == 3:
                get(parts[0])["3PM"] += 1
            if "assist" in txt and len(parts) >= 2:
                get(parts[1])["AST"] += 1
        if "rebound" in typ and parts:
            get(parts[0])["REB"] += 1
    return st, clock


def state_at(game_id, at_iso):
    """Game state at a wall-clock time from ESPN's play-by-play: {"period", "clock", "margin", "pf": {norm name: fouls}}.
    Fouls = personal / shooting / loose-ball / offensive fouls (technicals and the duplicate turnover entry skipped)."""
    j = _summary(game_id)
    names = {}
    for t in (j.get("boxscore") or {}).get("players", []):
        for st in t.get("statistics", [])[:1]:
            for a in st.get("athletes", []):
                names[str(a.get("athlete", {}).get("id"))] = a.get("athlete", {}).get("displayName", "")
    out = {"period": None, "clock": "", "margin": None, "pf": {}}
    for p in j.get("plays", []):
        wc = p.get("wallclock") or ""
        if not wc or wc > at_iso:
            break
        out["period"] = (p.get("period") or {}).get("number") or out["period"]
        out["clock"] = (p.get("clock") or {}).get("displayValue", "")
        if p.get("homeScore") is not None and p.get("awayScore") is not None:
            out["margin"] = abs(int(p["homeScore"]) - int(p["awayScore"]))
        typ = ((p.get("type") or {}).get("text") or "").lower()
        if "foul" in typ and "turnover" not in typ and "technical" not in typ and "flagrant" not in typ:
            ids = [str(x.get("athlete", {}).get("id")) for x in p.get("participants") or []]
            if ids:
                k = norm(names.get(ids[0], ""))
                out["pf"][k] = out["pf"].get(k, 0) + 1
    return out


def box_minutes(game_id):
    """{norm name: minutes} from ESPN's box score as it stands now."""
    j = _summary(game_id)
    out = {}
    for t in (j.get("boxscore") or {}).get("players", []):
        for st in t.get("statistics", [])[:1]:
            keys = st.get("keys") or []
            for a in st.get("athletes", []):
                d = dict(zip(keys, a.get("stats") or []))
                try:
                    out[norm(a.get("athlete", {}).get("displayName", ""))] = int(d.get("minutes"))
                except (TypeError, ValueError):
                    pass
    return out


def derived_proj(date, player, market):
    """A projection for a market BettingPros has no row for, from the same player's other BettingPros rows today
    (PTS = P+A - AST, P+R - REB or PRA - REB - AST, and so on). None when no combination is complete."""
    from nbaprops.pricing import projctx as _P
    idx = _P.load(date)[0]
    k = norm(player)

    def g(m):
        r = idx.get((k, m))
        try:
            return float(r["bp_proj"]) if r else None
        except (TypeError, ValueError):
            return None
    recipes = {"PTS": [("P+A", "-AST"), ("P+R", "-REB"), ("PRA", "-REB", "-AST")],
               "REB": [("P+R", "-PTS"), ("R+A", "-AST"), ("PRA", "-PTS", "-AST")],
               "AST": [("P+A", "-PTS"), ("R+A", "-REB"), ("PRA", "-PTS", "-REB")],
               "P+A": [("PTS", "AST"), ("PRA", "-REB")], "P+R": [("PTS", "REB"), ("PRA", "-AST")],
               "R+A": [("REB", "AST"), ("PRA", "-PTS")], "PRA": [("PTS", "REB", "AST"), ("P+A", "REB"), ("P+R", "AST")]}
    for rec in recipes.get(market, []):
        vals = [(-1 if m.startswith("-") else 1, g(m.lstrip("-"))) for m in rec]
        if all(v is not None for _, v in vals):
            return round(sum(s * v for s, v in vals), 1)
    return None


PARTS = {"PTS": ("PTS",), "REB": ("REB",), "AST": ("AST",), "3PM": ("3PM",), "P+A": ("PTS", "AST"), "P+R": ("PTS", "REB"),
         "R+A": ("REB", "AST"), "PRA": ("PTS", "REB", "AST")}


def enrich(date) -> int:
    """Fill 'Live at paste' (the stat when you pasted, rebuilt from timestamped play-by-play), the game clock then, and
    'Halftime exp.' (the halftime snapshot's expected final) where missing. Free ESPN data. -> rows filled."""
    import json
    from nbaprops.rules import halftime as H
    rows = read()
    mine = [r for r in rows if r["date"] == date and (r.get("live_now") in ("", None) or r.get("half_exp") in ("", None)
                                                      or r.get("period") in ("", None))]
    if not mine:
        return 0
    exp, game_of = {}, {}
    try:
        for g in json.load(open(H.snapshot_path(date))).values():
            for x in g.get("rows", []):
                exp[(norm(x["player"]), x["market"])] = x.get("exp_final")
    except (OSError, ValueError):
        pass
    try:
        for g in H.games(date):
            j = _summary(g["id"])
            for t in (j.get("boxscore") or {}).get("players", []):
                for st in t.get("statistics", [])[:1]:
                    for a in st.get("athletes", []):
                        game_of[norm(a.get("athlete", {}).get("displayName", ""))] = g["id"]
    except Exception:  # noqa: BLE001
        pass
    n = 0
    for r in mine:
        k = norm(r["player"])
        if r.get("half_exp") in ("", None) and exp.get((k, r["market"])) is not None:
            r["half_exp"] = exp[(k, r["market"])]
        gid = game_of.get(k)
        if r.get("live_now") in ("", None) and gid and r["market"] in PARTS:
            st, clock = stats_at(gid, r["at"])
            s = st.get(k) or {"PTS": 0, "REB": 0, "AST": 0, "3PM": 0}
            r["live_now"] = sum(s[p] for p in PARTS[r["market"]])
            r["clock"] = r.get("clock") or clock
        if gid and _fill_state(r, gid, k):
            n += 1
            continue
        n += 1
    _write(rows)
    return n


def _fill_state(r, gid, k) -> bool:
    """Period, clock, margin and fouls at the paste (play-by-play); minutes from the box score only when the paste is
    under 15 min old (the box score is 'now', not 'at the paste'). Then the live parts and live Sam are re-saved."""
    import json
    if r.get("period") not in ("", None):
        return False
    try:
        s = state_at(gid, r["at"])
    except Exception:  # noqa: BLE001
        return False
    if not s["period"]:
        return False
    r["period"] = s["period"]
    if s["clock"]:
        r["clock"] = f"{s['clock']} - {s['period']}"
    c = s["clock"] or "0"
    try:
        left = int(c.split(":")[0]) + float(c.split(":")[1]) / 60 if ":" in c else float(c) / 60
    except ValueError:
        left = None
    per = s["period"]
    e = None if left is None else (12.0 * min(per - 1, 4) + 5.0 * max(per - 5, 0) + (12.0 if per <= 4 else 5.0) - left)
    r["elapsed"] = "" if e is None else round(e, 1)
    r["margin"] = "" if s["margin"] is None else s["margin"]
    r["pf"] = s["pf"].get(k, 0)
    try:
        age = (dt.datetime.now(dt.UTC) - dt.datetime.fromisoformat(r["at"].replace("Z", "+00:00"))).total_seconds()
    except ValueError:
        age = 1e9
    if r.get("min") in ("", None) and age < 900:
        m = box_minutes(gid).get(k)
        r["min"] = "" if m is None else m
    try:
        r["live_parts"] = json.dumps(live_parts(r))
        r["live_score"] = live_sam(dict(r, live_parts=""))[0]
    except Exception:  # noqa: BLE001
        pass
    return True


def grade(date) -> tuple[int, int]:
    """Final result and CLV for a date's live rows. -> (graded, still pending)."""
    from nbaprops.grading import grade as G
    from nbaprops.sources import espn as BX
    rows = read()
    mine = [r for r in rows if r["date"] == date]
    try:
        box = BX.finals(date, log=lambda *a: None)
    except Exception:  # noqa: BLE001
        box = {}
    n = pend = 0
    by_prop: dict = {}
    for r in mine:
        by_prop.setdefault((norm(r["player"]), r["market"], r["side"], str(_num(r["line"]))), []).append(r)
    for lst in by_prop.values():
        lst.sort(key=lambda r: r["at"])
        for i, r in enumerate(lst):
            nxt = next((x for x in lst[i + 1:] if x["at"][:16] > r["at"][:16] and _num(x.get("fair")) is not None), None)
            if nxt and _num(r.get("odds")) is not None:
                f_next = 1 / _dec(_num(nxt["fair"]))
                r["clv_ev"], r["next_at"] = round(100 * (f_next * _dec(_num(r["odds"])) - 1), 2), nxt["at"]
    for r in mine:
        if r.get("result"):
            continue
        p = BX.lookup(box, r["player"]) if box else None
        v = BX.stat(p, r["market"]) if p else None
        if v is None:
            pend += 1
            continue
        res = G.grade(r["side"], _num(r["line"]), v)
        r.update(result=res, actual=v, profit_u=G.profit(_num(r["odds"]), res) if _num(r["odds"]) is not None else "")
        n += 1
    _write(rows)
    return n, pend


def summary(version=None):
    """Rows and totals for the dashboard (newest first)."""
    rows = [r for r in read() if version is None or L.in_version({"date": r["date"]}, version)]
    graded = [r for r in rows if r.get("result") in ("W", "L", "P")]
    clv = [_num(r["clv_ev"]) for r in rows if _num(r.get("clv_ev")) is not None]
    evs = [_num(r["ev"]) for r in rows if _num(r.get("ev")) is not None]
    units = sum(_num(r.get("profit_u")) or 0 for r in graded)
    first = {}                                         # Live +EV record (v2.2): each prop once, at its first +EV live paste
    for r in sorted(rows, key=lambda r: r["at"]):
        if (_num(r.get("ev")) or 0) > 0:
            first.setdefault((r["date"], norm(r["player"]), r["market"], r["side"], str(_num(r["line"]))), r)
    eg = [r for r in first.values() if r.get("result") in ("W", "L", "P")]
    ev_rec = {"n": len(first), "graded": len(eg), "w": sum(r["result"] == "W" for r in eg), "l": sum(r["result"] == "L" for r in eg),
              "p": sum(r["result"] == "P" for r in eg), "units": round(sum(_num(r.get("profit_u")) or 0 for r in eg), 2),
              "avg_ev": round(sum(_num(r["ev"]) for r in first.values()) / len(first), 2) if first else None}
    def _rec(sub):
        g = [r for r in sub if r.get("result") in ("W", "L", "P")]
        return {"n": len(sub), "w": sum(r["result"] == "W" for r in g), "l": sum(r["result"] == "L" for r in g),
                "p": sum(r["result"] == "P" for r in g), "units": round(sum(_num(r.get("profit_u")) or 0 for r in g), 2)}
    from nbaprops.pricing import projctx as _P
    def _tags(r):
        try:
            t = _P.context(r["date"], r["player"], r["market"], r["side"], float(r["line"]))["tag"]
        except Exception:  # noqa: BLE001
            t = "none"
        d = _P.dvp_effect(r["side"], _P.dvp_of(r["date"], r["player"], r["market"]))
        return t, d
    tagged = [(r,) + _tags(r) for r in first.values()]
    ev_rec["splits"] = [
        dict(_rec([r for r, t, d in tagged if t in ("agrees", "lean agrees")]), label="Live + Proj Model agrees"),
        dict(_rec([r for r, t, d in tagged if t in ("disagrees", "lean disagrees")]), label="Live, Proj Model disagrees"),
        dict(_rec([r for r, t, d in tagged if d == "helps"]), label="Live + DvP helps"),
        dict(_rec([r for r, t, d in tagged if t in ("agrees", "lean agrees") and d == "helps"]), label="Live + Proj Model + DvP"),
        dict(_rec([r for r, t, d in tagged if (_num(r.get("ev")) or 0) >= 10]), label="Live 10%+ EV"),
        dict(_rec([r for r, t, d in tagged if (_num(r.get("ev")) or 0) < 10]), label="Live under 10% EV")]
    try:
        ev_rec["algos"] = algo_records(version)
    except Exception:  # noqa: BLE001
        ev_rec["algos"] = []
    return {"ev_record": ev_rec, "rows": sorted(rows, key=lambda r: r["at"], reverse=True), "n": len(rows),
            "w": sum(r["result"] == "W" for r in graded), "l": sum(r["result"] == "L" for r in graded),
            "p": sum(r["result"] == "P" for r in graded), "units": round(units, 2),
            "avg_ev": round(sum(evs) / len(evs), 2) if evs else None, "avg_clv": round(sum(clv) / len(clv), 2) if clv else None,
            "clv_n": len(clv)}



def fair_prob(v):
    """Fair odds as pasted ('+113', '-148') -> probability; None if missing."""
    a = _num(v)
    if a is None or a == 0:
        return None
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def playable_to(r, margin=0.02):
    """Worst FanDuel price (American) still +margin EV at the row's fair probability, or None."""
    p = fair_prob(r.get("fair"))
    if not p or not 0 < p < 1:
        return None
    dec = (1 + margin) / p
    if dec <= 1:
        return None
    return round((dec - 1) * 100) if dec >= 2 else round(-100 / (dec - 1))


def live_sam_pregame_style(r):
    """Sam score for a live paste row: the same parts as pregame (market edge, quality, Projection Model, DvP, role, form,
    consensus), with line movement held neutral (a live price moves with the game, not with the market's opinion).
    -> (score, tier) or (None, None)."""
    from nbaprops.pricing import samscore as SS
    row = {"date": r["date"], "player": r["player"], "market": r["market"], "side": r["side"], "line": r["line"],
           "odds": r.get("odds"), "entry_ev": (_num(r.get("ev")) or 0) / 100, "sources": r.get("books") or 0}
    try:
        feat = SS.features(row)
    except Exception:  # noqa: BLE001
        return None, None
    feat["parts"]["move"] = 0.5
    s = SS.total(feat, SS.active_weights())
    return s, SS.tier(s)


# Live rows through the same algorithms as pregame (owner, 2026-11-29: "add live bets I send ... to the algorithms").
# Each algorithm's own rule applied to the live paste row (CrazyNinja's EV at the pasted FanDuel price, the Projection
# Model's pregame projection, DvP). Kept as separate live records (flat 1u at the pasted price, each prop once at its
# first qualifying paste), so the pregame records keep their "logged before tip" meaning. Never staked.
LIVE_ALGOS = [("rule", "Your rule (live)"), ("scr", "CNO screener (live)"), ("two3", "2 of 3 (live)"),
              ("allev", "All +EV (live)"), ("ev10", "10%+ EV (live)")]


_TAGS: dict = {}


def ev_pct(r):
    """EV % for a live row: the pasted EV column, but never above the EV its own fair odds imply at the pasted price
    (a row like 'Goodwin o5.5 +124, fair +142, 23.99%' is a CrazyNinja glitch: the fair says it's -EV)."""
    col = _num(r.get("ev"))
    p, odds = fair_prob(r.get("fair")), _num(r.get("odds"))
    if p and odds is not None and 0 < p < 1:
        implied = 100 * (p * _dec(odds) - 1)
        return implied if col is None else min(col, implied)
    return col


def tags(r):
    """(Projection Model tag, DvP effect) for a live row: side-aware, from the pregame board (cached per process)."""
    k = (r.get("date"), norm(r.get("player") or ""), r.get("market"), r.get("side"), str(_num(r.get("line"))))
    if k not in _TAGS:
        _TAGS[k] = _tags(r)
    return _TAGS[k]


def _tags(r):
    from nbaprops.pricing import projctx as _P
    try:
        t = _P.context(r["date"], r["player"], r["market"], r["side"], float(r["line"]))["tag"]
    except Exception:  # noqa: BLE001
        t = "none"
    if t == "none":                                    # no BettingPros row for this market: build it from the combos
        try:
            p, line = derived_proj(r["date"], r["player"], r["market"]), float(r["line"])
            if p is not None and p != line:
                t = "lean agrees" if (p > line) == (r.get("side") == "over") else "lean disagrees"
        except Exception:  # noqa: BLE001
            pass
    try:
        d = _P.dvp_effect(r["side"], _P.dvp_of(r["date"], r["player"], r["market"]))
    except Exception:  # noqa: BLE001
        d = None
    return t, d


def algos(r, t=None, d=None):
    """Algorithm keys a live paste row qualifies for (same rules as pregame, applied to the live price)."""
    from nbaprops import config as C
    if t is None and d is None:
        t, d = tags(r)
    ev = (ev_pct(r) or 0) / 100
    odds, books = _num(r.get("odds")), _num(r.get("books"))
    agrees, helps = t in ("agrees", "lean agrees"), d == "helps"
    out = []
    if ev <= 0:
        return out
    out.append("allev")
    if agrees:
        out.append("rule")
    if ev >= C.SCREENER_MIN_EV and (books or 0) >= C.SCREENER_FIXED["min_books"] and odds is not None \
            and odds <= C.SCREENER_FIXED["max_odds"]:
        out.append("scr")
    if agrees or helps:
        out.append("two3")
    if ev >= C.EV10_MIN:
        out.append("ev10")
    return out


def algo_rows(date=None, latest=False):
    """{algo key: [row]} - each prop once per algorithm, at its first qualifying live paste (the record), or with
    latest=True its most recent qualifying paste (for display: the current price and Live Sam). Rows get 'algos'."""
    out = {k: {} for k, _ in LIVE_ALGOS}
    for r in sorted(read(date), key=lambda r: r["at"]):
        ks = algos(r)
        for k in ks:
            if latest:
                out[k][(r["date"], norm(r["player"]), r["market"], r["side"], str(_num(r["line"])))] = dict(r, algos=ks)
                continue
            out[k].setdefault((r["date"], norm(r["player"]), r["market"], r["side"], str(_num(r["line"]))), dict(r, algos=ks))
    return {k: list(v.values()) for k, v in out.items()}


def algo_records(version=None):
    """Live record per algorithm (flat 1u): [{key, label, n, w, l, p, units}]."""
    rows = algo_rows()
    res = []
    for k, label in LIVE_ALGOS:
        sub = [r for r in rows[k] if version is None or L.in_version({"date": r["date"]}, version)]
        g = [r for r in sub if r.get("result") in ("W", "L", "P")]
        res.append({"key": k, "label": label, "n": len(sub), "w": sum(r["result"] == "W" for r in g),
                    "l": sum(r["result"] == "L" for r in g), "p": sum(r["result"] == "P" for r in g),
                    "units": round(sum(_num(r.get("profit_u")) or 0 for r in g), 2)})
    return res



# ------------------------------------------------------------------ live Sam score v1 (2026-11-29)
LIVE_W_PATH = os.path.join(L.HERE, "live_sam_weights.json")
LIVE_PART_LABEL = {"edge": "CrazyNinja EV (6%+ = full)", "proj": "Projection Model agrees", "discount": "slow start the projection still backs",
                   "game": "close game (no blowout)", "fouls": "no foul trouble", "minutes": "normal minutes (not benched)",
                   "books": "books in the market (8+ = full)"}


def elapsed_min(period, detail):
    """Game minutes played from ESPN's period + short detail ('8:30 - 2nd', 'Halftime', 'End of 1st')."""
    d = (detail or "").lower()
    try:
        per = int(period or 0)
    except (TypeError, ValueError):
        per = 0
    if "half" in d:
        return 24.0
    if d.startswith("end of"):
        return 12.0 * per
    m = re.match(r"(\d+):(\d+)", d)
    if m and per:
        return 12.0 * (per - 1) + 12.0 - (int(m.group(1)) + int(m.group(2)) / 60)
    return None


def live_weights():
    """Current live Sam weights: adapted (live_sam_weights.json) once enough graded rows, else the hand-set ones."""
    from nbaprops import config as C
    try:
        import json
        w = json.load(open(LIVE_W_PATH)).get("weights")
        if w and set(w) == set(C.LIVE_SAM_WEIGHTS):
            return w
    except (OSError, ValueError):
        pass
    return dict(C.LIVE_SAM_WEIGHTS)


def live_parts(r, prev=None):
    """0-1 fraction per live part for one row; missing data = 0.5 (neutral). `prev` = an earlier paste of the same
    player tonight (minutes unchanged while the clock ran 4+ minutes = benched)."""
    ev = (ev_pct(r) or 0) / 100
    t, _d = tags(r)
    f = {"edge": max(0.0, min(ev / 0.06, 1.0))}
    f["proj"] = 1.0 if t in ("agrees", "lean agrees") else 0.0 if t in ("disagrees", "lean disagrees") else 0.4
    proj, line, now = _num(r.get("bp_proj")), _num(r.get("line")), _num(r.get("live_now"))
    el = _num(r.get("elapsed"))
    if proj is None:
        try:
            from nbaprops.pricing import projctx as _P
            proj = _P.context(r["date"], r["player"], r["market"], r["side"], float(r["line"])).get("proj")
        except Exception:  # noqa: BLE001
            proj = None
        if proj is None:
            try:
                proj = derived_proj(r["date"], r["player"], r["market"])
            except Exception:  # noqa: BLE001
                proj = None
    if r.get("side") == "under" and None not in (proj, now) and now >= proj:
        f["proj"] = 0.0                                 # already past his own projection: it no longer backs the under
    if None in (proj, line, now, el) or el <= 0 or t not in ("agrees", "lean agrees"):
        f["discount"] = 0.5 if t not in ("disagrees", "lean disagrees") else 0.0
    else:                                              # behind the projection's pace = a discount for an OVER (slow start,
        pace = proj * min(el, 48) / 48                 # longer price) and more room for an UNDER; ahead of pace = neither
        behind = (pace - now) / max(proj, 1)
        f["discount"] = max(0.0, min(0.5 + behind * 2.5, 1.0))
    m = _num(r.get("margin"))
    per = _num(r.get("period")) or 0
    if m is None:
        f["game"] = 0.5
    elif r.get("side") == "under":                      # unders: a blowout benches the starters (helps); a close game
        f["game"] = 0.6 if m <= 8 else 0.8 if m <= 12 else 1.0   # keeps them on the floor (owner, 11/30: Coby White u24.5)
    else:
        f["game"] = 1.0 if m <= 8 else 0.7 if m <= 12 else 0.35 if m <= 16 else 0.0
        if per >= 4 and m > 12:
            f["game"] = 0.0
    pf = _num(r.get("pf"))
    if pf is None:
        f["fouls"] = 0.5
    else:
        f["fouls"] = 1.0 if pf <= 2 else (0.6 if per >= 3 else 0.3) if pf == 3 else (0.35 if per >= 4 else 0.1) if pf == 4 else 0.0
    mins = _num(r.get("min"))
    if mins is None or el is None:
        f["minutes"] = 0.5
    elif el < 6:
        f["minutes"] = 0.6
    else:
        share = mins / el
        f["minutes"] = max(0.0, min((share - 0.3) / 0.3, 1.0))
        if prev and _num(prev.get("min")) == mins and (el - (_num(prev.get("elapsed")) or el)) >= 4:
            f["minutes"] = 0.0                          # same minutes while the clock ran: on the bench
    b = _num(r.get("books")) or 0
    f["books"] = 1.0 if b >= 8 else 0.7 if b >= 6 else 0.4 if b >= 4 else 0.1
    return {k: round(v, 3) for k, v in f.items()}


def live_sam(r, prev=None):
    """Live Sam score v1 (0-100, tiers as pregame) -> (score, tier). Uses the row's saved parts when it has them."""
    from nbaprops.pricing import samscore as SS
    import json
    parts = None
    if r.get("live_parts") and prev is None:
        try:
            parts = json.loads(r["live_parts"])
        except ValueError:
            parts = None
    if parts is None:
        try:
            parts = live_parts(r, prev)
        except Exception:  # noqa: BLE001
            return None, None
    w = live_weights()
    s = round(sum(w[k] * parts.get(k, 0.5) for k in w) / sum(w.values()) * 100, 1)
    if "ejected" in str(r.get("flags") or "").lower():
        s = 0.0
    return s, SS.tier(s)


class LiveAdaptError(RuntimeError):
    """The live weight adaptation failed; live_sam_weights.json was left unchanged."""


def adapt_live(min_n=None, shrink=None, night=None, write=True):
    """Nightly: a live part moves off its hand-set weight only when the 95% interval of its lift (units per 1u, high part
    vs. low part) excludes zero on 3 nightly fits in a row (gate.py, owner 12/14); then by n / (n + shrink), lift capped
    at +/-50%. No rescale: parts that don't move keep their hand-set weight. Any error or invalid result raises
    LiveAdaptError and leaves live_sam_weights.json unchanged."""
    try:
        return _adapt_live(min_n, shrink, night, write)
    except LiveAdaptError:
        raise
    except Exception as e:  # noqa: BLE001
        raise LiveAdaptError(f"{type(e).__name__}: {e}") from e


def _adapt_live(min_n, shrink, night, write):
    import datetime as dt
    import json
    import math
    import os as _os
    from nbaprops import config as C
    from nbaprops.pricing import gate as G
    min_n = C.LIVE_SAM_MIN_N if min_n is None else min_n
    shrink = C.LIVE_SAM_SHRINK if shrink is None else shrink
    night = night or (dt.datetime.now(dt.UTC).date() - dt.timedelta(days=1)).isoformat()
    rows = [r for r in read() if r.get("result") in ("W", "L") and r.get("live_parts")]
    base = dict(C.LIVE_SAM_WEIGHTS)
    try:
        prev = json.load(open(LIVE_W_PATH)).get("gate")
    except (OSError, ValueError):
        prev = None
    out = {"n": len(rows), "weights": dict(base), "lift": {}, "moved": [], "updated": L.utc_now()}
    sig = {}
    for part in base:
        hi = [_num(r["profit_u"]) or 0 for r in rows if json.loads(r["live_parts"]).get(part, 0.5) >= 0.67]
        lo = [_num(r["profit_u"]) or 0 for r in rows if json.loads(r["live_parts"]).get(part, 0.5) <= 0.33]
        lift = se = None
        if len(hi) >= 8 and len(lo) >= 8:
            mh, ml = sum(hi) / len(hi), sum(lo) / len(lo)
            vh = sum((x - mh) ** 2 for x in hi) / (len(hi) - 1)
            vl = sum((x - ml) ** 2 for x in lo) / (len(lo) - 1)
            lift, se = mh - ml, math.sqrt(vh / len(hi) + vl / len(lo))
        out["lift"][part] = {"lift": None if lift is None else round(lift, 3), "se": None if se is None else round(se, 3),
                             "hi": len(hi), "lo": len(lo)}
        sig[part] = len(rows) >= min_n and G.excludes_zero(lift, se)
    gate = G.streaks(prev, night, sig)
    out["gate"] = gate
    k = len(rows) / (len(rows) + shrink)
    for part in G.moves(gate):
        lift = out["lift"][part]["lift"] or 0.0
        out["weights"][part] = round(base[part] * (1 + max(-0.5, min(lift, 0.5)) * k), 1)
        out["moved"].append(part)
    bad = {p: v for p, v in out["weights"].items() if not math.isfinite(v) or v < 0}
    if bad or set(out["weights"]) != set(base):
        raise LiveAdaptError(f"invalid live weights {bad or sorted(out['weights'])}")
    if write:
        tmp = LIVE_W_PATH + ".tmp"
        json.dump(out, open(tmp, "w"), indent=1)
        _os.replace(tmp, LIVE_W_PATH)
    return out


def units(r):
    """Quarter-Kelly stake (u) for a live row at its pasted price and CrazyNinja fair, same cap as BETs; 0 if not +EV."""
    from nbaprops.app import value as V
    p, odds = fair_prob(r.get("fair")), _num(r.get("odds"))
    if not p or odds is None:
        return 0.0
    try:
        return round(V.bet_kelly(p, odds, V.bet_cap()[0]), 2)
    except Exception:  # noqa: BLE001
        return 0.0


def qualified_record(forward_only=True):
    """Graded live rows that met the staking rule at paste (EV +2% to the stale cap, live Sam B+ at paste), each prop once:
    {n, w, l, p, units, clv, clv_n}. Forward rows only by default (owner, 12/05: backfilled pastes don't open the gate)."""
    from nbaprops import config as C
    seen = {}
    for r in sorted(read(), key=lambda r: r["at"]):
        if r.get("result") not in ("W", "L", "P"):
            continue
        if forward_only and r["date"] < C.LIVE_FORWARD_FROM:
            continue
        ev = (_num(r.get("ev")) or 0) / 100
        sam = _num(r.get("live_score"))
        sam = live_sam(r)[0] if sam is None else sam
        if C.LIVE_BET_MIN_EV <= ev <= C.LIVE_STALE_EV and sam is not None and sam >= C.LIVE_BET_MIN_SAM:
            seen.setdefault((r["date"], r["player"], r["market"], r["side"], r["line"]), r)
    q = list(seen.values())
    cl = [_num(r.get("clv_ev")) for r in q if _num(r.get("clv_ev")) is not None]
    return {"n": len(q), "w": sum(r["result"] == "W" for r in q), "l": sum(r["result"] == "L" for r in q),
            "p": sum(r["result"] == "P" for r in q), "units": round(sum(_num(r.get("profit_u")) or 0 for r in q), 2),
            "clv": round(sum(cl) / len(cl), 2) if cl else None, "clv_n": len(cl)}

if __name__ == "__main__":
    import sys
    if "--backfill" in sys.argv:
        d = sys.argv[sys.argv.index("--backfill") + 1]
        print(f"{d}: {backfill(d)} live rows rebuilt from saved pastes")
    if "--grade" in sys.argv:
        d = sys.argv[sys.argv.index("--grade") + 1]
        print(f"{d}: {enrich(d)} live rows filled (live stat at paste, halftime expected)")
        g, p = grade(d)
        print(f"{d}: {g} live rows graded, {p} pending")
        try:
            a = adapt_live(night=d)
        except LiveAdaptError as e:
            print(f"ERROR: live Sam weight adaptation FAILED ({e}); live_sam_weights.json unchanged.", file=sys.stderr)
            print(f"ERROR: live Sam weight adaptation FAILED ({e}); live_sam_weights.json unchanged.")
            sys.exit(1)
        print(f"Live Sam weights ({a['n']} graded rows with parts; moved: {', '.join(a['moved']) or 'none'}): "
              + ", ".join(f"{k} {v}" for k, v in a["weights"].items())
              + " | nights in a row excluding 0: " + ", ".join(f"{k} {v}" for k, v in a["gate"]["streak"].items()))
