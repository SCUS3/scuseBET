"""Game context for the Sam score (owner, 12/04): pregame spread and total, rest, and minutes security -- all from ESPN's
free public endpoints, cached under history/.

    lines(date)            {team: {"spread": team spread (negative = favored), "total": over/under}}
                           scoreboard odds for games not yet final; each final game's summary 'pickcenter' (closing line)
    rest(date)             {team: "b2b" | "3in4" | "rested"} from the scoreboards of the 3 days before
    minutes(player, date)  (avg MIN last 5, avg MIN games 6-15, avg PF last 10) from games before `date`
                           (the day's espn_form cache, else history/espn_minutes.json, filled by backfill_minutes)

    python3 -m nbaprops.sources.gamectx --backfill      # lines + rest for every ledger date, minutes for every graded player
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time

from nbaprops.sources import espn as BX

# BettingPros / page codes -> ESPN abbreviations
ALIAS = {"GSW": "GS", "PHO": "PHX", "NYK": "NY", "SAS": "SA", "NOP": "NO", "WAS": "WSH", "UTA": "UTAH", "UTH": "UTAH",
         "BRK": "BKN", "NOR": "NO", "SAN": "SA", "GOS": "GS", "NWY": "NY"}
PAUSE = 0.2
_MEM: dict = {}


def team(code):
    c = (code or "").upper().strip()
    return ALIAS.get(c, c)


def _here():
    from nbaprops.rules import ledger as L
    return L.HERE


def _dir(date):
    d = os.path.join(_here(), "history", date)
    os.makedirs(d, exist_ok=True)
    return d


def _today():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).date().isoformat()


def _scoreboard(date):
    return BX._get(f"{BX.ESPN}/scoreboard?dates={date.replace('-', '')}&limit=100")


def lines(date, refresh_min=60, fetch=True):
    """{team: {spread, total}} for the date's games (cached; today's refreshed after refresh_min minutes)."""
    p = os.path.join(_dir(date), f"game_lines_{date}.json")
    if p in _MEM:
        return _MEM[p]
    try:
        j = json.load(open(p))
        fresh = date < _today() or (time.time() - os.path.getmtime(p)) < 60 * refresh_min
        if j.get("complete") and fresh or not fetch:
            _MEM[p] = j.get("teams") or {}
            return _MEM[p]
    except (OSError, ValueError):
        if not fetch:
            return {}
    out, complete = {}, True
    try:
        sb = _scoreboard(date)
    except Exception:  # noqa: BLE001
        return {}
    for e in sb.get("events", []):
        comp = (e.get("competitions") or [{}])[0]
        cs = comp.get("competitors", [])
        ab = {c.get("homeAway"): c["team"]["abbreviation"] for c in cs}
        ids = {str(c["team"].get("id")): c["team"]["abbreviation"] for c in cs}
        o = (comp.get("odds") or [None])[0]
        if not o:
            try:
                o = (BX._get(f"{BX.ESPN}/summary?event={e['id']}").get("pickcenter") or [None])[0]
                time.sleep(PAUSE)
            except Exception:  # noqa: BLE001
                o = None
        if not o or o.get("spread") is None:
            complete = False
            continue
        # 'spread' is the home team's line on ESPN (negative = home favored)
        home_sp = float(o["spread"])
        hto = o.get("homeTeamOdds") or {}
        if hto.get("favorite") is True and home_sp > 0:
            home_sp = -home_sp
        if hto.get("favorite") is False and home_sp < 0:
            home_sp = -home_sp
        tot = o.get("overUnder")
        h, a = ab.get("home"), ab.get("away")
        if h and a:
            out[h] = {"spread": home_sp, "total": tot, "opp": a}
            out[a] = {"spread": -home_sp, "total": tot, "opp": h}
        _ = ids
    json.dump({"teams": out, "complete": complete, "at": dt.datetime.now(dt.timezone.utc).isoformat()}, open(p, "w"))
    _MEM[p] = out
    return out


def _played(date, fetch=True):
    """Teams with a game on `date` (cached for past dates)."""
    p = os.path.join(_dir(date), f"teams_played_{date}.json")
    try:
        return set(json.load(open(p)))
    except (OSError, ValueError):
        if not fetch:
            return None
    try:
        sb = _scoreboard(date)
    except Exception:  # noqa: BLE001
        return None
    s = sorted({c["team"]["abbreviation"] for e in sb.get("events", []) for c in (e.get("competitions") or [{}])[0].get("competitors", [])})
    if date < _today():
        json.dump(s, open(p, "w"))
    return set(s)


def rest(date, fetch=True):
    """{team: 'b2b' | '3in4' | 'rested'} for teams playing on `date`."""
    k = ("rest", date)
    if k in _MEM:
        return _MEM[k]
    d0 = dt.date.fromisoformat(date)
    today = _played(date, fetch)
    prev = [_played((d0 - dt.timedelta(days=i)).isoformat(), fetch) for i in (1, 2, 3)]
    if today is None or any(x is None for x in prev):
        return {}
    out = {}
    for t in today:
        n = sum(t in x for x in prev)
        out[t] = "b2b" if t in prev[0] else "3in4" if n >= 2 else "rested"
    _MEM[k] = out
    return out


def _min_store():
    return os.path.join(_here(), "history", "espn_minutes.json")


def _load_store():
    if "store" not in _MEM:
        try:
            _MEM["store"] = json.load(open(_min_store()))
        except (OSError, ValueError):
            _MEM["store"] = {}
    return _MEM["store"]


def minutes(player, date):
    """(avg MIN last 5, avg MIN games 6-15, avg PF last 10) before `date`, or None."""
    k = BX.norm(player)
    games = None
    try:
        day = json.load(open(os.path.join(_here(), "history", date, f"espn_form_{date}.json"))).get(k)
        if day and "MIN" in day[0]:
            games = day
    except (OSError, ValueError):
        pass
    if games is None:
        games = (_load_store().get(k) or {}).get("games")
    if not games:
        return None
    cut = f"{date}T15:00"                              # 10 AM ET on the day: only games already played
    gs = [g for g in games if (g.get("date") or "") < cut and g.get("MIN") is not None]
    if len(gs) < 3:
        return None
    gs = sorted(gs, key=lambda g: g["date"], reverse=True)
    avg = lambda xs: sum(xs) / len(xs) if xs else None  # noqa: E731
    return (avg([g["MIN"] for g in gs[:5]]), avg([g["MIN"] for g in gs[5:15]]), avg([g.get("PF") or 0 for g in gs[:10]]))


def backfill_minutes(players: dict[str, str], log=print):
    """players: {name: team code}. Season game logs (MIN, PF) for each into history/espn_minutes.json."""
    from nbaprops.sources import espn_form as EF
    store = _load_store()
    want = {BX.norm(n): (n, t) for n, t in players.items() if BX.norm(n) not in store}
    ids = {}
    for t in sorted({t for _, t in want.values() if t}):
        try:
            r = BX._get(EF.ROSTER.format(t=team(t).lower()))
            for a in r.get("athletes") or []:
                ids[BX.norm(a.get("displayName", ""))] = a.get("id")
        except Exception:  # noqa: BLE001
            pass
        time.sleep(PAUSE)
    got = 0
    for k in want:
        pid = ids.get(k) or next((v for kk, v in ids.items() if kk.split()[-1:] == k.split()[-1:] and kk[:1] == k[:1]), None)
        if not pid:
            continue
        try:
            store[k] = {"pid": pid, "games": EF._games(pid)}
            got += 1
        except Exception:  # noqa: BLE001
            pass
        time.sleep(PAUSE)
    json.dump(store, open(_min_store(), "w"))
    log(f"ESPN minutes: {got} of {len(want)} players fetched ({len(store)} stored).")
    return store


def backfill(log=print):
    """Lines and rest for every ledger date, and minutes for every graded player."""
    import csv
    from nbaprops.rules import ledger as L
    led = L._read(L.LEDGER)
    dates = sorted({r["date"] for r in led if r.get("date", "") >= "2026-11-01"})
    for d in dates:
        ln = lines(d)
        rs = rest(d)
        log(f"{d}: lines for {len(ln)} teams, rest for {len(rs)} teams")
    players = {}
    for d in dates:
        p = os.path.join(_here(), f"bp_props_{d}.csv")
        if os.path.exists(p):
            for r in csv.DictReader(open(p)):
                players.setdefault(r["player"], r.get("team") or "")
    for r in led:
        players.setdefault(r["player"], r.get("team") or "")
    backfill_minutes(players, log)


if __name__ == "__main__":
    import sys
    if "--backfill" in sys.argv:
        backfill()
