"""Sam Matchup Score (owner, 12/04; FiveThirtyEight-style quality and importance added the same night): ranks each of the night's games for player-prop betting, 0-100.

Parts (each 0-1 x its weight; missing data = neutral .5):
  total     pregame over/under: 210 or lower = 0 up to 240+ = 1 (points and possessions to go around)
  defense   average DvP of the game's props (1 softest .. 30 toughest): soft defenses on both sides score high
  market    +EV props found in this game today (Unabated, CNO pastes, alt ladder): 5+ = full
  injuries  players ruled out on either side (RotoWire): 4+ = full (minutes and shots to redistribute)
  rest      both rested = 1 · one team on a back-to-back = .5 · both = .25 (3 in 4 nights counts half a back-to-back)
  quality   FiveThirtyEight-style: harmonic mean of both teams' strength (point differential per game, -12 .. +12 -> 0 .. 1)
  importance  standings leverage (6th / 10th seed lines, weighted up as the season goes on) plus play-in race, playoff
            preview, even records and rivalry bonuses; halved for a mismatch (the favorite may rest starters) or a tank bowl
  script is now 'competitiveness': 1 - |2 x win probability - 1|, win probability from the spread (normal, SD 12)
Lean: competitiveness, total, DvP and rest each vote (.5 or more = overs). OVERS when at least 3 vote overs and at most
one doesn't; UNDERS when at most one votes overs; else MIXED.

    python3 -m nbaprops.rules.matchups [--date YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import json
import os

WEIGHTS = {"script": 20, "total": 15, "defense": 15, "market": 15, "injuries": 10, "quality": 10, "importance": 10, "rest": 5}
LABELS = {"script": "Competitiveness", "total": "Game total", "defense": "Defense (DvP)", "market": "+EV props",
          "injuries": "Injuries", "quality": "Game quality", "importance": "Importance", "rest": "Rest"}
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


def win_prob(spread):
    """Win probability for the team with this spread (negative = favored): normal, SD 12 points."""
    import math
    return 0.5 * (1 + math.erf(-spread / (12 * math.sqrt(2))))


def script_f(spread):
    """Competitiveness (538): 1 at 50/50, 0 at certain; a 12-point spread is about .37."""
    return round(1 - abs(2 * win_prob(spread) - 1), 3)


def standings(date):
    """{team: {w, l, diff, seed, conf}} from ESPN (cached per date)."""
    from nbaprops.rules import ledger as L
    from nbaprops.sources import espn as BX
    p = os.path.join(L.HERE, "history", date, f"standings_{date}.json")
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        pass
    try:
        j = BX._get("https://site.api.espn.com/apis/v2/sports/basketball/nba/standings")
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for c in j.get("children", []):
        for e in c["standings"]["entries"]:
            st = {s["name"]: s.get("value") for s in e["stats"]}
            out[e["team"]["abbreviation"]] = {"w": int(st.get("wins") or 0), "l": int(st.get("losses") or 0),
                                              "diff": float(st.get("differential") or 0), "seed": int(st.get("playoffSeed") or 0),
                                              "conf": c.get("abbreviation") or c.get("name")}
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(out, open(p, "w"))
    return out


DIVISIONS = {"Atlantic": {"BOS", "BKN", "NY", "PHI", "TOR"}, "Central": {"CHI", "CLE", "DET", "IND", "MIL"},
             "Southeast": {"ATL", "CHA", "MIA", "ORL", "WSH"}, "Northwest": {"DEN", "MIN", "OKC", "POR", "UTAH"},
             "Pacific": {"GS", "LAC", "LAL", "PHX", "SAC"}, "Southwest": {"DAL", "HOU", "MEM", "NO", "SA"}}
RIVALS = {frozenset(x) for x in (("BOS", "LAL"), ("BOS", "NY"), ("BOS", "PHI"), ("BOS", "MIA"), ("NY", "BKN"), ("NY", "MIA"),
                                  ("LAL", "LAC"), ("LAL", "GS"), ("LAL", "PHX"), ("LAL", "DEN"), ("GS", "CLE"), ("CHI", "DET"),
                                  ("DAL", "SA"), ("HOU", "SA"), ("DAL", "HOU"), ("OKC", "DEN"), ("IND", "NY"), ("PHI", "BKN"))}


def game_importance(st, ht, at):
    """Importance (0-1) plus flags (owner, 12/04): standings leverage (6th / 10th seed lines), then
      + play-in race: both teams within 3 games of the 10th seed line, same conference
      + playoff preview: both top-8 in the same conference (or both top-3 overall in different conferences)
      + similar records: both .450+ and within .100 of each other
      + rivalry: same division, or a named rivalry
      x mismatch: a top team (.600+) vs. a bad one (.350 or lower, .250+ apart): halved, and the favorite may rest starters
      x tank bowl: both under .350: halved"""
    a, b = st.get(ht), st.get(at)
    if not a or not b:
        return None, []
    lev = [importance_f(st, t) for t in (ht, at)]
    base = max(lev) * 0.7 + min(lev) * 0.3
    pct = lambda x: x["w"] / max(x["w"] + x["l"], 1)   # noqa: E731
    pa, pb = pct(a), pct(b)
    flags, bonus = [], 0.0
    same_conf = a["conf"] == b["conf"]
    conf = sorted([x for x in st.values() if x["conf"] == a["conf"]], key=lambda x: x["seed"] or 99)
    if same_conf and len(conf) >= 10:
        tenth = conf[9]
        gb = lambda x: abs(((tenth["w"] - x["w"]) + (x["l"] - tenth["l"])) / 2)   # noqa: E731
        if gb(a) <= 3 and gb(b) <= 3:
            bonus += 0.2
            flags.append("Play-in race")
    if (same_conf and a["seed"] and b["seed"] and a["seed"] <= 8 and b["seed"] <= 8) or \
            (not same_conf and a["seed"] and b["seed"] and a["seed"] <= 3 and b["seed"] <= 3):
        bonus += 0.2
        flags.append("Playoff preview" if same_conf else "Finals preview")
    if pa >= 0.45 and pb >= 0.45 and abs(pa - pb) <= 0.10:
        bonus += 0.15
        flags.append("Even records")
    div = any(ht in d and at in d for d in DIVISIONS.values())
    if frozenset((ht, at)) in RIVALS or div:
        bonus += 0.15 if frozenset((ht, at)) in RIVALS else 0.1
        flags.append("Rivalry" if frozenset((ht, at)) in RIVALS else "Division game")
    rival = 0.0
    if flags and flags[-1] in ("Rivalry", "Division game"):
        rival = 0.15 if flags[-1] == "Rivalry" else 0.1
        bonus -= rival
    imp = min(rival + season_weight(st) * min(base + bonus, 1.0), 1.0)   # rivalry counts all season; standings ramp up
    hi, lo = (ht, at) if pa >= pb else (at, ht)
    if max(pa, pb) >= 0.6 and min(pa, pb) <= 0.35 and abs(pa - pb) >= 0.25:
        imp *= 0.5
        flags.append(f"Mismatch: {hi} may rest starters late (unders / bench overs for {hi})")
    elif pa < 0.35 and pb < 0.35:
        imp *= 0.5
        flags.append("Tank bowl")
    return round(imp, 3), flags


def quality_f(d1, d2):
    """538 game quality: each team's point differential per game mapped from [-15, +15] onto [1, 100] FIRST (strictly
    positive, so a +6 vs. -6 game can't divide by zero), then the harmonic mean, scaled back to 0-1."""
    a, b = (1 + 99 * max(0.0, min((d + 15) / 30, 1.0)) for d in (d1, d2))
    return round(2 * a * b / (a + b) / 100, 3)


def importance_f(st, t):
    """Standings leverage for one team: within 6 games of its conference's 6th or 10th seed line = up to 1, weighted
    by how far into the season (0.4 at the start, 1.0 at 82 games)."""
    me = st.get(t)
    if not me:
        return None
    conf = sorted([x for x in st.values() if x["conf"] == me["conf"]], key=lambda x: x["seed"] or 99)
    gb = lambda o: ((o["w"] - me["w"]) + (me["l"] - o["l"])) / 2      # noqa: E731  games behind team o
    lines = [conf[k - 1] for k in (6, 7, 10, 11) if len(conf) >= k]
    prox = max([max(0.0, 1 - abs(gb(o)) / 6) for o in lines] or [0.0])
    return round(prox, 3)


def season_weight(st):
    """Standings-based importance ramps with the season: ~0.15 in November, ~0.3 by mid-December, 1.0 from ~70 games
    (seed gaps early in the year are noise)."""
    played = [x["w"] + x["l"] for x in st.values()] or [0]
    return round(max(0.15, min(sum(played) / len(played) / 70, 1.0)), 3)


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
    try:
        stn = standings(date)
    except Exception:  # noqa: BLE001
        stn = {}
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
            facts["competitive"] = round(100 * f["script"])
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
        facts["records"] = {at: rec[at], ht: rec[ht]}
        if line.get("spread") is not None:
            facts["win_prob"] = {at: round(100 * win_prob(-line["spread"])), ht: round(100 * win_prob(line["spread"]))}
        if ht in stn and at in stn:
            f["quality"] = quality_f(stn[ht]["diff"], stn[at]["diff"])
            facts["quality"] = round(100 * f["quality"])
            imp, flags = game_importance(stn, ht, at)
            if imp is not None:
                f["importance"] = imp
                facts["importance"] = round(100 * imp)
                facts["flags"] = flags
        parts = {k: round(WEIGHTS[k] * f.get(k, 0.5), 1) for k in WEIGHTS}
        score = round(sum(parts.values()), 1)
        votes = [v for v in (f.get("script"), f.get("total"), f.get("defense"), f.get("rest")) if v is not None]
        up = sum(v >= 0.5 for v in votes)                  # lean: competitiveness, total, DvP and rest each vote
        lean = "OVERS" if votes and up >= len(votes) - 1 and up >= 3 else "UNDERS" if votes and up <= 1 else "MIXED"
        res.append({"game": e.get("shortName"), "tip": e.get("date"), "status": (e.get("status") or {}).get("type", {}).get("shortDetail", ""),
                    "score": score, "tier": "A" if score >= 75 else "B" if score >= 60 else "C" if score >= 45 else "D",
                    "lean": lean, "parts": parts, "fracs": {k: round(v, 2) for k, v in f.items()},
                    "missing": [k for k in WEIGHTS if k not in f], "facts": facts})
    return sorted(res, key=lambda x: -x["score"])


def note_lines(date):
    rows = rank(date)
    lines = ["## Matchups", "", "_Sam Matchup Score (0-100): each game ranked for prop betting from competitiveness (20: win "
             "probability from the spread), total (15), DvP (15), +EV props found (15), players out (10), game quality (10: both "
             "teams' point differential), importance (10: play-in race, playoff preview, even records, rivalry; halved for a "
             "mismatch or tank bowl) and rest (5). Lean: competitiveness, total, DvP and rest each vote; "
             "OVERS when 3+ point to overs and at most one doesn't, UNDERS when at most one does, else MIXED._", ""]
    if not rows:
        return lines + ["_No games found._", ""]
    lines += ["| # | Game | Score | Lean | Spread (win %) | Total | Quality | Importance | Avg DvP | +EV props | Out | Rest |",
              "| --: | :-- | --: | :-- | :-- | --: | --: | --: | --: | --: | :-- | :-- |"]
    for i, r in enumerate(rows, 1):
        fx = r["facts"]
        out = "; ".join(f"{t}: {', '.join(v)}" for t, v in (fx.get("out") or {}).items() if v) or "–"
        rest = ", ".join(f"{t} {v}" for t, v in (fx.get("rest") or {}).items() if v != "rested") or "all rested"
        wp = " / ".join(f"{t} {v}%" for t, v in (fx.get("win_prob") or {}).items())
        fl = f" ({'; '.join(fx['flags'])})" if fx.get("flags") else ""
        lines.append(f"| {i} | {r['game']}{fl} | {r['score']:g} ({r['tier']}) | {r['lean']} | {fx.get('spread', '–')} ({wp or '–'}) | "
                     f"{fx.get('total', '–')} | {fx.get('quality', '–')} | {fx.get('importance', '–')} | {fx.get('dvp', '–')} | "
                     f"{fx.get('ev_props', 0)} | {out} | {rest} |")
    return lines + [""]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).date().isoformat())
    a = ap.parse_args()
    print("\n".join(note_lines(a.date)))


if __name__ == "__main__":
    main()
