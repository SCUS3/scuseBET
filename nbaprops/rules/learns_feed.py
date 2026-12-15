"""Daily learns feed (owner, 12/14): after nightly grading, one public-safe entry per night of what changed.

Each entry: Sam weight changes, rule versions that started, records crossing graded-count milestones, that night's
results (Tonight's bets and the main records), bugs fixed (commit subjects that day), model notes, and whether grading
ran. Public: no dollar amounts, unit size or placed bets (status.scrub + a word filter); units are model units.
Stored in history/learns_feed.json (newest first). The public site shows it on Methodology ("What changed") and the
latest entry on Records; the status file shows it under "Daily learns". If grading failed, the entry says
"Grading delayed" and the site republishes with that note.

    python3 -m nbaprops.rules.learns_feed --night D [--grading-failed] | --backfill [--since 2026-11-24]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess

from nbaprops.rules import ledger as L

MILESTONES = (50, 100, 150, 200, 300, 500, 1000)
PRIVATE = re.compile(r"paste|owner|placed|\byou\b|\$|unit_usd|bankroll|dollar", re.I)
PUBLIC_NAMES = (("Your rule: CNO +EV + BP agrees", "Sam's rule"), ("Tonight's bets", "The staked list"),
                ("Your rule", "Sam's rule"), ("your rule", "Sam's rule"))
FIX = re.compile(r"\b(fix|fixed|fixes|bug)\b", re.I)


def path():
    return os.path.join(L.HERE, "history", "learns_feed.json")


def load():
    try:
        return json.load(open(path()))
    except (OSError, ValueError):
        return []


def _save(feed):
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    tmp = path() + ".tmp"
    json.dump(sorted(feed, key=lambda e: e["date"], reverse=True), open(tmp, "w"), indent=1)
    os.replace(tmp, path())


def public(lines):
    """Drop anything private: owner/paste/placed-bet wording, dollar amounts, unit size."""
    from nbaprops.output import status as ST
    out = []
    for t in lines or []:
        t = str(t).strip()
        for a_, b_ in PUBLIC_NAMES:                     # the site's public names (internal names never published)
            t = t.replace(a_, b_)
        if not t or PRIVATE.search(t) or "private value" in ST.scrub(t):
            continue
        out.append(t)
    return out


def _counts_by_night(until):
    """{record label: {night: graded count up to and including that night}} for the main records."""
    from nbaprops.output import status as ST
    labels = dict(L.STRATEGIES + L.VALUE_STRATEGIES)
    main = set(ST.main_labels())
    per = {}
    for r, _ in ST._counted():
        lab = labels.get(r["strategy"], r["strategy"])
        if lab in main and r.get("result") in ("W", "L", "P") and r["date"] <= until:
            per.setdefault(lab, {}).setdefault(r["date"], 0)
            per[lab][r["date"]] += 1
    return per


def milestones(night):
    out = []
    for lab, days in _counted_cache(night).items():
        before = sum(n for d, n in days.items() if d < night)
        after = before + days.get(night, 0)
        for m in MILESTONES:
            if before < m <= after:
                out.append(f"{lab} reached {m} graded picks")
    return out


_CC: dict = {}


def _counted_cache(night):
    key = night
    if key not in _CC:
        _CC.clear()
        _CC[key] = _counts_by_night(night)
    return _CC[key]


def results(night):
    """That night's main records: W-L and flat units (model units, no stake sizes)."""
    from nbaprops.output import status as ST
    main = set(ST.main_labels())
    out = []
    for lab, s in ST.night_records(night).items():
        if lab in main and s["w"] + s["l"]:
            out.append(f"{lab}: {s['w']}-{s['l']}, {s['units']:+.2f}u flat")
    return out


def fixes(day):
    """Commit subjects with a fix that day (ET), first clause only."""
    a = f"{day} 00:00:00 -0500"
    b = f"{(dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()} 00:00:00 -0500"
    try:
        log = subprocess.run(["git", "log", f"--since={a}", f"--until={b}", "--format=%s"], cwd=L.REAL_HERE,
                             capture_output=True, text=True, timeout=30).stdout
    except Exception:  # noqa: BLE001
        return []
    out = []
    for s in log.splitlines():
        if FIX.search(s) and not s.startswith("status "):
            out.append(re.split(r"(?<=[.;:])\s", s, maxsplit=1)[0].rstrip(".;:")[:180])
    return out[:6]


def entry(night, grading_ok=True):
    from nbaprops import config as C
    from nbaprops.rules import learns as LR
    d = next((x for x in LR.daily() if x["date"] == night), {}) if grading_ok else {}
    nxt = (dt.date.fromisoformat(night) + dt.timedelta(days=1)).isoformat()
    bets = d.get("bets") or {}
    e = {"date": night, "grading": "ok" if grading_ok else "delayed",
         "weights": [f"{c['label']} {c['old']:g} → {c['new']:g}" for c in d.get("changes") or [] if not d.get("first")],
         "versions": [f"Rules {v} from {s}: {_short(C.RULE_NOTES.get(v, ''))}" for v, s in C.RULE_VERSIONS
                      if s in (night, nxt) and v != "v1"],
         "milestones": milestones(night) if grading_ok else [],
         "results": ((([f"Tonight's bets: {bets['w']}-{bets['l']}, {bets['units']:+.2f}u ¼K"] if bets.get("n") else [])
                      + results(night)) if grading_ok else []),
         "fixes": fixes(night) + (fixes(nxt) if nxt <= dt.date.today().isoformat() else []),
         "notes": d.get("notes") or LR.notes().get(night, [])}
    for k in ("weights", "versions", "milestones", "results", "fixes", "notes"):
        e[k] = list(dict.fromkeys(public(e[k])))
    if not grading_ok:
        e["notes"] = ["Grading delayed: last night's results weren't graded on schedule; they'll be added on the next run."] + e["notes"]
    return e


def _short(t, n=170):
    t = re.sub(r"^Provisional\s*", "", t.strip())
    t = re.sub(r"^\([^)]*\):?\s*|^From [^:]*:\s*", "", t)
    if len(t) <= n:
        return t
    return t[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def write(night, grading_ok=True):
    e = entry(night, grading_ok)
    feed = [x for x in load() if x["date"] != night] + [e]
    _save(feed)
    return e


def backfill(since="2026-11-24", until=None):
    until = until or (dt.date.today() - dt.timedelta(days=1)).isoformat()
    d = dt.date.fromisoformat(since)
    n = 0
    while d.isoformat() <= until:
        e = entry(d.isoformat())
        if any(e[k] for k in ("weights", "versions", "milestones", "results", "fixes", "notes")):
            _save([x for x in load() if x["date"] != e["date"]] + [e])
            n += 1
        d += dt.timedelta(days=1)
    return n


def lines(e) -> list[str]:
    """Markdown bullets for one entry (status file)."""
    out = []
    if e.get("grading") == "delayed":
        out.append("- **Grading delayed**")
    for k, lab in (("results", "Results"), ("weights", "Weights"), ("versions", "Rules"), ("milestones", "Milestones"),
                   ("fixes", "Fixed"), ("notes", "Notes")):
        for t in e.get(k) or []:
            out.append(f"- {lab}: {t}")
    return out or ["- Nothing changed."]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--night")
    ap.add_argument("--grading-failed", action="store_true")
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--since", default="2026-11-24")
    a = ap.parse_args()
    if a.backfill:
        print(f"Learns feed: {backfill(a.since)} nights written -> {path()}")
        return
    night = a.night or (dt.date.today() - dt.timedelta(days=1)).isoformat()
    e = write(night, grading_ok=not a.grading_failed)
    print(f"Learns {night} ({e['grading']}):\n" + "\n".join(lines(e)))


if __name__ == "__main__":
    main()
