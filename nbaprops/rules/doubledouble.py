"""Double-double +EV: its own algorithm and record (owner, 12/02).

Source: BettingPros' double-double odds page (nbaprops.sources.bp_doubledouble), Yes/No at ~20 books.
  fair     = median, across books posting BOTH Yes and No (FanDuel and the OPEN/BEST/CONSENSUS columns excluded),
             of each book's multiplicative no-vig Yes probability; needs DD_MIN_BOOKS such books
  pick     = FanDuel's Yes or No with EV >= DD_MIN_EV (and under DD_MAX_EV: bigger is a stale price, not an edge)
  stake    = quarter Kelly on the fair probability, capped at DD_STAKE_CAP
  info     = BP projection (PTS / REB / AST from tonight's board): "agrees" when two of them are 10+ for a Yes, fewer than
             two for a No; a Sam score; display only, not a gate
Logged before tip only; the last scrape before a game's tip decides (a pick that stops qualifying before tip is dropped).
Graded from the ESPN / NBA.com box score: a double-double = 10+ in two of PTS, REB, AST, STL, BLK. DNP = void.
Ledger: history/doubledouble_ledger.csv.

    python3 -m nbaprops.rules.doubledouble [--date D] [--grade D] [--record]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import os
import re
import statistics
from zoneinfo import ZoneInfo

DD_MIN_EV = 0.02
DD_MAX_EV = 0.25
DD_MIN_BOOKS = 3
DD_STAKE_CAP = 1.0
SKIP_COLS = {"", "OPEN", "Best Odds Badge", "BEST ODDS", "CONSENSUS", "FanDuel"}
ET = ZoneInfo("America/New_York")
FIELDS = ["date", "player", "team", "game", "side", "odds", "fair", "ev", "books", "stake", "sam", "proj", "proj_agrees",
          "logged_at", "result", "profit_u", "stat_line"]


def _ledger():
    from nbaprops.rules import ledger as L
    return os.path.join(L.HERE, "history", "doubledouble_ledger.csv")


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


def _am(v):
    if v is None:
        return None
    s = str(v).strip().upper()
    if s == "EVEN":
        return 100.0
    try:
        return float(s.replace("+", ""))
    except ValueError:
        return None


def key(name):
    """(first initial, last name) - the page abbreviates most names ("T. Maxey")."""
    from nbaprops.sources import espn as E
    n = E.norm(name)
    parts = n.split()
    return (parts[0][:1], parts[-1]) if parts else ("", "")


def fair_yes(prices):
    """(median no-vig Yes probability, books used) over two-sided books, FanDuel excluded."""
    from nbaprops.pricing import devig as D
    ps = []
    for book, yn in prices.items():
        if book in SKIP_COLS or not yn:
            continue
        y, n = _am(yn[0]), _am(yn[1])
        if y is None or n is None:
            continue
        ps.append(D.devig_over(y, n))
    return (statistics.median(ps), len(ps)) if ps else (None, 0)


def started(row):
    return bool(re.search(r"\b(LIVE|FINAL|Final|Q[1-4]|OT|Half)\b", row.get("status") or ""))


def _projections(date):
    """{(initial, last, team): {PTS, REB, AST}} from tonight's board (bp_props_D.csv). Keyed by team too: initials
    collide (12/03: Keyonte George UTH vs Kyshawn George WAS)."""
    from nbaprops.rules import ledger as L
    out = {}
    try:
        for r in csv.DictReader(open(os.path.join(L.HERE, f"bp_props_{date}.csv"))):
            if r["market"] in ("PTS", "REB", "AST") and r.get("bp_proj") not in (None, ""):
                out.setdefault(key(r["player"]) + (_team(r.get("team")),), {})[r["market"]] = float(r["bp_proj"])
    except OSError:
        pass
    return out


_TEAM_ALIAS = {"UTH": "UTA", "WSH": "WAS", "GS": "GSW", "NY": "NYK", "SA": "SAS", "NO": "NOP", "PHO": "PHX"}


def _team(t):
    t = (t or "").strip().upper()
    return _TEAM_ALIAS.get(t, t)


def evaluate(date, rows):
    """Every FanDuel Yes/No side with a fair price: list of dicts (qualifying or not)."""
    from nbaprops.pricing import devig as D
    projs = _projections(date)
    out = []
    for r in rows:
        p, books = fair_yes(r.get("prices") or {})
        fd = (r.get("prices") or {}).get("FanDuel") or [None, None]
        if p is None:
            continue
        team = (r.get("teampos") or "").split(" - ")[0]
        pj = projs.get(key(r["player"]) + (_team(team),))
        tens = sum(1 for k in ("PTS", "REB", "AST") if pj and pj.get(k, 0) >= 10) if pj else None
        for side, price, fp in (("yes", _am(fd[0]), p), ("no", _am(fd[1]), 1 - p)):
            if price is None:
                continue
            ev = D.ev(fp, price)
            agrees = None if tens is None else (tens >= 2 if side == "yes" else tens < 2)
            x = {"date": date, "player": r["player"], "team": (r.get("teampos") or "").split(" - ")[0], "game": r["game"],
                 "side": side, "odds": price, "fair": round(fp, 4), "ev": round(ev, 4), "books": books,
                 "started": started(r),
                 "proj": "" if not pj else "/".join(f"{pj.get(k, 0):g}" for k in ("PTS", "REB", "AST")),
                 "proj_agrees": agrees}
            x["qualifies"] = (books >= DD_MIN_BOOKS and DD_MIN_EV <= ev < DD_MAX_EV and not x["started"])
            x["stake"] = D.quarter_kelly_units(fp, price, DD_STAKE_CAP) if x["qualifies"] else 0.0
            x["sam"] = _sam(date, x)
            out.append(x)
    return out


def _sam(date, x):
    try:
        from nbaprops.pricing import samscore as SS
        sc, tier = SS.for_paste(date, {"player": x["player"], "market": "DD", "side": x["side"], "line": 0.5,
                                       "odds": x["odds"], "ev": x["ev"], "books": x["books"]})
        return "" if sc is None else f"{sc:g}"
    except Exception:  # noqa: BLE001
        return ""


def log(date, evals):
    """Upsert qualifying picks for games not yet started; drop earlier pre-tip picks that no longer qualify."""
    from nbaprops.rules import ledger as L
    rows = read()
    open_now = {(e["player"], e["side"]) for e in evals if not e["started"]}
    keep = [r for r in rows if not (r["date"] == date and (r["player"], r["side"]) in open_now)]
    new = [dict({k: e[k] for k in FIELDS if k in e}, logged_at=L.utc_now(), result="", profit_u="", stat_line="",
                proj_agrees="" if e["proj_agrees"] is None else ("yes" if e["proj_agrees"] else "no"))
           for e in evals if e["qualifies"]]
    _write(keep + new)
    return new


def is_dd(p):
    vals = [p.get(k) or 0 for k in ("PTS", "REB", "AST", "STL", "BLK")]
    return sum(v >= 10 for v in vals) >= 2


def _find(box, player, team):
    want = key(player)
    hits = [p for p in box.get("players", {}).values() if key(p["name"]) == want]
    if len(hits) > 1:
        hits = [p for p in hits if team and p.get("team", "")[:2] == team[:2]] or hits
    return hits[0] if len(hits) == 1 else None


def grade(date, log_=print):
    """Grade a slate's double-double picks from the box score (once every game is final)."""
    from nbaprops.pricing import devig as D
    from nbaprops.sources import espn as E
    rows = read()
    todo = [r for r in rows if r["date"] == date and not r["result"]]
    if not todo:
        return 0
    box = E.finals(date, refresh=True, log=log_)
    n = 0
    for r in todo:
        p = _find(box, r["player"], r["team"])
        if p is None:
            continue
        if not p.get("played"):
            r["result"], r["profit_u"], r["stat_line"] = "P", "0", "DNP"
        else:
            hit = is_dd(p)
            win = hit if r["side"] == "yes" else not hit
            st = float(r["stake"] or 0)
            r["result"] = "W" if win else "L"
            r["profit_u"] = f"{st * (D.american_to_decimal(float(r['odds'])) - 1) if win else -st:.4f}"
            r["stat_line"] = " ".join(f"{p.get(k) or 0} {k}" for k in ("PTS", "REB", "AST", "STL", "BLK"))
        n += 1
    _write(rows)
    return n


def record(rows=None):
    rows = [r for r in (rows if rows is not None else read()) if r["result"] in ("W", "L")]
    w = sum(r["result"] == "W" for r in rows)
    staked = sum(float(r["stake"] or 0) for r in rows)
    units = sum(float(r["profit_u"] or 0) for r in rows)
    return {"n": len(rows), "w": w, "l": len(rows) - w, "units": round(units, 2), "staked": round(staked, 2),
            "roi": round(100 * units / staked, 1) if staked else None}


def note_lines(date):
    """Markdown section for the note / site."""
    picks = read(date)
    rc = record()
    lines = ["## Double-double +EV", "",
             f"_FanDuel's double-double Yes/No vs. the median no-vig price at books posting both sides "
             f"({DD_MIN_BOOKS}+ books, EV +{100 * DD_MIN_EV:g}% to +{100 * DD_MAX_EV:g}%, ¼K, cap {DD_STAKE_CAP:g}u). "
             f"Record: {rc['w']}-{rc['l']}, {rc['units']:+.2f}u"
             + (f", ROI {rc['roi']:+.1f}%" if rc["roi"] is not None else "") + "._", ""]
    if not picks:
        return lines + ["_No +EV double-doubles today._", ""]
    lines += ["| Player | Side | FD | Fair | EV | Books | Proj (P/R/A) | Sam | Stake | Result |",
              "| :-- | :-- | --: | --: | --: | --: | :-- | --: | --: | :-- |"]
    for r in sorted(picks, key=lambda r: -float(r["ev"])):
        dot = {"yes": "🟢 ", "no": "🔴 "}.get(r["proj_agrees"], "")
        res = {"W": "✅", "L": "❌", "P": "void"}.get(r["result"], "")
        lines.append(f"| {r['player']} ({r['team']}) | {r['side'].title()} | {float(r['odds']):+g} | "
                     f"{100 * float(r['fair']):.1f}% | {100 * float(r['ev']):+.1f}% | {r['books']} | "
                     f"{dot}{r['proj'] or '–'} | {r['sam'] or '–'} | {float(r['stake']):.2f}u | {res} {r['stat_line']} |")
    return lines + [""]


def main_run(date):
    from nbaprops.sources import bp_doubledouble as S
    res = S.load(date)
    if not res:
        print(f"Double-double {date}: no scrape saved.")
        return []
    ev = evaluate(date, res["rows"])
    new = log(date, ev)
    print(f"Double-double +EV {date}: {len(new)} picks logged from {len(ev)} FanDuel sides priced "
          f"({sum(e['started'] for e in ev)} started, skipped).")
    for e in sorted(new, key=lambda e: -e["ev"]):
        print(f"  {e['player']} ({e['team']}) DD {e['side']} {e['odds']:+g}: EV {100 * e['ev']:+.1f}%, fair "
              f"{100 * e['fair']:.1f}%, {e['books']} books, proj {e['proj'] or '–'}, Sam {e['sam'] or '–'}, {e['stake']}u")
    return new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    ap.add_argument("--grade", metavar="DATE")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args()
    if a.grade:
        print(f"Double-double: graded {grade(a.grade)} picks for {a.grade}. Record: {record()}")
    elif a.record:
        print(record())
    else:
        main_run(a.date)


if __name__ == "__main__":
    main()
