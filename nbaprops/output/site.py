"""ScuseBET public site (GitHub Pages): static pages (index = Tonight, matchups, records, history, methodology, v1) that each
load site/data/<page>.json, plus site/assets/site.css + site.js (from site_src/) and data/history.csv.

    python3 bp_site.py [--date YYYY-MM-DD] [--publish]

Public view only: tonight's bets (Sam score "51 (C)", EV, a "playable to" price, game status), yesterday's results with
running totals, every record with sample sizes, a plain glossary and "how it works". Left out on purpose: raw BettingPros
projections, Unabated / CrazyNinja odds tables and anything from Copy for Claude. No affiliate links, no tracking,
robots noindex until the owner flips it. Every build is scanned for secrets (keys, .env values, Drive IDs, tokens) and fails
if any are found. Publishing (push to the gh-pages branch) runs only when config.SITE_PUBLISH is True.
"""
from __future__ import annotations

import datetime as dt
import html
import os
import re
import subprocess
import sys

from nbaprops import config as C
from nbaprops.rules import ledger as L

ROOT = L.HERE
SITE = os.path.join(ROOT, "site")
e = html.escape


# ------------------------------------------------------------------ data
def _dec(a):
    a = float(a)
    return 1 + (a / 100 if a > 0 else 100 / -a)


def american(dec):
    """Decimal odds -> American, rounded the way books quote it."""
    if dec >= 2:
        return f"+{round((dec - 1) * 100)}"
    return f"{round(-100 / (dec - 1))}"


def playable_to(fair, margin=None):
    """Worst FanDuel price that is still +margin EV at the fair probability, as (decimal, American)."""
    m = C.SITE_PLAYABLE_MARGIN if margin is None else margin
    if not fair or not 0 < fair < 1:
        return None, None
    d = (1 + m) / fair
    return d, american(d)


ESPN = {"GSW": "GS", "PHO": "PHX", "NYK": "NY", "SAS": "SA", "NOP": "NO", "WAS": "WSH", "UTA": "UTAH", "BRK": "BKN"}


def statuses(date):
    """{team abbr (ESPN): 'upcoming' | 'started' | 'final'} from ESPN's scoreboard (free)."""
    out = {}
    try:
        from nbaprops.rules import halftime as H
        for g in H.games(date):
            st = "final" if g["status"] == "STATUS_FINAL" else "upcoming" if g["status"] == "STATUS_SCHEDULED" else "started"
            for t in g["score"]:
                out[t] = st
    except Exception:  # noqa: BLE001
        pass
    return out


def game_status(x, st, now):
    team = ESPN.get(x.get("team") or "", x.get("team") or "")
    if team in st:
        return st[team]
    tip = x.get("tip")
    if tip:
        from nbaprops.rules import tipoff as T
        t = T._t(tip)
        return "upcoming" if now < t else "final" if now > t + dt.timedelta(hours=3, minutes=30) else "started"
    return "upcoming"


def tonight(date, now):
    from nbaprops.rules import tonight as TN
    st = statuses(date)
    delay = dt.timedelta(minutes=C.SITE_PUBLISH_DELAY_MIN)
    out = []
    for x in TN.payload(date):
        if x.get("stake", 0) <= 0:
            continue
        if delay and x.get("entry_at"):
            from nbaprops.rules import tipoff as T
            if T._t(x["entry_at"]) + delay > now:
                continue
        fair = x.get("fair_now") or x.get("fair_entry")
        need, pt = playable_to(fair)
        price_now = x.get("price_now") or x.get("price")
        moved = (x.get("line_now") not in (None, x.get("line"))) or (need is not None and price_now is not None and _dec(price_now) < need - 1e-9)
        gs = game_status(x, st, now)
        out.append({"player": x["player"], "market": x["market"], "side": x["side"], "line": x["line"],
                    "price": x.get("price"), "price_now": price_now, "ev": x.get("ev"), "score": x.get("score"), "tier": x.get("tier"),
                    "stake": x.get("stake") if gs == "upcoming" else None, "status": gs, "playable": pt, "moved": moved})
    return out


def yesterday(date):
    from nbaprops.rules import tonight as TN
    rr, rc = TN.record_rows()
    rows = [(r, v) for r, v in zip(rr, rc) if r["date"] == date and not r["tn_held"]]
    return [{"player": r["player"], "market": r["market"], "side": r["side"], "line": L._num(r["line"]),
             "price": L._num(r.get("entry_price") or r.get("odds")), "actual": r.get("actual"), "result": r.get("result"),
             "stake": L._num(r.get("kelly_u")), "units": L._num(r.get("profit_kelly")), "clv": v} for r, v in rows]


def totals(rows):
    w = sum(r["result"] == "W" for r in rows)
    lo = sum(r["result"] == "L" for r in rows)
    p = sum(r["result"] == "P" for r in rows)
    u = sum(r.get("units") or 0 for r in rows)
    staked = sum(r.get("stake") or 0 for r in rows)
    clv = [r["clv"] for r in rows if r.get("clv") is not None]
    return {"w": w, "l": lo, "p": p, "n": w + lo + p, "units": round(u, 2), "roi": round(100 * u / staked, 1) if staked else None,
            "clv": round(sum(clv) / len(clv), 2) if clv else None}


def records(version):
    rec = L.record(version)
    out = []
    for x in rec["strategies"]:
        n = x["w"] + x["l"] + x["p"]
        if not n:
            continue
        out.append({"label": x["label"], "group": x.get("group"), "w": x["w"], "l": x["l"], "p": x["p"], "n": n,
                    "units": x["units"], "roi": x.get("roi"), "kelly": x.get("kelly_units"), "clv": x.get("clv"),
                    "clv_unit": bool(x.get("clv_unit"))})
    return out


def daily(version):
    """Tonight's bets by night, newest first."""
    from nbaprops.rules import tonight as TN
    rr, rc = TN.record_rows(version)
    by: dict = {}
    for r, v in zip(rr, rc):
        if not r["tn_held"]:
            by.setdefault(r["date"], []).append({"result": r["result"], "units": L._num(r.get("profit_kelly")),
                                                 "stake": L._num(r.get("kelly_u")), "clv": v})
    return [(d, totals(rows)) for d, rows in sorted(by.items(), reverse=True)]


# ------------------------------------------------------------------ rendering (12/04 rebuild: static shells + data/*.json)
SRC = os.path.join(ROOT, "site_src")
NAV = [("index.html", "tonight", "Tonight"), ("matchups.html", "matchups", "Matchups"), ("records.html", "records", "Records"),
       ("history.html", "history", "History"), ("methodology.html", "method", "Methodology")]
SOURCES = ("<b>Data sources &amp; disclaimer.</b> ScuseBET builds its boards from <b>BettingPros</b> (player projections, lines and "
           "matchup ranks, used privately and not republished here), <b>Unabated</b> and <b>CrazyNinja Odds</b> (market prices and "
           "devigging), <b>The Odds API</b> (backup prices), <b>ESPN</b> (box scores, game logs and minutes, live stats, schedules, "
           "standings, and pregame spreads and totals from DraftKings), <b>SharpAPI</b> (FanDuel prices; Data provided by SharpAPI) "
           "and <b>RotoWire</b> (lineups and injury status). FanDuel lines are shown because that is the book these boards price "
           "against. ScuseBET is not affiliated with or endorsed by BettingPros, FanDuel, the NBA or any source above; their names "
           "and data belong to them. ScuseBET is a personal test project for entertainment only: its picks are simulations of a "
           "betting model tracked on paper, not betting recommendations, advice or tips. It is free and non-commercial (no ads, "
           "affiliate links or paid picks). Nothing here is a guarantee of results. Past results do not predict future ones. Bet "
           "only what you can afford to lose, follow the laws where you live, and if gambling stops being fun, call or text "
           "1-800-GAMBLER. 21+.")


def dashboard_css():
    """The dashboard artifact's own <style> block, verbatim, so the public site matches its dimensions exactly."""
    import re
    t = open(os.path.join(ROOT, "dashboard_template.html")).read()
    m = re.search(r"<style>(.*?)</style>", t, re.S)
    return (m.group(1) if m else "") + "\nbody { margin: 0; }\n"


def _sub(date, updated):
    """The dashboard hero's .sub line: date · FanDuel lines · updated · rules."""
    try:
        d = dt.date.fromisoformat(date).strftime("%A, %B %-d") if date else ""
    except ValueError:
        d = ""
    return " · ".join(x for x in (d, "FanDuel lines", "updated " + updated,
                                  "Rules v2.3: stakes only on the staked list; the rest is research") if x)


MENU_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>'


def shell(page, title, updated, date=None):
    cur = lambda key: ' aria-current="page"' if key == page else ""    # noqa: E731
    links = "".join(f'<a class="nav-btn" href="{href}"{cur(key)}>{label}</a>' for href, key, label in NAV)
    menu = "".join(f'<a href="{href}"{cur(key)}>{label}</a>' for href, key, label in NAV)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex">
<title>{html.escape(title)} · ScuseBET</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bebas+Neue&family=Inter:wght@400;500;600;700&display=swap">
<link rel="stylesheet" href="assets/site.css">
<script>try{{var t=localStorage.getItem("sb-theme");if(t)document.documentElement.setAttribute("data-theme",t)}}catch(e){{}}</script>
</head>
<body data-page="{page}" data-sub="{html.escape(_sub(date, updated))}">
<div class="wrap">
  <nav class="nav" aria-label="ScuseBET">
    <div class="nav-left">
      <button type="button" class="nav-btn menu-btn" aria-expanded="false" aria-controls="menu">{MENU_SVG}<span class="lbl">Menu</span></button>
      <div class="menu" id="menu" hidden>{menu}</div>
      <div class="nav-links">{links}</div>
    </div>
    <a class="logo" href="index.html" aria-label="ScuseBET home">SCUSE<span>BET</span></a>
    <div class="nav-right"><button type="button" class="nav-btn theme">Theme</button></div>
    <div class="nav-jump jump" id="nav-jump"></div>
  </nav>
  <main id="app" class="view"><p class="empty">Loading…</p></main>
  <footer id="footer">
    <div class="disclaimer">{SOURCES}</div>
    <div><span class="brandline">ScuseBET</span> models: Sam score, Sam Matchup Score, Sam's rule, BETs and alt BETs, CNO screener, Longshots, Double-double +EV, Live +EV and the research records. FanDuel-priced props only. Updated {html.escape(updated)}.</div>
  </footer>
</div>
<script src="assets/site.js"></script>
</body>
</html>
"""


def build(date=None) -> list[str]:
    import csv as _csv
    import json as _json
    import shutil
    from nbaprops.app import props as P
    from nbaprops.output import site_data as SD
    date = date or P.eastern_today()
    now = dt.datetime.now(dt.UTC)
    try:
        from zoneinfo import ZoneInfo
        updated = dt.datetime.now(ZoneInfo("America/New_York")).strftime("%-I:%M %p ET, %b %-d")
    except Exception:  # noqa: BLE001
        updated = now.strftime("%H:%M UTC")
    data = SD.build(date, now)
    data["tonight"]["updated"] = updated
    data["v1"] = {"records": SD.records("v1")}
    for d in ("data", "assets"):
        os.makedirs(os.path.join(SITE, d), exist_ok=True)
    for old in ("monthly.html",):                       # retired page
        try:
            os.remove(os.path.join(SITE, old))
        except OSError:
            pass
    paths = []
    for key, payload in data.items():
        p = os.path.join(SITE, "data", f"{key}.json")
        with open(p, "w") as f:
            _json.dump(payload, f, separators=(",", ":"), default=str)
        paths.append(p)
    p = os.path.join(SITE, "data", "history.csv")
    with open(p, "w", newline="") as f:
        cols = ["date", "player", "market", "side", "line", "price", "close", "clv", "stake", "units_k", "units_flat", "result", "actual", "logged", "live"]
        w = _csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(data["history"]["rows"])
    paths.append(p)
    with open(os.path.join(SITE, "assets", "site.css"), "w") as f:      # dashboard CSS verbatim + public additions
        f.write("/* Built from dashboard_template.html's <style> block + site_src/site.css. Do not edit here. */\n"
                + dashboard_css() + "\n" + open(os.path.join(SRC, "site.css")).read())
    shutil.copyfile(os.path.join(SRC, "site.js"), os.path.join(SITE, "assets", "site.js"))
    paths += [os.path.join(SITE, "assets", n) for n in ("site.css", "site.js")]
    pages = {"index.html": ("tonight", "Tonight"), "matchups.html": ("matchups", "Matchups"), "records.html": ("records", "Records"),
             "history.html": ("history", "Pick history"), "methodology.html": ("method", "Methodology"), "v1.html": ("v1", "v1 archive")}
    for name, (page, title) in pages.items():
        p = os.path.join(SITE, name)
        with open(p, "w") as f:
            f.write(shell(page, title, updated, date))
        paths.append(p)
    extra = {"robots.txt": "User-agent: *\nDisallow: /\n",
             "404.html": shell("404", "Not found", updated).replace('<p class="empty">Loading…</p>',
                                                                    '<header class="hero"><h1>Not found</h1><p class="lede"><a href="index.html">Back to tonight</a></p></header>')}
    for name, text in extra.items():
        p = os.path.join(SITE, name)
        with open(p, "w") as f:
            f.write(text)
        paths.append(p)
    return paths


def _md_html(md):
    """Small Markdown -> HTML for the monthly recaps: headings, pipe tables, bullet lists, bold, italics, paragraphs."""
    import re as _re
    def inline(t):
        t = e(t)
        t = _re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        return _re.sub(r"(?<![\w*])_(.+?)_(?![\w*])", r"<i>\1</i>", t)
    out, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("|") and i + 1 < len(lines) and set(lines[i + 1].replace("|", "").strip()) <= set("-: "):
            head = [c.strip() for c in ln.strip("|").split("|")]
            i += 2
            body = []
            while i < len(lines) and lines[i].startswith("|"):
                body.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            out.append('<div class="held-scroll"><table><thead><tr>' + "".join(f"<th>{inline(h)}</th>" for h in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body) + "</tbody></table></div>")
            continue
        if ln.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{inline(lines[i][2:])}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        if ln.startswith("## "):
            out.append(f"<h3>{inline(ln[3:])}</h3>")
        elif ln.startswith("# "):
            out.append(f"<h2>{inline(ln[2:])}</h2>")
        elif ln.strip():
            out.append(f"<p>{inline(ln)}</p>")
        i += 1
    return "\n".join(out)



# ------------------------------------------------------------------ secret check
TOKEN_PATTERNS = {
    "GitHub token": r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}",
    "OpenAI/Anthropic-style key": r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{20,}",
    "AWS key": r"\bAKIA[0-9A-Z]{16}\b",
    "Google API key": r"\bAIza[0-9A-Za-z_\-]{35}\b",
    "Slack token": r"\bxox[baprs]-[A-Za-z0-9\-]{10,}",
    "Google Drive / Docs link": r"(?:drive|docs)\.google\.com/[^\s\"'<>]+",
    "assigned secret": r"(?i)\b(?:api[_-]?key|secret|token|password)\b\s*[=:]\s*['\"][A-Za-z0-9_\-]{16,}['\"]",
}


def _known_secrets():
    """{name: value} of local secrets to look for: every .env value (8+ chars) and the Drive folder id. Never printed."""
    out = {}
    try:
        for ln in open(os.path.join(ROOT, ".env")):
            if "=" in ln and not ln.lstrip().startswith("#"):
                k, v = ln.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if len(v) >= 8:
                    out[f".env {k.strip()}"] = v
    except OSError:
        pass
    try:
        v = open(os.path.join(ROOT, ".drive_folder_id")).read().strip()
        if len(v) >= 8:
            out["Drive folder id"] = v
    except OSError:
        pass
    return out


def scan(paths) -> list[tuple[str, str]]:
    """[(file, kind)] for every secret found. Values are never returned or printed."""
    known = _known_secrets()
    hits = []
    for p in paths:
        try:
            text = open(p, errors="ignore").read()
        except (OSError, IsADirectoryError):
            continue
        for kind, val in known.items():
            if val in text:
                hits.append((os.path.relpath(p, ROOT), kind))
        for kind, pat in TOKEN_PATTERNS.items():
            if re.search(pat, text):
                hits.append((os.path.relpath(p, ROOT), kind))
    return hits


def repo_files():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    return [os.path.join(ROOT, f) for f in out if not f.startswith("tests/")]


# ------------------------------------------------------------------ publish (gh-pages)
def publish(force=False) -> str:
    """Push site/ to the public site repo (config.SITE_REPO, branch main; GitHub Pages serves it at config.SITE_URL).
    Runs only when config.SITE_PUBLISH is True, at most once per SITE_PUSH_EVERY_MIN, and never after a failed secret check."""
    if not C.SITE_PUBLISH and not force:
        return "not published (config.SITE_PUBLISH is False)"
    stamp = os.path.join(ROOT, ".site_last_push")
    changed = tonight_changed()                       # 12/05: a Tonight change always goes out (never lags a run)
    try:
        if not force and not changed and (dt.datetime.now().timestamp() - os.path.getmtime(stamp)) < 60 * C.SITE_PUSH_EVERY_MIN:
            return "not published (pushed less than SITE_PUSH_EVERY_MIN ago)"
    except OSError:
        pass
    hits = scan([os.path.join(dp, f) for dp, _, fs in os.walk(SITE) for f in fs])
    if hits:
        return "not published: secret check found " + ", ".join(sorted({k for _, k in hits}))
    repo = os.path.join(ROOT, ".site-repo")
    run = lambda *a, **k: subprocess.run(list(a), cwd=k.get("cwd", repo), capture_output=True, text=True)
    if not os.path.isdir(os.path.join(repo, ".git")):
        os.makedirs(repo, exist_ok=True)
        run("git", "init", "-q", "-b", "main")
        run("git", "remote", "add", "origin", C.SITE_REPO)
        if run("git", "fetch", "-q", "origin", "main").returncode == 0:
            run("git", "reset", "-q", "--hard", "origin/main")
    import shutil
    for name in os.listdir(SITE):
        src = os.path.join(SITE, name)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(repo, name), dirs_exist_ok=True)
        else:
            shutil.copyfile(src, os.path.join(repo, name))
    for old in ("monthly.html",):                       # retired page
        try:
            os.remove(os.path.join(repo, old))
        except OSError:
            pass
    open(os.path.join(repo, ".nojekyll"), "w").close()
    with open(os.path.join(repo, "README.md"), "w") as f:
        f.write("# ScuseBET\n\nThe public ScuseBET page: " + C.SITE_URL + "\n\nA personal test of an NBA player-prop betting model. "
                "Picks are simulations tracked on paper for entertainment only; not betting recommendations or advice. "
                "21+. 1-800-GAMBLER.\n\nThis repo only holds the built pages; it is updated automatically.\n")
    run("git", "add", "-A")
    if run("git", "diff", "--cached", "--quiet").returncode == 0:
        return "no changes to publish"
    run("git", "-c", "user.name=ScuseBET", "-c", "user.email=noreply@scusebet.invalid", "commit", "-q", "-m", "Site update")
    r = run("git", "push", "-q", "-u", "origin", "main")
    if r.returncode != 0:
        return "push failed: " + r.stderr.strip()[:200]
    open(stamp, "w").close()
    _save_tonight_hash()
    return "published: " + C.SITE_URL


def _tonight_hash():
    import hashlib
    import json as _json
    try:
        d = _json.load(open(os.path.join(SITE, "data", "tonight.json")))
    except (OSError, ValueError):
        return None
    d.pop("updated", None)                             # the clock alone isn't a change
    return hashlib.sha256(_json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()


def tonight_changed():
    try:
        return open(os.path.join(ROOT, ".site_tonight_hash")).read().strip() != _tonight_hash()
    except OSError:
        return True


def _save_tonight_hash():
    h = _tonight_hash()
    if h:
        open(os.path.join(ROOT, ".site_tonight_hash"), "w").write(h)


def tick(log=print):
    """Every 15 min (scripts/firsttip.sh): refresh today's RotoWire snapshot if over an hour old (free public page), rebuild
    the site from local data + free ESPN, and publish only when the Tonight page changed. No BettingPros/Unabated/Odds API."""
    import glob
    from nbaprops.app import props as P
    from nbaprops.sources import rotowire as RW
    date = P.eastern_today()
    snaps = sorted(glob.glob(os.path.join(ROOT, "history", date, "rotowire_*.json")))
    if not snaps or dt.datetime.now().timestamp() - os.path.getmtime(snaps[-1]) > 3600:
        players = RW.fetch()
        if players:
            L.save_rotowire(players, date, dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
    paths = build(date)
    if scan(paths):
        log("site tick: secret check failed; not published")
        return
    if C.SITE_PUBLISH and tonight_changed():
        log("site tick: " + publish())
    else:
        log("site tick: Tonight unchanged")

def main():
    date = sys.argv[sys.argv.index("--date") + 1] if "--date" in sys.argv else None
    paths = build(date)
    hits = scan(paths + repo_files())
    if hits:
        for f, kind in sorted(set(hits)):
            print(f"SECRET CHECK FAILED: {kind} in {f}")
        sys.exit(1)
    print(f"Built {len(paths)} files in site/; secret check passed ({len(paths)} site files + repo).")
    if "--publish" in sys.argv:
        print(publish())


if __name__ == "__main__":
    main()
