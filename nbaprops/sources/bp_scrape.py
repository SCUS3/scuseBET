"""BettingPros' public Prop Bet Cheat Sheet, scraped headless (Playwright + Chromium): the primary daily projection source
from 11/30 (owner's call), so the scheduled run spends no BettingPros API requests unless this fails.

It loads https://www.bettingpros.com/nba/picks/prop-bets/?date=D, scrolls the props table (it scrolls inside its own box)
until no more rows load, and checks the count against the page's own "N props" total: the run is "complete" only when the
rows on the page reach that total (stalls are retried with slower scrolling). Each row: player, team, game, line, market,
projection, side label, opponent rank, the page's price and book, DTD. Saved to history/D/bp_cheatsheet_scrape.txt (one
'|' row per prop) with the counts in history/D/bp_scrape_meta.json. Free (no API). Only what the page shows; the premium
columns stay locked.

    python3 -m nbaprops.sources.bp_scrape --date YYYY-MM-DD [--board] [--headed]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
from zoneinfo import ZoneInfo

URL = "https://www.bettingpros.com/nba/picks/prop-bets/?date={date}"
BOX = ".table-overflow--is-scrollable"
ET = ZoneInfo("America/New_York")
PROFILE = os.path.expanduser("~/.nbaprops/bp_browser_profile")
MAX_MINUTES = 12                         # hard stop (12/01: a logged-out scrape crawled for 76 min and finished after tip)   # the scraper's own browser profile (you log in once)
EXTRACT = r"""
() => {
  const box = document.querySelector('.table-overflow--is-scrollable');
  const out = [];
  for (const tr of box.querySelectorAll('tr')) {
    const t = tr.innerText.trim(); if (!/\n(O|U) \d/.test(t)) continue;
    const alts = [...tr.querySelectorAll('img')].map(i => i.alt || '');
    const team = (alts.find(a => /^Logo for [A-Z]{2,4}$/.test(a)) || '').replace('Logo for ', '');
    const book = (alts.filter(a => a.startsWith('Logo for ')).pop() || '').replace('Logo for ', '');
    const L = t.split('\n').map(s => s.trim()).filter(Boolean);
    const gi = L.findIndex(s => s.startsWith('- ') && s.includes(' @ '));
    if (gi < 1) continue;
    const dtd = L.slice(1, gi).some(s => /^DTD/i.test(s));
    const rank = (L.find(s => /^\d{1,2}(st|nd|rd|th)$/.test(s)) || '').replace(/\D/g, '');
    const pi = L.findIndex(s => /^(O|U) \d/.test(s));
    const price = (L[pi + 1] || '').replace(/[()]/g, '');
    out.push([L[0], team, L[gi].slice(2), L[gi + 1], L[gi + 2], L[gi + 3], L[gi + 4], rank, price, book, dtd ? 1 : 0].join('|'));
  }
  return out;
}
"""


def _paths(date):
    from nbaprops.rules import ledger as L
    d = os.path.join(L.HERE, "history", date)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "bp_cheatsheet_scrape.txt"), os.path.join(d, "bp_scrape_meta.json")


def scrape(date, headed=False, max_steps=200, pause_ms=1500, stall_limit=3) -> dict:
    """-> {rows: [...], total: page's 'N props', on_page: prop rows loaded, unique, complete, steps, seconds}."""
    from playwright.sync_api import sync_playwright
    t0 = dt.datetime.now()
    with sync_playwright() as p:
        b = p.chromium.launch_persistent_context(PROFILE, headless=not headed, viewport={"width": 1440, "height": 900})
        page = b.pages[0] if b.pages else b.new_page()
        page.goto(URL.format(date=date), wait_until="domcontentloaded", timeout=90000)
        page.wait_for_selector(BOX, timeout=60000)
        page.wait_for_timeout(2500)
        txt = page.inner_text("body")
        m = re.search(r"(?:of\s+)?(\d+)\s+props", txt)
        total = int(m.group(1)) if m else None
        count_js = f"() => [...document.querySelector('{BOX}').querySelectorAll('tr')].filter(tr => /\\n(O|U) \\d/.test(tr.innerText)).length"
        last, stall, steps = page.evaluate(count_js), 0, 0
        deadline = dt.datetime.now() + dt.timedelta(minutes=MAX_MINUTES)
        while steps < max_steps and dt.datetime.now() < deadline:   # each scroll to the bottom fetches the next 25 rows
            page.evaluate(f"() => {{ const b = document.querySelector('{BOX}'); b.scrollTop = b.scrollHeight;"
                          " window.scrollTo(0, document.body.scrollHeight); }")
            steps += 1
            n, waited = last, 0
            while n == last and waited < 8000:          # wait for the batch to arrive (up to 8 s) before scrolling again
                page.wait_for_timeout(250)
                waited += 250
                n = page.evaluate(count_js)
            if total and n >= total:
                last = n
                break
            if n == last:
                stall += 1
                if stall >= stall_limit:
                    break
                page.evaluate(f"() => {{ document.querySelector('{BOX}').scrollTop -= 400; }}")   # nudge up, then retry
                page.wait_for_timeout(600)
            else:
                stall, last = 0, n
        try:                                            # the total shrinks as games start; re-read it at the end
            m2 = re.search(r"(?:of\s+)?(\d+)\s+props", page.inner_text("body"))
            total = int(m2.group(1)) if m2 else total
        except Exception:  # noqa: BLE001
            pass
        rows = page.evaluate(EXTRACT)
        b.close()
    uniq = list(dict.fromkeys(rows))
    return {"rows": uniq, "total": total, "on_page": last, "unique": len(uniq), "complete": bool(total and last >= total),
            "steps": steps, "seconds": round((dt.datetime.now() - t0).total_seconds(), 1),
            "scraped_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}


def save(date, res) -> str:
    rows_p, meta_p = _paths(date)
    open(rows_p, "w").write("\n".join(res["rows"]) + "\n")
    json.dump({k: v for k, v in res.items() if k != "rows"}, open(meta_p, "w"), indent=1)
    return rows_p


def earlier_complete(date, max_age_h=10):
    """Today's saved scrape if it was complete (95%+ of the page total) and is under max_age_h old (e.g. a scrape done in
    your own Chrome), else None. The scheduled run uses it when its own headless scrape comes up short."""
    _, meta_p = _paths(date)
    try:
        m = json.load(open(meta_p))
    except (OSError, ValueError):
        return None
    if not m.get("total") or (m.get("on_page") or 0) < 0.95 * m["total"]:
        return None
    age = (dt.datetime.now(dt.UTC) - dt.datetime.fromisoformat(m["scraped_at"].replace("Z", "+00:00"))).total_seconds() / 3600
    return m if age <= max_age_h else None


def to_page_rows(lines) -> list[dict]:
    """Scrape lines -> the cheat-sheet importer's row dicts (bp_page). The side comes from the projection vs the line;
    BettingPros' label is used only when the projection sits exactly on the line (owner, 11/29)."""
    from nbaprops.sources import bp_page as B
    out, seen = [], set()
    for ln in lines:
        p = ln.rstrip("\n").split("|")
        if len(p) < 11:
            continue
        name, team, game, line, mk, proj, side, rank, price, book, dtd = p[:11]
        m = B._market(mk)
        try:
            line_f, proj_f = float(line), float(proj)
        except ValueError:
            continue
        if not m or (name, m, line_f) in seen:
            continue
        seen.add((name, m, line_f))
        s = "over" if proj_f > line_f else "under" if proj_f < line_f else side.strip().lower()
        r = int(rank) if rank.isdigit() else None
        pr = None if price in ("", None) else (100.0 if price.upper() == "EVEN" else float(price.replace("+", "")))
        out.append({"player": name, "team": team, "game": game.replace("@", " @ ").replace("  ", " "), "market": m,
                    "line": line_f, "bp_proj": proj_f, "bp_rec_side": s, "opp_rank_raw": r,
                    "dvp_softness": (31 - r) if r else None, "price_book": book, "page_price": pr, "page_dtd": dtd == "1"})
    return out


def build_board(date) -> tuple[str, int]:
    """Board from the saved scrape: bp_page.to_board (drops started games, ESPN form, RotoWire), then SharpAPI's FanDuel
    main lines and prices (free). -> (csv path, FanDuel-priced rows)."""
    import csv
    from nbaprops.sources import bp_page as B
    from nbaprops.sources import sharpapi as SA
    rows_p, _ = _paths(date)
    path = B.to_board(to_page_rows(open(rows_p)), date, include_started=True)   # keep started games: live rows need their
                                                                               # projections (pregame logging is tip-gated)
    try:
        raw, _calls = SA.fetch(date)
        SA.fill(date, SA.lines(raw))
    except Exception as e:  # noqa: BLE001
        print(f"SharpAPI FanDuel prices failed ({e}); board has projections only")
    n_fd = sum(1 for r in csv.DictReader(open(path)) if r.get("price_is_fanduel") == "True")
    return path, n_fd


def login():
    """Open the scraper's own browser profile (a visible window) at BettingPros so you can sign in yourself, once.
    The session is saved in PROFILE and reused by the scheduled headless runs; your password never passes through here."""
    from playwright.sync_api import sync_playwright
    os.makedirs(PROFILE, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch_persistent_context(PROFILE, headless=False, viewport={"width": 1280, "height": 860})
        page = b.pages[0] if b.pages else b.new_page()
        page.goto("https://www.bettingpros.com/nba/picks/prop-bets/", wait_until="domcontentloaded")
        print("Sign in to BettingPros in the window that opened, then close the window to finish.")
        try:
            page.wait_for_event("close", timeout=0)
        except Exception:  # noqa: BLE001
            pass
        try:
            b.close()
        except Exception:  # noqa: BLE001
            pass
    print("Saved. Scheduled scrapes now use this session.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true", help="sign in once in the scraper's own browser window")
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    ap.add_argument("--board", action="store_true", help="also build today's board (+ SharpAPI FanDuel prices)")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--min-rows", type=int, default=150, help="fewer usable props than this = failed (exit 2)")
    ap.add_argument("--allow-partial", action="store_true",
                    help="12 PM early run: build the board even from an incomplete scrape (marked partial), never fail over")
    a = ap.parse_args()
    if a.login:
        login()
        return
    res = scrape(a.date, headed=a.headed)
    rows_p, meta_p = _paths(a.date)
    open(rows_p.replace(".txt", "_headless.txt"), "w").write("\n".join(res["rows"]) + "\n")   # always kept separately
    keep = earlier_complete(a.date)
    complete = bool(res["total"] and (res["on_page"] or 0) >= 0.95 * res["total"])
    kept_rows = [ln.rstrip("\n") for ln in open(rows_p) if ln.strip()] if keep else []
    if keep and (not complete or len(to_page_rows(res["rows"])) < 0.9 * len(to_page_rows(kept_rows))):
        print(f"Headless scrape {'incomplete' if not complete else 'thinner'} ({res['on_page']} of {res['total']}, "
              f"{len(to_page_rows(res['rows']))} usable); keeping today's scrape from {keep['scraped_at']} "
              f"({keep['source']}, {len(to_page_rows(kept_rows))} usable)")
        res = dict(keep, rows=kept_rows)
    else:
        save(a.date, dict(res, source="headless"))
    usable = len(to_page_rows(res["rows"]))
    print(f"Scrape {a.date}: page total {res['total']}, loaded {res['on_page']} ({'complete' if res['complete'] else 'INCOMPLETE'}), "
          f"{res['unique']} unique rows, {usable} usable props (steals/blocks skipped), {res['steps']} scrolls, {res['seconds']} s")
    if usable < a.min_rows:
        print(f"Scrape too thin ({usable} < {a.min_rows}): failed")
        raise SystemExit(2)
    if res["total"] and (res["on_page"] or 0) < 0.95 * res["total"]:
        if not a.allow_partial:
            print(f"Scrape INCOMPLETE: {res['on_page']} of {res['total']} props loaded (logged out? run --login once); not used")
            raise SystemExit(3)
        print(f"Scrape partial ({res['on_page']} of {res['total']}): early board built from it; the run before first tip refreshes it")
    if a.board:
        path, n_fd = build_board(a.date)
        print(f"Board: {path} ({n_fd} FanDuel-priced via SharpAPI)")


if __name__ == "__main__":
    main()
