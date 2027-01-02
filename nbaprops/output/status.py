"""Daily status file for the owner's advisor chat (owner, 12/14). Public repo: nothing private.

Written after nightly.sh grading and after the 6 PM primary run: status/YYYY-MM-DD.md, a copy at status/LATEST.md, then
committed (status/ only) and pushed. Reads local files only (logs, ledgers, stores, git): 0 API requests.

Never included: dollar amounts, unit size, the owner's placed bets, .env contents or keys (`scrub` and the tests check).
The last KEEP daily files stay in status/; older ones move to status/archive/.

    python3 -m nbaprops.output.status [--date D] [--when nightly|primary] [--no-git]
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
from zoneinfo import ZoneInfo

from nbaprops.rules import ledger as L

ET = ZoneInfo("America/New_York")
HERE = L.HERE
DIR = os.path.join(HERE, "status")
KEEP = 14
BANDS = ((None, 40, "under 40"), (40, 50, "40-49.9"), (50, None, "50+"))
REVIEW_N = 150
ERR = re.compile(r"error|failed|traceback|timed? ?out|over \d+ min|incomplete|nameerror|stopped|not used|unavailable|"
                 r"exception", re.I)
RECORD_LINE = re.compile(r"\b\d+-\d+-\d+\s+hit\s+[\d.]+%")   # a graded record's summary line (its label may say "data error")


def _errs(body):
    """Error-looking log lines, minus graded record summaries such as 'Held out: ..., data error (...) 1-1-0  hit  50.0%'."""
    return [ln.strip() for ln in body if ERR.search(ln) and not RECORD_LINE.search(ln)][:6]
KEYLIKE = re.compile(r"\b(sk|pk|rk)_(live|test)_[A-Za-z0-9]{6,}|\b[A-Za-z0-9_\-]{32,}\b")
MONEY = re.compile(r"\$\s?\d|\d\s?(usd|dollars)\b", re.I)


def scrub(text: str) -> str:
    """Last line of defence: drop any line with a dollar amount, a unit-size setting or a key-like string."""
    out = []
    for ln in text.splitlines():
        if MONEY.search(ln) or "unit_usd" in ln or KEYLIKE.search(ln) or re.search(r"(api[_-]?key|secret|token)\s*[=:]", ln, re.I):
            out.append("(line removed: private value)")
        else:
            out.append(ln)
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ runs
def _sections(path, start_pat, date):
    """[(header, lines)] for log sections whose header names `date`."""
    try:
        lines = open(path, errors="replace").read().splitlines()
    except OSError:
        return []
    out, cur = [], None
    for ln in lines:
        if re.match(start_pat, ln):
            cur = (ln, []) if date in ln else None
            if cur:
                out.append(cur)
            continue
        if cur is not None:
            cur[1].append(ln)
    return out


SCRAPE_JOBS = ("early", "primary")
SCRAPE_LINE = re.compile(r"^(Double-double page |BettingPros scrape|Scrape )|page total \d+, loaded")


def _pregame_runs(date):
    """Pregame runs for `date` from logs/pregame.log. Runs can overlap (a hand run during a scheduled one), so each
    '=== done MODE' closes the earliest open run of that mode; other lines go to the most recent open run."""
    try:
        lines = open(os.path.join(HERE, "logs", "pregame.log"), errors="replace").read().splitlines()
    except OSError:
        return []
    out, open_ = [], []
    for ln in lines:
        m = re.match(r"=== pregame (\w+) (\S+) \((.+)\) ===", ln)
        if m:
            r = {"job": m.group(1), "date": m.group(2), "start": _clock(m.group(3)), "end": "–", "body": []}
            out.append(r)
            open_.append(r)
            continue
        m = re.match(r"=== done (\w+) \((.+)\) ===", ln)
        if m:
            r = next((x for x in open_ if x["job"] == m.group(1)), None)
            if r:
                r["end"] = _clock(m.group(2))
                open_.remove(r)
            continue
        if open_:
            # 12/22: scrape and double-double lines come only from early/primary; when a close or scan run started
            # meanwhile, they used to land on that run (12/21: primary's double-double timeout shown under close).
            own = [x for x in open_ if x["job"] in SCRAPE_JOBS] if SCRAPE_LINE.search(ln) else []
            (own or open_)[-1]["body"].append(ln)
    return [r for r in out if r["date"] == date]


def runs(date):
    """One dict per scheduled run that day (pregame modes and the nightly grading for that date)."""
    out = []
    for r in _pregame_runs(date):
        body, mode = r.pop("body"), r["job"]
        txt = "\n".join(body)
        r["ok"] = r["end"] != "–" and not re.search(r"Traceback", txt)
        sc = re.search(r"page total (\d+), loaded (\d+) \((\w+)\).*?(\d+) usable", txt)
        r["bp"] = (f"scrape {sc.group(2)}/{sc.group(1)} ({sc.group(3).lower()}), {sc.group(4)} usable; 0 API requests"
                   if sc else "")
        # 12/24: a fallback pull that stops on the budget prints "N used so far this run" (12/23 primary: 39 used,
        # status said "0 API requests"). Count every form and keep the largest.
        rq = [int(x) for x in re.findall(r"requests used(?: this run)?[^\d\n]*(\d+)", txt, re.I)]
        rq += [int(x) for x in re.findall(r"(\d+) used so far this run", txt)]
        if rq:
            n = max(rq)
            if sc and n:
                r["bp"] = r["bp"].replace("; 0 API requests", "")
            r["bp"] = (r["bp"] + "; " if r["bp"] else "") + f"{n} BettingPros API requests"
        r["unabated"] = 1 if mode in ("early", "primary", "scan", "prescan", "pull", "close") else 0
        oa = re.search(r"The Odds API: (\d+) of (\d+) credits used today", txt)
        left = re.findall(r"Odds API credits remaining: (\d+)", txt)
        r["odds_api"] = ", ".join(x for x in ((f"{oa.group(1)}/{oa.group(2)} used today" if oa else ""),
                                               (f"{left[-1]} left" if left else "")) if x)
        rw = re.search(r"RotoWire lineups: (\d+) players", txt)
        r["rotowire"] = f"{rw.group(1)} players" if rw else ""
        r["errors"] = _errs(body)
        out.append(r)
    for head, body in _sections(os.path.join(HERE, "logs", "nightly.log"), r"^=== nightly ", date):
        done = next((ln for ln in body if ln.startswith("=== done")), None)
        out.append({"job": "nightly (grading)", "start": _clock(re.search(r"\((.+)\)", head).group(1)) if re.search(r"\((.+)\)", head) else "?",
                    "end": _clock(done[len("=== done "):].rstrip(" =")) if done else "–", "ok": bool(done),
                    "bp": "0 API requests (free box scores)", "unabated": 0, "odds_api": "", "rotowire": "",
                    "errors": _errs(body)})
    return out


def _collapse(rs):
    """Pre-noon scans as one line (count, first start, last end, failures)."""
    pre = [r for r in rs if r["job"] == "prescan"]
    if len(pre) < 2:
        return rs
    bad = sum(not r["ok"] for r in pre)
    # 12/25: the failure count used to go in the BettingPros column ("1 failed"), which read as a BettingPros failure;
    # prescans make no BettingPros requests. Unfinished scans are now named in the errors list instead.
    ends = [r["end"] for r in pre if r["end"] != "–"]
    open_ = [f"prescan {r['start']}: no done line (still running at write time, or stopped)"
             for r in pre if r["end"] == "–" and not r["errors"]]
    one = {"job": f"prescan x{len(pre)}" + (f" ({bad} not ok)" if bad else ""), "start": pre[0]["start"],
           "end": ends[-1] if ends else "–", "ok": not bad,
           "bp": "", "unabated": len(pre), "odds_api": "", "rotowire": "",
           "errors": ([e for r in pre for e in r["errors"]] + open_)[:6]}
    i = rs.index(pre[0])
    return [r for r in rs[:i] if r["job"] != "prescan"] + [one] + [r for r in rs[i:] if r["job"] != "prescan"]


def run_rows(date, when="primary"):
    """Rows for the Scheduled runs table. The nightly status also lists the previous ET day's pregame runs (scans,
    close, and whether early/primary finished): the primary-run status is written before those run, so without this
    no status file ever showed them (12/21)."""
    day = (dt.date.fromisoformat(date) - dt.timedelta(days=1)).isoformat()
    prev = runs(day)
    out = []
    if when == "nightly":
        out = [dict(r, job=f"{r['job']} ({day[5:].replace('-', '/')})")
               for r in _collapse([r for r in prev if not r["job"].startswith("nightly")])]
    return out + _collapse(runs(date)) + [r for r in prev if r["job"].startswith("nightly")]   # this morning's grading run


def _clock(s):
    m = re.search(r"(\d{1,2}):(\d{2}):\d{2}", s or "")
    if not m:
        return s or "?"
    h, mi = int(m.group(1)), m.group(2)
    return f"{h % 12 or 12}:{mi} {'AM' if h < 12 else 'PM'}"


def cno_pastes(date):
    from nbaprops.rules import screener as S
    times = {e.get("first_seen") for e in S.store(date).values() if e.get("first_seen")}
    times |= {e.get("last_seen") for e in S.store(date).values() if e.get("last_seen")}
    return len(times)


# ------------------------------------------------------------------ tonight
def tonight(date):
    from nbaprops.rules import tonight as T
    try:
        items = T.build(date, write=False)
    except Exception as e:  # noqa: BLE001
        return [], [], f"Tonight's bets unavailable ({type(e).__name__})"
    staked = [x for x in items if (x.get("stake") or 0) > 0]
    held = [x for x in items if (x.get("stake") or 0) <= 0]
    return staked, held, ""


# ------------------------------------------------------------------ records
def _dec(o):
    o = float(o)
    return 1 + (o / 100 if o > 0 else 100 / -o)


def _counted():
    led = L._read(L.LEDGER)
    ok, clv = L.counted_flags(led)
    return [(r, v) for r, k, v in zip(led, ok, clv) if k]


def night_records(day):
    """Last night by record: label -> summary (counted pre-tip rows, graded)."""
    rows = [(r, v) for r, v in _counted() if r["date"] == day and r.get("result") in ("W", "L", "P")]
    labels = dict(L.STRATEGIES + L.VALUE_STRATEGIES)
    out = {}
    for key in sorted({r["strategy"] for r, _ in rows}):
        sub = [(r, v) for r, v in rows if r["strategy"] == key]
        out[labels.get(key, key)] = dict(L._summ([r for r, _ in sub], [v for _, v in sub]), n=len(sub))
    return out


LOW_COVERAGE = 0.70


def coverage(date, nights=7):
    """label -> (props with a close, props logged) over the last `nights` slates up to `date` (counted pre-tip rows)."""
    lo = (dt.date.fromisoformat(date) - dt.timedelta(days=nights - 1)).isoformat()
    labels = dict(L.STRATEGIES + L.VALUE_STRATEGIES)
    out = {}
    for r, _ in _counted():
        if not (lo <= r["date"] <= date):
            continue
        lab = labels.get(r["strategy"], r["strategy"])
        c, n = out.get(lab, (0, 0))
        out[lab] = (c + (r.get("close_fair") not in (None, "")), n + 1)
    return out


def _clv_cell(s, cov):
    if s.get("clv") is None:
        return f"– ({s.get('clv_n', 0)})"
    low = cov is not None and cov[1] and cov[0] / cov[1] < LOW_COVERAGE
    return f"{s['clv']:+.2f}% ({s['clv_n']})" + (" low coverage" if low else "")


MAIN = ["bet_agree", "bet_only", "alt_mkt", "alt_proj", "my_rule", "cno_scr", "cno", "ua_agree"]   # the staked sources


def main_labels():
    labels = dict(L.STRATEGIES + L.VALUE_STRATEGIES)
    return [labels[k] for k in MAIN if k in labels]


def running(keys_labels):
    rec = {s["label"]: s for s in L.record("v2")["strategies"]}
    return {lab: rec.get(lab) for lab in keys_labels}


def bands(since="2026-11-24"):
    """First entry per prop with a frozen entry Sam, graded, by band: n, W-L, flat units, CLV."""
    rows = [r for r in L._read(L.LEDGER) if r.get("strategy") in L.SAM_KEYS and r.get("score_entry") not in (None, "")
            and r["date"] >= since and "weights bug" not in (r.get("data_flag") or "")]   # 12/14: broken-weights rows out
    first = {}
    for r in sorted(rows, key=lambda r: r.get("pulled_at") or ""):
        first.setdefault((r["date"], r["player"], r["market"], r["side"], f"{float(r['line']):g}"), r)
    out = []
    for lo, hi, lab in BANDS:
        g = [r for r in first.values() if r.get("result") in ("W", "L")
             and (lo is None or float(r["score_entry"]) >= lo) and (hi is None or float(r["score_entry"]) < hi)]
        w = sum(r["result"] == "W" for r in g)
        flat = sum((_dec(r.get("entry_price") or r["odds"]) - 1) if r["result"] == "W" else -1 for r in g)
        clv = [float(r["clv_ev"]) for r in g if r.get("clv_ev") not in (None, "")]
        out.append({"band": lab, "n": len(g), "w": w, "l": len(g) - w, "flat": round(flat, 2),
                    "roi": round(100 * flat / len(g), 1) if g else None,
                    "clv": round(100 * sum(clv) / len(clv), 2) if clv else None, "clv_n": len(clv)})
    return out


# ------------------------------------------------------------------ weights, commits, versions
def weights_change():
    try:
        h = json.load(open(os.path.join(HERE, "sam_weights_history.json")))
    except (OSError, ValueError):
        return None
    if len(h) < 2:
        return None
    a, b = h[-2], h[-1]
    return a.get("date"), b.get("date"), {k: (a["weights"].get(k), b["weights"].get(k)) for k in b["weights"]}


def weights_stale(last, date):
    """12/20: the weights line kept showing the 12/13 -> 12/14 change for days because no newer snapshot was written.
    -> a warning when the last snapshot is older than the last graded night (the day before `date`), else ''."""
    import datetime as _dt
    try:
        night = (_dt.date.fromisoformat(date) - _dt.timedelta(days=1)).isoformat()
    except (TypeError, ValueError):
        return ""
    if not last or str(last) >= night:
        return ""
    return (f"_Stale: the last weight snapshot is for {last}, but the last graded night is {night}. The nightly fit "
            f"(samfit --adapt) or its snapshot did not run; check logs/nightly.log. Weights since {last} are unverified._")


def _git(*args):
    try:
        return subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True, timeout=30).stdout
    except Exception:  # noqa: BLE001
        return ""


def last_hash():
    try:
        m = re.search(r"<!-- last_commit: ([0-9a-f]{7,40}) -->", open(os.path.join(DIR, "LATEST.md")).read())
        return m.group(1) if m else None
    except OSError:
        return None


def commits_since(h):
    rng = f"{h}..HEAD" if h else "-15"
    out = []
    for ln in _git("log", "--format=%h %s", rng).splitlines():
        hsh, _, subj = ln.partition(" ")
        if subj.startswith("status "):
            continue                                   # the status commits themselves
        out.append((hsh, subj.split(". ")[0][:140]))
    return out


def versions(date):
    from nbaprops import config as C
    prev = (dt.date.fromisoformat(date) - dt.timedelta(days=1)).isoformat()
    return [(v, start, C.RULE_NOTES.get(v, "")) for v, start in C.RULE_VERSIONS if start in (date, prev)]


def decisions():
    try:
        return [ln for ln in open(os.path.join(DIR, "DECISIONS.md")).read().splitlines() if ln.startswith("- ")]
    except OSError:
        return []


# ------------------------------------------------------------------ render
def _u(x):
    return "–" if x is None else f"{x:+.2f}u"


def build(date, when="primary"):
    day = (dt.date.fromisoformat(date) - dt.timedelta(days=1)).isoformat()
    now = dt.datetime.now(ET).strftime("%b %-d, %-I:%M %p ET")
    md = [f"# ScuseBET status: {date}", "", f"_Written {now} after the {when} run. Local files only (0 API requests). "
          "No dollar amounts, unit size, placed bets or keys._", ""]
    rs = run_rows(date, when)
    md += ["## Scheduled runs", ""]
    if rs:
        md += ["| Job | Start | End | OK | BettingPros | Unabated calls | Odds API | RotoWire |", "|---|---|---|:-:|---|--:|---|---|"]
        for r in rs:
            md.append(f"| {r['job']} | {r['start']} | {r['end']} | {'yes' if r['ok'] else '**no**'} | {r['bp'] or '–'} | "
                      f"{r['unabated']} | {r['odds_api'] or '–'} | {r['rotowire'] or '–'} |")
    else:
        md.append("_No scheduled runs logged for this date._")
    md += ["", f"CNO screener pastes logged today: {cno_pastes(date)} (distinct paste times).", ""]
    staked, held, err = tonight(date)
    md += ["## Tonight's bets (as logged)", ""]
    if err:
        md.append(f"_{err}_")
    if staked:
        md += ["| Prop | FD | Entry EV | Entry Sam | Tier | Stake | Rule |", "|---|--:|--:|--:|:-:|--:|---|"]
        for x in staked:
            md.append(f"| {x['player']} {x['market']} {x['side'][0]}{x['line']:g} | {x['price']:+.0f} | {100 * (x['ev'] or 0):+.1f}% | "
                      f"{x.get('score_entry') if x.get('score_entry') is not None else '–'} | {x.get('tier') or '–'} | "
                      f"{x['stake']:.2f}u | {L.rule_version(x.get('best') or {'date': date})}{' (re-entry)' if x.get('reentry') else ''} |")
        md += ["", f"Total: {sum(x['stake'] for x in staked):.2f}u across {len(staked)} props.", ""]
    else:
        md += ["_Nothing staked._", ""]
    if held:
        md += [f"Held ({len(held)}):", ""]
        md += [f"- {x['player']} {x['market']} {x['side'][0]}{x['line']:g} {x['price']:+.0f}: {x.get('held') or 'no stake'}"
               for x in held]
        md.append("")
    md += [f"## Last night ({day}) by record", ""]
    nr = night_records(day)
    if nr:
        cov = coverage(date)
        md += ["| Record | n | W-L | Flat | ¼K | CLV (n) |", "|---|--:|---|--:|--:|---|"]
        for lab, s in nr.items():
            md.append(f"| {lab} | {s['n']} | {s['w']}-{s['l']}{'-' + str(s['p']) if s['p'] else ''} | {_u(s['units'])} | "
                      f"{_u(s['kelly_units'])} | {_clv_cell(s, cov.get(lab))} |")
        md += ["", "Running totals (v2, counted pre-tip):", "", "| Record | W-L | Flat | ¼K | CLV (n) |", "|---|---|--:|--:|---|"]
        for lab, s in running(list(nr)).items():
            if s:
                md.append(f"| {lab} | {s['w']}-{s['l']} | {_u(s['units'])} | {_u(s['kelly_units'])} | "
                          f"{_clv_cell(s, cov.get(lab))} |")
    else:
        md.append("_No graded rows for last night yet._")
    cov = coverage(date)
    md += ["", "## CLV coverage, last 7 nights (props with a close / props logged)", "",
           f"_CLV figures are marked \"low coverage\" when under {100 * LOW_COVERAGE:.0f}%._", ""]
    for lab in main_labels():
        c, n = cov.get(lab, (0, 0))
        md.append(f"- {lab}: {c}/{n}" + (f" ({100 * c / n:.0f}%)" if n else "") + (" low coverage" if n and c / n < LOW_COVERAGE else ""))
    md += ["", "## Record by entry Sam band (first entry per prop, since Nov 24; rows tagged 'weights bug' left out)", "",
           "| Band | n | W-L | Flat | ROI | CLV (n) |", "|---|--:|---|--:|--:|---|"]
    for b in bands():
        md.append(f"| {b['band']} | {b['n']} | {b['w']}-{b['l']} | {_u(b['flat'])} | "
                  f"{'–' if b['roi'] is None else '%+.1f%%' % b['roi']} | {'–' if b['clv'] is None else '%+.2f%%' % b['clv']} ({b['clv_n']}) |")
    md += ["", f"_Review trigger (v2.5): recheck the stake cutoff when every band has {REVIEW_N} graded first entries._", ""]
    wc = weights_change()
    md += ["## Sam weights vs. the previous night", ""]
    if wc:
        a, b, w = wc
        ch = [f"{k} {x:g} -> {y:g}" for k, (x, y) in w.items() if x is not None and y is not None and x != y]
        md.append(f"{a} -> {b}: " + (", ".join(ch) if ch else "no change"))
        stale = weights_stale(b, date)
        if stale:
            md += ["", stale]
    else:
        md.append("_No weight history._")
    md += ["", "## Commits since the last status file", ""]
    cs = commits_since(last_hash())
    md += [f"- {h} {s}" for h, s in cs] or ["_None._"]
    md += ["", "## Rule-version changes", ""]
    vs = versions(date)
    md += [f"- **{v}** (from {s}): {n}" for v, s, n in vs] or ["_None today._"]
    md += ["", "## Errors, timeouts and data gaps", ""]
    errs = [(r["job"], e) for r in rs for e in r["errors"]]
    md += [f"- {j}: {e}" for j, e in errs] or ["_None logged._"]
    md += ["", f"## Daily learns ({day})", ""]
    try:
        from nbaprops.rules import learns_feed as LF
        e = next((x for x in LF.load() if x["date"] == day), None)
        md += LF.lines(e) if e else ["_No learns entry for last night yet (written after nightly grading)._"]
    except Exception as ex:  # noqa: BLE001
        md.append(f"_Daily learns unavailable ({type(ex).__name__})._")
    md += ["", "## Open decisions waiting on the owner", ""]
    md += decisions() or ["_None listed (status/DECISIONS.md)._"]
    head = _git("rev-parse", "--short", "HEAD").strip()
    md += ["", f"<!-- last_commit: {head} -->"]
    return scrub("\n".join(md))


# ------------------------------------------------------------------ debug export (owner, 1/2: "have it automated")
# The cloud check-in can't see bp_ledger.csv or logs/, so each status run also writes status/debug/<date>.md: the staked
# records' ledger rows for last night and today, the staked list as tonight.py built it, and the day's log lines that
# matter for debugging. Same privacy rules as the status file (scrub + tests): no dollar amounts, unit size, placed bets
# or keys. 1/2 (owner: "strip prices"): the repo is public and provider prices can't be redistributed, so the export
# carries no odds, fair prices, EVs or CLVs: price columns are left out, and free text has odds, percentages and
# probabilities masked ("±odds", "x%", "0.xx"). A close is shown only as yes/no.
DEBUG_DIR = os.path.join(DIR, "debug")
DEBUG_STRATS = ("bet_agree", "bet_only", "alt_mkt", "alt_proj", "my_rule", "triple", "cno_scr")
DEBUG_COLS = ("date", "strategy", "player", "market", "side", "line", "kelly_u", "tip", "pulled_at", "entry_at",
              "entry_sources", "score_entry", "reentry", "rule_version", "result", "actual", "latest_at", "close_at",
              "has_close", "close_fd_line", "cap_note", "data_flag")
DEBUG_TN_COLS = ("player", "market", "side", "line", "stake", "score_entry", "entry_at", "price_at", "tip", "live",
                 "reentry", "held")
DEBUG_TEXT = ("cap_note", "held", "data_flag")
NO_PRICES = "keys or prices (odds, fair prices, EVs and CLVs are left out)"   # marker of a price-free export          # free-text columns: prices masked
LOG_HEAD, LOG_TAIL = 50, 100
# Masks err on the side of hiding: a digit before the sign means a record ("138-115") or a date, so those stay.
ODDS = re.compile(r"(?<!\d)(?<!\d\.)[+-]\d{3,5}(?!\d)")                                  # +148, -112., FD+148
PCT = re.compile(r"[+-]?\d+(?:\.\d+)?\s?%")                                             # 6.8%
CENTS = re.compile(r"\d+(?:\.\d+)?\s?¢")                                               # Kalshi 48¢
PTS = re.compile(r"[+-]\d+(?:\.\d+)?\s?(?:pts?|pp)\b", re.I)                          # fair moved +4.1 pts
NAMED = re.compile(r"\b(CLV|EV|fair|edge|prob|odds|price|implied)\b(\s*[:=]?\s*)[+-]?\d+(?:\.\d+)?(?![\d:-])", re.I)   # CLV 2.35
DEC = re.compile(r"(?<![\w.])[+-]?\d{1,2}\.\d{2,}(?![\d.]|u\b)")                        # 2.48, 0.4307 (not 1.41u stakes)
LOG_KEEP = re.compile(r"^=== |status ->|\b(?:page total|loaded|scrap\w*|requests?|credits?|usable|rows|logged|graded|"
                      r"grading|closes?|samfit|weights?|adapt\w*|written|publish\w*|skipp\w*|held|re-?entr\w*|"
                      r"prescans?|board|lineups?|done)\b", re.I)


def unprice(text: str) -> str:
    """Mask prices in free text: American and decimal odds, cents, percentages, probabilities, point moves and any
    number right after a price word (EV, CLV, fair, ...)."""
    t = ODDS.sub("±odds", text or "")
    for pat in (PCT, CENTS, PTS):
        t = pat.sub("x%" if pat is PCT else "x¢" if pat is CENTS else "x pts", t)
    t = NAMED.sub(r"\1\2x", t)
    return DEC.sub("x.xx", t)


def _cell(v):
    s = "" if v is None else str(v)
    return s.replace("|", "/").replace("\n", " ")


def _table(cols, rows):
    if not rows:
        return ["_None._"]
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        r = dict(r, has_close="yes" if (r.get("close_at") or r.get("close_fair")) else "no")
        out.append("| " + " | ".join(unprice(_cell(r.get(c))) if c in DEBUG_TEXT else _cell(r.get(c)) for c in cols) + " |")
    return out


def _trim(lines):
    """The debugging lines of a log block (header, errors, stage and count lines), prices masked, capped at
    LOG_HEAD + LOG_TAIL lines."""
    keep = [unprice(ln) for i, ln in enumerate(lines) if i == 0 or ERR.search(ln) or LOG_KEEP.search(ln)]
    cut = len(lines) - len(keep)
    if len(keep) > LOG_HEAD + LOG_TAIL:
        mid = keep[LOG_HEAD:-LOG_TAIL]
        errs = [ln for ln in mid if ERR.search(ln)]           # error lines always survive the cap
        keep = keep[:LOG_HEAD] + [f"... ({len(mid) - len(errs)} more kept lines cut; error lines kept) ..."] + errs \
            + ["..."] + keep[-LOG_TAIL:]
    return keep + ([f"({cut} other lines left out: board rows and prices)"] if cut else [])


def _log_blocks(path, header, date):
    """Raw log blocks from `path` whose header line starts with `header` and names `date`, with the done line."""
    try:
        lines = open(path, errors="replace").read().splitlines()
    except OSError:
        return []
    out, cur = [], None
    for ln in lines:
        if ln.startswith(header):
            cur = [ln] if date in ln else None
            if cur:
                out.append(cur)
            continue
        if cur is not None:
            cur.append(ln)
    return out


def debug_export(date, when="primary"):
    day = (dt.date.fromisoformat(date) - dt.timedelta(days=1)).isoformat()
    md = [f"# ScuseBET debug export: {date} (after the {when} run)", "",
          "_For the cloud advisor check-in, which can't see bp_ledger.csv or logs/. Local files only (0 API requests). "
          f"No dollar amounts, unit size, placed bets, {NO_PRICES}._", ""]
    led = [r for r in L._read(L.LEDGER) if r.get("date") in (day, date) and r.get("strategy") in DEBUG_STRATS]
    for d in (day, date):
        rows = sorted((r for r in led if r["date"] == d), key=lambda r: (r["strategy"], r["player"], r["market"], r.get("entry_at") or ""))
        md += [f"## Ledger rows, {d} ({len(rows)}; strategies {', '.join(DEBUG_STRATS)})", ""] + _table(DEBUG_COLS, rows) + [""]
    from nbaprops.rules import tonight as T
    for d in (day, date):
        try:
            items = T.build(d, write=False)
        except Exception as e:  # noqa: BLE001
            md += [f"## Staked list as built, {d}", "", f"_Unavailable ({type(e).__name__})._", ""]
            continue
        md += [f"## Staked list as built, {d} ({len(items)} props, staked and held)", ""] + _table(DEBUG_TN_COLS, items) + [""]
    md += ["## Sam weights files", ""]
    try:
        w = json.load(open(os.path.join(HERE, "sam_weights.json")))
        md.append(f"- sam_weights.json: at {w.get('at')}, mode {w.get('mode')}, gate night {(w.get('gate') or {}).get('night')}")
    except (OSError, ValueError) as e:
        md.append(f"- sam_weights.json unreadable ({type(e).__name__})")
    try:
        h = json.load(open(os.path.join(HERE, "sam_weights_history.json")))
        md.append(f"- sam_weights_history.json: {len(h)} entries, last {h[-1].get('date')} at {h[-1].get('at')}" if h else
                  "- sam_weights_history.json: empty")
    except (OSError, ValueError, AttributeError, IndexError) as e:
        md.append(f"- sam_weights_history.json unreadable ({type(e).__name__})")
    md.append("")
    logs = os.path.join(HERE, "logs")
    blocks = [(f"nightly {day}", b) for b in _log_blocks(os.path.join(logs, "nightly.log"), "=== nightly ", day)]
    for d in (day, date):
        blocks += [(f"pregame {d}", b) for b in _log_blocks(os.path.join(logs, "pregame.log"), "=== pregame ", d)]
    md += [f"## Log blocks ({len(blocks)})", "", "_Each block: its header, error lines and stage/count lines, with odds, "
           f"percentages and probabilities masked; at most {LOG_HEAD + LOG_TAIL} lines. Overlapping runs share a log, so a block "
           "can include another run's lines._", ""]
    for name, b in blocks:
        md += [f"### {b[0].strip('= ')}", "", "```"] + _trim(b) + ["```", ""]
    return scrub("\n".join(md))


def write(date, when="primary", git=True):
    os.makedirs(os.path.join(DIR, "archive"), exist_ok=True)
    text = build(date, when)
    p = os.path.join(DIR, f"{date}.md")
    open(p, "w").write(text)
    open(os.path.join(DIR, "LATEST.md"), "w").write(text)
    days = sorted(f for f in glob.glob(os.path.join(DIR, "????-??-??.md")))
    for f in days[:-KEEP]:
        shutil.move(f, os.path.join(DIR, "archive", os.path.basename(f)))
    try:                                               # 1/2: debug export for the cloud check-in; never blocks the status
        dbg = debug_export(date, when)                 # built first, so a failure leaves no empty file
        os.makedirs(DEBUG_DIR, exist_ok=True)
        open(os.path.join(DEBUG_DIR, f"{date}.md"), "w").write(dbg)
        for f in sorted(glob.glob(os.path.join(DEBUG_DIR, "????-??-??.md")))[:-KEEP]:
            os.remove(f)                               # older exports stay in git history
    except Exception as e:  # noqa: BLE001
        print(f"status: debug export failed ({type(e).__name__}: {e})")
    for f in glob.glob(os.path.join(DEBUG_DIR, "*")):  # 1/2: anything not from the price-free export never gets committed
        try:
            if not (f.endswith(".md") and NO_PRICES in open(f, errors="replace").read(2000)):
                os.remove(f)
        except OSError:
            pass
    if git:
        _git("add", "-A", "status")
        _git("commit", "-q", "-m", f"status {date} (after the {when} run)\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>",
             "--", "status")
        _git("push", "-q")
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    ap.add_argument("--when", default="primary", choices=["primary", "nightly"])
    ap.add_argument("--no-git", action="store_true")
    a = ap.parse_args()
    print(f"Status -> {write(a.date, a.when, git=not a.no_git)}")


if __name__ == "__main__":
    main()
