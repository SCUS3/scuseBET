"""Sam Matchup Score (owner, 12/04; FiveThirtyEight-style quality and importance added the same night): ranks each of the night's games for player-prop betting, 0-100.

Parts (each 0-1 x its weight; missing data = neutral .5):
  total     pregame over/under: 210 or lower = 0 up to 240+ = 1 (points and possessions to go around)
  defense   average DvP of the game's props (1 softest .. 30 toughest): soft defenses on both sides score high
  market    +EV props found in this game today (Unabated, CNO pastes, alt ladder): 5+ = full
  injuries  prop opportunity, not team strength: minutes freed for teammates who have props tonight = each ruled-out
            player's last-5 average (only if he played in the last 10 days; long absences are already absorbed), summed over
            both teams with board props; 60 freed minutes = full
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

WEIGHTS = {"script": 20, "total": 20, "defense": 15, "market": 15, "injuries": 10, "quality": 10, "importance": 5, "rest": 5}
DISPLAY_ONLY = True          # owner, 12/04: never feeds the Sam score, the 8u trim or any qualification
EARLY_IMPORTANCE_CAP = 1.0   # importance points through December (owner, 12/04)
FREED_FULL = 60.0            # freed rotation minutes (players out, with props for teammates) for full injury marks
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
    Rivalry / division, mismatch (favorite may rest starters) and tank bowl are flagged for information only (no points)
    until each has a tracked record (owner, 12/04)."""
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
    imp = season_weight(st) * min(base + bonus, 1.0)    # standings parts ramp up with the season
    # owner, 12/04: rivalry, tank bowl and "favorite may rest starters" are shown as info only (no points) until each has
    # a tracked record
    div = any(ht in d and at in d for d in DIVISIONS.values())
    if frozenset((ht, at)) in RIVALS or div:
        flags.append(("Rivalry" if frozenset((ht, at)) in RIVALS else "Division game") + " (info)")
    hi = ht if pa >= pb else at
    if max(pa, pb) >= 0.6 and min(pa, pb) <= 0.35 and abs(pa - pb) >= 0.25:
        flags.append(f"Mismatch: {hi} may rest starters late (info)")
    elif pa < 0.35 and pb < 0.35:
        flags.append("Tank bowl (info)")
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


def freed_minutes(name, date, recent_days=10):
    """Minutes a ruled-out player frees for teammates: his average over the last 5 games, counted only if he played within
    `recent_days` (a long-term absence is already absorbed by the rotation and the props' lines). 0 if unknown."""
    from nbaprops.sources import gamectx as G
    from nbaprops.sources import espn as BX
    games = (G._load_store().get(BX.norm(name)) or {}).get("games") or []
    cut = f"{date}T15:00"
    gs = sorted([g for g in games if (g.get("date") or "") < cut and g.get("MIN")], key=lambda g: g["date"], reverse=True)
    if not gs:
        return 0.0
    last = dt.date.fromisoformat(gs[0]["date"][:10])
    if (dt.date.fromisoformat(date) - last).days > recent_days:
        return 0.0
    return sum(g["MIN"] for g in gs[:5]) / len(gs[:5])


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
    if date >= G._today():                             # minutes for ruled-out players not yet in the store (free ESPN)
        try:
            G.backfill_minutes({n: t for t, ns in outs.items() for n in ns}, log=lambda *a: None)
        except Exception:  # noqa: BLE001
            pass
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
        freed, detail = 0.0, {}
        for t in (ht, at):
            if not board.get(t):                       # no teammate props tonight: nothing to bet on the freed minutes
                continue
            for name in outs.get(t, []):
                m = freed_minutes(name, date)
                if m:
                    freed += m
                    detail.setdefault(t, []).append(f"{name} {m:.0f}")
        f["injuries"] = min(freed / FREED_FULL, 1.0)
        facts["out"] = {t: outs.get(t, []) for t in (at, ht)}
        facts["freed_min"] = round(freed)
        facts["freed"] = detail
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
        if date[5:7] in ("10", "11", "12"):           # owner, 12/04: importance worth at most 1 point through December
            parts["importance"] = min(parts["importance"], EARLY_IMPORTANCE_CAP)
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
    """Matchups section of the note (owner, 12/06: "clean this up and make it more clear"): a short ranking table, who's
    out per game, then how the score works."""
    rows = rank(date)
    lines = ["## Matchups: best games for props tonight", "",
             "_Each game scored 0-100 for prop betting. Display only: it never changes a pick, a stake or a Sam score._", ""]
    if not rows:
        return lines + ["_No games found._", ""]
    lines += ["| # | Game | Score | Lean | Favorite (win %) | Total | Avg DvP | +EV props | Notes |",
              "| --: | :-- | :-- | :-- | :-- | --: | --: | --: | :-- |"]
    for i, r in enumerate(rows, 1):
        fx = r["facts"]
        wp = fx.get("win_prob") or {}
        fav = fx.get("spread", "–")
        team = fav.split()[0] if fav not in ("–", "pick'em") else None
        if team and team in wp:
            fav = f"{fav} ({wp[team]}%)"
        notes = "; ".join(f.replace(" (info)", "") for f in fx.get("flags") or []) or "–"
        lines.append(f"| {i} | **{r['game']}** | {r['score']:.0f} ({r['tier']}) | {r['lean'].title()} | {fav} | "
                     f"{fx.get('total', '–')} | {fx.get('dvp', '–')} | {fx.get('ev_props', 0)} | {notes} |")
    lines += ["", "**Who's out** (minutes freed for teammates with props):", ""]
    for r in rows:
        fx = r["facts"]
        out = " · ".join(f"{t}: {', '.join(v)}" for t, v in (fx.get("out") or {}).items() if v)
        if out:
            lines.append(f"- **{r['game']}** ({fx.get('freed_min', 0):g} min freed): {out}")
    tired = [f"{r['game']}: " + ", ".join(f"{t} {v}" for t, v in (r["facts"].get("rest") or {}).items() if v != "rested")
             for r in rows if any(v != "rested" for v in (r["facts"].get("rest") or {}).values())]
    lines += ["", "**Rest:** " + ("; ".join(tired) if tired else "every team is rested (no back-to-backs)."), "",
              "_How it's scored: closeness of the game (20, from the spread), total (20), DvP (15; avg rank of the defenses, "
              "1 = softest), +EV props found (15), injuries (10), game quality (10, both teams' point differential), "
              "importance (5, capped at 1 through December) and rest (5). Lean: closeness, total, DvP and rest each vote; Overs "
              "when 3+ point to overs and at most 1 against, Unders when at most 1 points to overs, otherwise Mixed. Notes such as Tank bowl or Mismatch are "
              "info only and don't change the score._", ""]
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).date().isoformat())
    a = ap.parse_args()
    print("\n".join(note_lines(a.date)))


if __name__ == "__main__":
    main()
