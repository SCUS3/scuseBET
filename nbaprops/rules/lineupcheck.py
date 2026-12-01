"""6:30 PM lineup re-check (owner, 2026-11-30): read RotoWire's public lineups page again (free) and flag every prop on
Tonight's bets whose player, or a teammate, changed status since the board's own RotoWire snapshot.

  - the player is now Out / Doubtful / Questionable (and wasn't before)  -> "player now <status>"
  - a teammate is newly Out                                               -> "teammate out: <names>" (more minutes/usage:
    good for overs, bad for unders; the bet stays, the flag says why to look)
Results go to history/<date>/lineup_check.json (the note shows them under Tonight's bets) and to the log.
A fresh snapshot is saved too, so the board's lineup context (starter, teammates out) is current for later rebuilds.

    python3 -m nbaprops.rules.lineupcheck [--date YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from zoneinfo import ZoneInfo

from nbaprops.rules import ledger as L
from nbaprops.sources.rotowire import norm

ET = ZoneInfo("America/New_York")
BAD = {"out": "Out", "doubt": "Doubtful", "doubtful": "Doubtful", "ques": "Questionable", "questionable": "Questionable",
       "gtd": "Game-time decision", "dtd": "Day-to-day"}


def _status(p):
    s = (p.get("status") or "").strip().lower()
    return BAD.get(s, "")


def path(date):
    return os.path.join(L.HERE, "history", date, "lineup_check.json")


def check(date, now_rw=None, before_rw=None, bets=None) -> list[dict]:
    """[{player, market, side, line, flags: [...]}] for Tonight's bets props with a lineup change."""
    from nbaprops.sources import rotowire as RW
    from nbaprops.rules import tonight as T
    now_rw = RW.fetch() if now_rw is None else now_rw
    if not now_rw:
        return []
    before_rw = L.load_rotowire(date) if before_rw is None else before_rw
    before = {norm(p["name"]): p for p in (before_rw or [])}
    now = {norm(p["name"]): p for p in now_rw}
    team_of = {k: p.get("team") for k, p in now.items()}
    newly_out = {}
    for k, p in now.items():
        if _status(p) == "Out" and _status(before.get(k, {})) != "Out":
            newly_out.setdefault(p.get("team"), []).append(p["name"])
    bets = T.build(date) if bets is None else bets
    out = []
    for x in bets:
        if (x.get("stake") or 0) <= 0:
            continue
        k = norm(x["player"])
        flags = []
        s_now, s_before = _status(now.get(k, {})), _status(before.get(k, {}))
        if s_now in ("Out", "Doubtful"):
            flags.append(f"player {s_now}" + ("" if s_now == s_before else " (new)"))   # always, change or not
        elif s_now and s_now != s_before:
            flags.append(f"player now {s_now}")
        mates = [n for n in newly_out.get(team_of.get(k) or x.get("team"), []) if norm(n) != k]
        if mates:
            flags.append("teammate out: " + ", ".join(mates) + (" (more usage: helps an over)" if x["side"] == "over"
                                                                  else " (more usage: hurts an under)"))
        if flags:
            out.append({"player": x["player"], "market": x["market"], "side": x["side"], "line": x["line"], "flags": flags})
    return out


def run(date) -> list[dict]:
    from nbaprops.sources import rotowire as RW
    now_rw = RW.fetch()
    if not now_rw:
        print("RotoWire lineups: unavailable; no re-check")
        return []
    res = check(date, now_rw=now_rw)
    L.save_rotowire(now_rw, date, L.utc_now())             # the board's lineup context is now current
    os.makedirs(os.path.dirname(path(date)), exist_ok=True)
    json.dump({"at": dt.datetime.now(ET).strftime("%-I:%M %p ET"), "flags": res}, open(path(date), "w"), indent=1)
    print(f"Lineup re-check ({len(now_rw)} RotoWire players): " + ("no changes for Tonight's bets" if not res else
          "; ".join(f"{r['player']} {r['market']} {r['side'][0]}{r['line']:g}: {', '.join(r['flags'])}" for r in res)))
    return res


def load(date):
    try:
        return json.load(open(path(date)))
    except (OSError, ValueError):
        return None


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    run(ap.parse_args().date)
