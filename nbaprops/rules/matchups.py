"""Sam Matchup Score (owner, 12/04): ranks each of the night's games for player-prop betting, 0-100.

Parts (each 0-1 x its weight; missing data = neutral .5):
  script    pregame spread: |spread| <= 3 = 1 · <= 6 = .75 · <= 9 = .5 · <= 12 = .25 · more = 0 (blowouts bench starters)
  total     pregame over/under: 210 or lower = 0 up to 240+ = 1 (points and possessions to go around)
  defense   average DvP of the game's props (1 softest .. 30 toughest): soft defenses on both sides score high
  market    +EV props found in this game today (Unabated, CNO pastes, alt ladder): 5+ = full
  injuries  players ruled out on either side (RotoWire): 4+ = full (minutes and shots to redistribute)
  rest      both rested = 1 · one team on a back-to-back = .5 · both = .25 (3 in 4 nights counts half a back-to-back)
  stakes    both teams' records: good teams and an even matchup play their starters full minutes
Lean: OVERS when the script and total parts are both .5 or more, UNDERS when both are under .5, else MIXED.

    python3 -m nbaprops.rules.matchups [--date YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import json
import os

WEIGHTS = {"script": 25, "total": 20, "defense": 15, "market": 15, "injuries": 10, "rest": 10, "stakes": 5}
LABELS = {"script": "Game script", "total": "Game total", "defense": "Defense (DvP)", "market": "+EV props",
          "injuries": "Injuries", "rest": "Rest", "stakes": "Stakes"}
OUT = ("out", "ofs")


def _scoreboard(date):
    from nbaprops.sources import espn as BX
    return BX._get(f"{BX.ESPN}/scoreboard?dates={date.replace('-', '')}&limit=100")


def _wpct(rec):
    try:
        w, lo = (int(x) for x in rec.split("-")[:2])
        return w / (w + lo) if w + lo else None
    except (ValueError, AttributeError):
        return None


def script_f(spread):
    a = abs(spread)
    return 1.0 if a <= 3 else 0.75 if a <= 6 else 0.5 if a <= 9 else 0.25 if a <= 12 else 0.0


def total_f(total):
    return max(0.0, min((float(total) - 210) / 30, 1.0))


def _board(date):
    from nbaprops.rules import ledger as L
    from nbaprops.sources import gamectx as G
    p = os.path.join(L.HERE, f"bp_props_{date}.csv")
    out = {}
    if os.path.exists(p):
        for r in csv.DictReader(open(p)):
            out.setdefault(G.team(r.get("team")), []).append(r)
    return out


def _outs(date):
    from nbaprops.rules import ledger as L
    from nbaprops.sources import gamectx as G
    fs = sorted(glob.glob(os.path.join(L.HERE, "history", date, "rotowire_*.json")))
    out = {}
    if fs:
        try:
            for p in json.load(open(fs[-1])):
                if (p.get("status") or "").lower() in OUT:
                    out.setdefault(G.team(p.get("team")), []).append(p["name"])
        except (OSError, ValueError):
            pass
    return out


def _ev_counts(date, board):
    from nbaprops.rules import ledger as L
    from nbaprops.sources.rotowire import norm
    team_of = {norm(r["player"]): t for t, rows in board.items() for r in rows}
    seen, out = set(), {}
    for r in L._read(L.LEDGER):
        if r["date"] != date or r["strategy"] not in ("all_ev", "bet_only", "bet_agree", "alt_mkt", "alt_proj", "cno_scr", "my_rule"):
            continue
        k = (r["player"], r["market"], r["side"], r["line"])
        t = team_of.get(norm(r["player"]))
        if k in seen or not t:
            continue
        seen.add(k)
        out[t] = out.get(t, 0) + 1
    return out


def rank(date):
    """[{game, tip, status, score, lean, parts (points), facts}] best first."""
    from nbaprops.sources import gamectx as G
    try:
        sb = _scoreboard(date)
    except Exception:  # noqa: BLE001
        return []
    gl, rs = G.lines(date) or {}, G.rest(date) or {}
    board, outs = _board(date), _outs(date)
    evs = _ev_counts(date, board)
    res = []
    for e in sb.get("events", []):
        comp = (e.get("competitions") or [{}])[0]
        cs = {c.get("homeAway"): c for c in comp.get("competitors", [])}
        h, a = cs.get("home"), cs.get("away")
        if not h or not a:
            continue
        ht, at = h["team"]["abbreviation"], a["team"]["abbreviation"]
        rec = {t: next((x.get("summary") for x in c.get("records") or [] if x.get("type") == "total"), None) for t, c in ((ht, h), (at, a))}
        f, facts = {}, {}
        line = gl.get(ht) or {}
        if line.get("spread") is not None:
            f["script"] = script_f(line["spread"])
            fav = ht if line["spread"] < 0 else at
            facts["spread"] = f"{fav} -{abs(line['spread']):g}" if line["spread"] else "pick'em"
        if line.get("total") is not None:
            f["total"] = total_f(line["total"])
            facts["total"] = line["total"]
        dv = [float(r["dvp_softness"]) for t in (ht, at) for r in board.get(t, []) if r.get("dvp_softness") not in (None, "")]
        if dv:
            avg = sum(dv) / len(dv)
            f["defense"] = max(0.0, min((30 - avg) / 29, 1.0))
            facts["dvp"] = round(avg, 1)
        n_ev = evs.get(ht, 0) + evs.get(at, 0)
        f["market"] = min(n_ev / 5, 1.0)
        facts["ev_props"] = n_ev
        o = outs.get(ht, []) + outs.get(at, [])
        f["injuries"] = min(len(o) / 4, 1.0)
        facts["out"] = {t: outs.get(t, []) for t in (at, ht)}
        if ht in rs and at in rs:
            pen = sum({"b2b": 1.0, "3in4": 0.5}.get(rs[t], 0.0) for t in (ht, at))
            f["rest"] = 1.0 if pen == 0 else 0.5 if pen <= 1 else 0.25
            facts["rest"] = {t: rs[t] for t in (at, ht)}
        wp = [_wpct(rec[t]) for t in (ht, at)]
        if all(x is not None for x in wp):
            f["stakes"] = 0.5 * (sum(wp) / 2) + 0.5 * (1 - abs(wp[0] - wp[1]))
            facts["records"] = {at: rec[at], ht: rec[ht]}
        parts = {k: round(WEIGHTS[k] * f.get(k, 0.5), 1) for k in WEIGHTS}
        score = round(sum(parts.values()), 1)
        s, t = f.get("script"), f.get("total")
        lean = ("OVERS" if s is not None and t is not None and s >= 0.5 and t >= 0.5 else
                "UNDERS" if s is not None and t is not None and s < 0.5 and t < 0.5 else "MIXED")
        res.append({"game": e.get("shortName"), "tip": e.get("date"), "status": (e.get("status") or {}).get("type", {}).get("shortDetail", ""),
                    "score": score, "tier": "A" if score >= 75 else "B" if score >= 60 else "C" if score >= 45 else "D",
                    "lean": lean, "parts": parts, "fracs": {k: round(v, 2) for k, v in f.items()},
                    "missing": [k for k in WEIGHTS if k not in f], "facts": facts})
    return sorted(res, key=lambda x: -x["score"])


def note_lines(date):
    rows = rank(date)
    lines = ["## Matchups", "", "_Sam Matchup Score (0-100): each game ranked for prop betting from the pregame spread (25), "
             "total (20), DvP (15), +EV props found (15), players out (10), rest (10) and stakes (5). Lean = overs when the game "
             "should be close and high-scoring, unders when neither._", ""]
    if not rows:
        return lines + ["_No games found._", ""]
    lines += ["| # | Game | Score | Lean | Spread | Total | Avg DvP | +EV props | Out | Rest |",
              "| --: | :-- | --: | :-- | :-- | --: | --: | --: | :-- | :-- |"]
    for i, r in enumerate(rows, 1):
        fx = r["facts"]
        out = "; ".join(f"{t}: {', '.join(v)}" for t, v in (fx.get("out") or {}).items() if v) or "–"
        rest = ", ".join(f"{t} {v}" for t, v in (fx.get("rest") or {}).items() if v != "rested") or "all rested"
        lines.append(f"| {i} | {r['game']} | {r['score']:g} ({r['tier']}) | {r['lean']} | {fx.get('spread', '–')} | "
                     f"{fx.get('total', '–')} | {fx.get('dvp', '–')} | {fx.get('ev_props', 0)} | {out} | {rest} |")
    return lines + [""]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).date().isoformat())
    a = ap.parse_args()
    print("\n".join(note_lines(a.date)))


if __name__ == "__main__":
    main()
