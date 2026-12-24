"""Opponent defense by stat (owner, 12/24: option 1, "only if accurate"): how much of a stat the opponent has allowed
over its last N games, against the league average, from the free ESPN box scores already cached for grading
(history/D/boxscore_D.json). Only games before the slate count, so old props can be re-scored without lookahead.

Sam part 'oppdef' starts at weight 0 (config.SAM_WEIGHTS): it is in the nightly fit but adds nothing to a score until
its 95% interval excludes zero on 3 nightly fits in a row (gate.py), like every other part.
  fraction for an over: ratio 0.90 or lower = 0 · 1.00 = .5 · 1.10 or higher = 1; an under is the reverse.
"""
from __future__ import annotations

import glob
import json
import os

LAST_N = 10            # opponent's last N games
MIN_GAMES = 5          # fewer = missing (neutral)
LEAGUE_DAYS = 30       # league average over the last 30 days of cached games
SPAN = 0.10            # ratio 1 +/- SPAN maps to 0..1
STATS = ("PTS", "REB", "AST", "3PM")
COMBOS = {"PTS": ("PTS",), "REB": ("REB",), "AST": ("AST",), "3PM": ("3PM",), "P+A": ("PTS", "AST"),
          "P+R": ("PTS", "REB"), "R+A": ("REB", "AST"), "PRA": ("PTS", "REB", "AST")}

_GAMES: dict = {}


def _team(c):
    from nbaprops.sources import gamectx as G
    return G.team(c)


def games(here=None) -> list[dict]:
    """[{date, team, allowed: {stat: total}}] per team-game from every cached box score (cached per file set)."""
    from nbaprops.rules import ledger as L
    files = sorted(glob.glob(os.path.join(here or L.HERE, "history", "*", "boxscore_*.json")))
    key = tuple((f, os.path.getmtime(f)) for f in files)
    if _GAMES.get("key") == key:
        return _GAMES["rows"]
    rows = []
    for f in files:
        date = os.path.basename(f)[len("boxscore_"):-len(".json")]
        try:
            d = json.load(open(f))
        except (OSError, ValueError):
            continue
        unfinished = set(d.get("unfinished") or [])
        per = {}                                         # (game, scoring team) -> totals
        for p in (d.get("players") or {}).values():
            g = p.get("game")
            if not g or g in unfinished or not p.get("played"):
                continue
            t = per.setdefault((g, _team(p.get("team"))), {s: 0 for s in STATS})
            for s in STATS:
                t[s] += p.get(s) or 0
        for g in d.get("games") or {}:
            if g in unfinished:
                continue
            a, _, b = g.partition("-")
            a, b = _team(a), _team(b)
            for tm, op in ((a, b), (b, a)):
                if (g, op) in per and (g, tm) in per:     # both sides scored: tm allowed what op scored
                    rows.append({"date": date, "team": tm, "allowed": per[(g, op)]})
    _GAMES.update(key=key, rows=rows)
    return rows


def ratios(date, team, here=None) -> dict | None:
    """{stat: opponent allowed (last LAST_N games before date) / league average per team-game}; None if too few games."""
    import datetime as dt
    team = _team(team)
    rows = [r for r in games(here) if r["date"] < date]
    mine = sorted((r for r in rows if r["team"] == team), key=lambda r: r["date"])[-LAST_N:]
    if len(mine) < MIN_GAMES:
        return None
    since = (dt.date.fromisoformat(date) - dt.timedelta(days=LEAGUE_DAYS)).isoformat()
    lg = [r for r in rows if r["date"] >= since]
    if not lg:
        return None
    out = {}
    for s in STATS:
        league = sum(r["allowed"][s] for r in lg) / len(lg)
        out[s] = (sum(r["allowed"][s] for r in mine) / len(mine)) / league if league else None
    return out


def ratio(date, opp, market, here=None) -> float | None:
    rs = ratios(date, opp, here)
    parts = COMBOS.get(market)
    if not rs or not parts or any(rs.get(s) is None for s in parts):
        return None
    if len(parts) == 1:
        return rs[parts[0]]
    lg = _league(date, here)                              # combos: weight each stat by its league size
    tot = sum(lg[s] for s in parts)
    return sum(rs[s] * lg[s] for s in parts) / tot if tot else None


def _league(date, here=None) -> dict:
    import datetime as dt
    since = (dt.date.fromisoformat(date) - dt.timedelta(days=LEAGUE_DAYS)).isoformat()
    lg = [r for r in games(here) if since <= r["date"] < date]
    return {s: (sum(r["allowed"][s] for r in lg) / len(lg) if lg else 0.0) for s in STATS}


def part(side, r) -> float:
    x = max(0.0, min(0.5 + (r - 1.0) / (2 * SPAN), 1.0))
    return x if side == "over" else 1 - x
