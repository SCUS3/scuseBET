"""Monthly recap (owner, 2026-12-01: "do a monthly recap every month"). Runs on the 1st (nightly job) for the month that
just ended: every record's month (same counting as the Record tab), Tonight's bets best and worst, the live records by
algorithm, your placed bets, how the Sam weights moved, and the month's learn notes. Written to
history/monthly/recap_YYYY-MM.md (the site and dashboard link it).

    python3 -m nbaprops.rules.monthly [--month YYYY-MM]   # default: last month
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import os
from zoneinfo import ZoneInfo

from nbaprops.rules import ledger as L

ET = ZoneInfo("America/New_York")


def bounds(month):
    y, m = map(int, month.split("-"))
    last = calendar.monthrange(y, m)[1]
    first, end = dt.date(y, m, 1), dt.date(y, m, last)
    return first.isoformat(), end.isoformat(), (end + dt.timedelta(days=1)).isoformat()


def path(month):
    return os.path.join(L.HERE, "history", "monthly", f"recap_{month}.md")


def _u(x):
    return "–" if x is None else f"{x:+.2f}u"


def _wlp(s):
    return f"{s.get('w', 0)}-{s.get('l', 0)}-{s.get('p', 0)}"


def build(month) -> str:
    from nbaprops.output.note import md_table
    from nbaprops.rules import livepastes as LP
    from nbaprops.rules import tonight as T
    lo, hi, nxt = bounds(month)
    name = dt.date.fromisoformat(lo).strftime("%B %Y")
    lines = [f"# ScuseBET · {name} recap", "",
             f"Every record for slates {lo} to {hi} (rules v2), graded from final box scores. Only plays logged before tip count, "
             "each prop once per record; flat = 1u per play, ¼K = the record's quarter-Kelly stakes. Paper records are research, "
             "never bet; Tonight's bets is the list that's bet.", ""]
    pairs = L.record_pairs(nxt)
    body, slates = [], set()
    for label, pr in pairs:
        s = L.summarize(pr, lo, hi)
        if not s["n"]:
            continue
        slates |= {r["date"] for r, _ in pr if lo <= r["date"] <= hi}
        g = s.get("w", 0) + s.get("l", 0)
        body.append([label, _wlp(s), "–" if not g else f"{100 * s['w'] / g:.1f}%", _u(s.get("units")),
                     "–" if (label.startswith(("Live", "2 of 3", "Steam")) or s.get("kelly_units") is None) else _u(s.get("kelly_units")),
                     "–" if s.get("clv") is None else f"{s['clv']:+.2f}"])
    lines += [f"## Records ({len(slates)} slates)", ""]
    lines += md_table([("Record", "l"), ("W-L-P", "r"), ("Hit", "r"), ("Flat", "r"), ("¼K", "r"), ("CLV", "r")], body) + [""]

    tb = [r for r in T.record_rows("v2")[0] if lo <= r["date"] <= hi and not r.get("tn_held")]
    if tb:
        tb.sort(key=lambda r: -(L._num(r.get("profit_kelly")) or 0))
        def row(r):
            return [r["date"][5:], r["player"], r["market"], ("o" if r["side"] == "over" else "u") + f"{float(r['line']):g}",
                    f"{float(r['odds']):+g}" if r.get("odds") not in (None, "") else "", r.get("result", ""),
                    f"{L._num(r.get('kelly_u')) or 0:.2f}u", _u(L._num(r.get("profit_kelly"))), "live" if r.get("tn_case") == "live" else "pregame"]
        cols = [("Date", "l"), ("Player", "l"), ("Mkt", "l"), ("Prop", "l"), ("FD", "r"), ("Res", "c"), ("Stake", "r"),
                ("¼K result", "r"), ("Type", "l")]
        lines += ["## Tonight's bets: best and worst", ""] + md_table(cols, [row(r) for r in tb[:5]]) + [""]
        lines += md_table(cols, [row(r) for r in tb[-5:][::-1]]) + [""]
        live = [r for r in tb if r.get("tn_case") == "live"]
        pre = [r for r in tb if r.get("tn_case") != "live"]
        for lab, sub in (("Live bets", live), ("Pregame bets", pre)):
            if sub:
                w = sum(r["result"] == "W" for r in sub)
                l_ = sum(r["result"] == "L" for r in sub)
                lines += [f"- **{lab}:** {w}-{l_}, ¼K {_u(sum(L._num(r.get('profit_kelly')) or 0 for r in sub))}"]
        lines += [""]

    rows = LP.algo_rows()
    lb = []
    for k, label in LP.LIVE_ALGOS:
        sub = [r for r in rows.get(k, []) if lo <= r["date"] <= hi and r.get("result") in ("W", "L", "P")]
        if sub:
            lb.append([label, f"{sum(r['result'] == 'W' for r in sub)}-{sum(r['result'] == 'L' for r in sub)}-"
                       f"{sum(r['result'] == 'P' for r in sub)}", _u(sum(L._num(r.get('profit_u')) or 0 for r in sub)), str(len(sub))])
    if lb:
        lines += ["## Live pastes, by algorithm (flat 1u)", ""] + md_table(
            [("Algorithm", "l"), ("W-L-P", "r"), ("Flat", "r"), ("Props", "r")], lb) + [""]

    placed = [r for r in L._read(L.PLACED) if lo <= r["date"] <= hi]
    if placed:
        g = [r for r in placed if r.get("result") in ("W", "L", "P")]
        lines += ["## Your placed bets", "",
                  f"{len(placed)} bets, {sum(r['result'] == 'W' for r in g)}-{sum(r['result'] == 'L' for r in g)}, "
                  f"{_u(sum(L._num(r.get('profit_u')) or 0 for r in g))} at your stakes.", ""]

    try:
        hist = json.load(open(os.path.join(L.HERE, "sam_weights_history.json")))
        hist = hist if isinstance(hist, list) else hist.get("history", [])
        inm = [h for h in hist if lo <= str(h.get("date", ""))[:10] <= hi]
        if inm:
            a, b = inm[0].get("weights", {}), inm[-1].get("weights", {})
            ch = [[k, f"{a.get(k, 0):g}", f"{b.get(k, 0):g}", f"{(b.get(k, 0) - a.get(k, 0)):+.1f}"] for k in b]
            lines += ["## Sam score weights this month", ""] + md_table(
                [("Part", "l"), ("Start", "r"), ("End", "r"), ("Change", "r")], ch) + [""]
    except (OSError, ValueError, AttributeError):
        pass
    try:
        from nbaprops.rules import learns as LR
        notes = [(d, n) for d, ns in sorted(LR.notes().items()) if lo <= d <= hi for n in ns]
        if notes:
            lines += ["## What changed (learn notes)", ""] + [f"- **{d[5:]}:** {n}" for d, n in notes] + [""]
    except Exception:  # noqa: BLE001
        pass
    lines += ["_Personal test project for entertainment; simulations, not betting recommendations._", ""]
    return "\n".join(lines)


def write(month) -> str:
    p = path(month)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(build(month))
    return p


def main():
    ap = argparse.ArgumentParser()
    first = dt.datetime.now(ET).date().replace(day=1)
    ap.add_argument("--month", default=(first - dt.timedelta(days=1)).strftime("%Y-%m"))
    print(write(ap.parse_args().month))


if __name__ == "__main__":
    main()
