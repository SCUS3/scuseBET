"""Run the primary pregame job once a day, LEAD_MIN minutes before the day's first tip (owner, 2026-11-30: "an hour
before first tip of the day; each day has a different first tip").

launchd runs scripts/firsttip.sh every 15 minutes; this decides whether now is the moment:
  - today's ET slate from ESPN's scoreboard (free); no games = nothing to do;
  - first tip = the earliest scheduled start; run when now >= first tip - LEAD_MIN and today's run hasn't happened
    (a Mac that was asleep through the window runs as soon as it wakes, while any game is still to tip);
  - the run is recorded in history/<date>/primary_run.json so it happens once.

    python3 -m nbaprops.app.firsttip            # decide and run if due
    python3 -m nbaprops.app.firsttip --status   # show today's first tip and the planned start, run nothing
"""
from __future__ import annotations

import argparse
import sys
import datetime as dt
import json
import os
import subprocess
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
LEAD_MIN = 60
SCAN_MIN = 45                           # after the primary run: one free Unabated +EV scan every 45 min until the last tip
EARLIEST = dt.time(10, 0)               # never before 10 AM ET (the cheat sheet fills in during the day)
EARLY = dt.time(12, 0)                  # the early run for the site (owner, 12/01: "12 PM for early bettors")


def last_open_tip(date):
    """Latest start among games still scheduled (aware datetime), or None."""
    from nbaprops.rules import halftime as H
    tips = [dt.datetime.fromisoformat(str(g["tip"]).replace("Z", "+00:00")) for g in H.games(date)
            if g.get("tip") and g.get("status") == "STATUS_SCHEDULED"]
    return max(tips) if tips else None


def scan_due(now=None):
    """-> (run a scan now?, date, reason): only after today's primary run, while a game is still to tip, every SCAN_MIN."""
    now = now or dt.datetime.now(ET)
    date = now.date().isoformat()
    try:
        st = json.load(open(state_path(date)))
    except (OSError, ValueError):
        return False, date, "primary run not done yet"
    if not str(st.get("started", "")).startswith("20"):
        return False, date, "no primary run today"
    last_tip = last_open_tip(date)
    if last_tip is None or now >= last_tip.astimezone(ET):
        return False, date, "no game left to tip"
    prev = max([st["started"]] + st.get("scans", []))
    since = (now - dt.datetime.fromisoformat(prev)).total_seconds() / 60
    if since < SCAN_MIN:
        return False, date, f"next scan in {SCAN_MIN - since:.0f} min"
    return True, date, "scan due"


def first_tip(date):
    """(earliest tip as aware datetime, any game still to start) for an ET date, from ESPN (free)."""
    from nbaprops.rules import halftime as H
    tips, open_ = [], False
    for g in H.games(date):
        t = g.get("tip") or g.get("date")
        if not t:
            continue
        tt = dt.datetime.fromisoformat(str(t).replace("Z", "+00:00"))
        tips.append(tt)
        open_ = open_ or g.get("status") == "STATUS_SCHEDULED"
    return (min(tips) if tips else None), open_


def state_path(date):
    from nbaprops.rules import ledger as L
    return os.path.join(L.HERE, "history", date, "primary_run.json")


def due(now=None):
    """-> (should_run, date, first tip, start time, reason)."""
    now = now or dt.datetime.now(ET)
    date = now.date().isoformat()
    if os.path.exists(state_path(date)):
        return False, date, None, None, "already ran today"
    tip, open_ = first_tip(date)
    if tip is None:
        return False, date, None, None, "no games today"
    start = max(tip.astimezone(ET) - dt.timedelta(minutes=LEAD_MIN), dt.datetime.combine(now.date(), EARLIEST, ET))
    if not open_:
        return False, date, tip, start, "every game has started"
    if now < start:
        return False, date, tip, start, f"waiting until {start:%-I:%M %p} ET"
    return True, date, tip, start, "due"


def early_path(date):
    return state_path(date).replace("primary_run.json", "early_run.json")


def early_due(now=None):
    """-> (run the 12 PM early run now?, date, reason): once a day, from 12 PM ET, only if the day has games and the run
    before first tip is still more than 30 minutes away (on a noon-tip day the primary run covers it)."""
    now = now or dt.datetime.now(ET)
    date = now.date().isoformat()
    if os.path.exists(early_path(date)):
        return False, date, "early run done"
    if now.time() < EARLY:
        return False, date, f"early run at {EARLY:%-I:%M %p} ET"
    tip, open_ = first_tip(date)
    if tip is None or not open_:
        return False, date, "no games to come"
    start = tip.astimezone(ET) - dt.timedelta(minutes=LEAD_MIN)
    if now >= start - dt.timedelta(minutes=30):
        return False, date, "the run before first tip is close; skipped"
    return True, date, "early run due"


def prescan_due(date, now=None):
    """Before the 12 PM early run (and before any primary run): today's slate has games and the early run hasn't run."""
    now = now or dt.datetime.now(ET)
    if date != now.date().isoformat() or now.time() >= EARLY or os.path.exists(early_path(date)) \
            or os.path.exists(state_path(date)):
        return False
    try:
        tip, open_ = first_tip(date)                    # ESPN (free): no games, no scan
        return tip is not None and open_
    except Exception:  # noqa: BLE001
        return False


def main():
    try:
        _main()
    finally:                                            # 12/05: keep the public Tonight page current between runs (free)
        if "--status" in sys.argv:
            return
        try:
            from nbaprops.output import site as _site
            _site.tick()
        except Exception as e:  # noqa: BLE001
            print(f"site tick failed: {e}")


def _main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    er, edate, ewhy = early_due()
    print(f"{edate}: early run: {ewhy}")
    if not er and not a.status and prescan_due(edate):    # owner, 12/05: FanDuel props before noon
        from nbaprops.rules import ledger as L
        subprocess.run(["/bin/bash", os.path.join(L.HERE, "scripts", "pregame.sh"), "prescan"], check=False)
    if er and not a.status:
        os.makedirs(os.path.dirname(early_path(edate)), exist_ok=True)
        json.dump({"started": dt.datetime.now(ET).isoformat()}, open(early_path(edate), "w"))
        from nbaprops.rules import ledger as L
        subprocess.run(["/bin/bash", os.path.join(L.HERE, "scripts", "pregame.sh"), "early"], check=False)
        return
    run, date, tip, start, why = due()
    tip_s = tip.astimezone(ET).strftime("%-I:%M %p ET") if tip else "–"
    start_s = start.strftime("%-I:%M %p ET") if start else "–"
    print(f"{date}: first tip {tip_s}, primary run at {start_s}: {why}")
    if not run and why == "already ran today":
        sr, _, swhy = scan_due()
        print(f"  +EV scan: {swhy}")
        if sr and not a.status:
            st = json.load(open(state_path(date)))
            st.setdefault("scans", []).append(dt.datetime.now(ET).isoformat())
            json.dump(st, open(state_path(date), "w"))
            from nbaprops.rules import ledger as L
            subprocess.run(["/bin/bash", os.path.join(L.HERE, "scripts", "pregame.sh"), "scan"], check=False)
        return
    if a.status or not run:
        return
    os.makedirs(os.path.dirname(state_path(date)), exist_ok=True)
    json.dump({"started": dt.datetime.now(ET).isoformat(), "first_tip": tip_s}, open(state_path(date), "w"))
    from nbaprops.rules import ledger as L
    subprocess.run(["/bin/bash", os.path.join(L.HERE, "scripts", "pregame.sh"), "primary"], check=False)


if __name__ == "__main__":
    main()
