"""BettingPros' public double-double odds page, scraped headless (owner, 12/02: "add this as a daily scrape and list +ev
double doubles in a separate algorithm").

https://www.bettingpros.com/nba/odds/player-props/double-double/ lists every player's "To score a Double Double" Yes/No
price at ~20 books (plus OPEN / BEST / CONSENSUS columns). The page loads 10 rows at a time as the last row scrolls into
view (its own requests to api.bettingpros.com, on the website's access, not the API key; ~15 loads a slate). Uses the
same browser profile as the cheat-sheet scraper (nbaprops.sources.bp_scrape). Rows go to history/D/bp_double_double.json.

    python3 -m nbaprops.sources.bp_doubledouble [--date YYYY-MM-DD] [--headed]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from zoneinfo import ZoneInfo

URL = "https://www.bettingpros.com/nba/odds/player-props/double-double/?date={date}"
ROW = ".odds-offer"
MAX_MINUTES = 6
ET = ZoneInfo("America/New_York")

EXTRACT = r"""
() => {
  const hdr = document.querySelector('.odds-offers-header');
  const cols = hdr ? [...hdr.children].map(c => ((c.querySelector('img') || {}).alt || c.innerText || '')
                                               .replace('Logo for ', '').trim()) : [];
  const out = [];
  for (const o of document.querySelectorAll('.odds-offer')) {
    const items = [...o.children];
    if (!items.length) continue;
    const first = items[0].innerText.split('\n').map(s => s.trim()).filter(Boolean);
    const grp = o.closest('.grouped-items-with-sticky-footer__content');
    const foot = grp && grp.nextElementSibling ? grp.nextElementSibling.innerText.replace(/\n/g, ' ').trim() : '';
    const prices = {};
    items.slice(1).forEach((c, i) => {
      const name = cols[i + 1] || `col${i + 1}`;
      let y = null, n = null;
      for (const s of c.innerText.split('\n').map(s => s.trim())) {
        let m = s.match(/^Y\s*([+-]\d+|EVEN)$/i); if (m) y = m[1];
        m = s.match(/^N\s*([+-]\d+|EVEN)$/i); if (m) n = m[1];
      }
      prices[name] = [y, n];
    });
    out.push({game: first[0] || '', player: first[1] || '', teampos: first[first.length - 1] || '', status: foot, prices});
  }
  return out;
}
"""


def _path(date):
    from nbaprops.rules import ledger as L
    d = os.path.join(L.HERE, "history", date)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "bp_double_double.json")


def scrape(date, headed=False) -> dict:
    """-> {rows, total (page's market count), loaded, complete, seconds, scraped_at}."""
    import re
    from playwright.sync_api import sync_playwright
    from nbaprops.sources.bp_scrape import PROFILE
    t0 = dt.datetime.now()
    with sync_playwright() as p:
        b = p.chromium.launch_persistent_context(PROFILE, headless=not headed, viewport={"width": 1440, "height": 900})
        page = b.pages[0] if b.pages else b.new_page()
        page.goto(URL.format(date=date), wait_until="domcontentloaded", timeout=90000)
        try:
            page.wait_for_selector(ROW, timeout=45000)
        except Exception:  # noqa: BLE001
            b.close()
            return {"rows": [], "total": 0, "loaded": 0, "complete": False, "seconds": 0, "scraped_at": None}
        page.wait_for_timeout(2000)
        m = re.search(r"Double Double \((\d+)\)", page.inner_text("body"))
        total = int(m.group(1)) if m else None
        count = lambda: page.evaluate(f"() => document.querySelectorAll('{ROW}').length")  # noqa: E731
        last, stall = count(), 0
        deadline = dt.datetime.now() + dt.timedelta(minutes=MAX_MINUTES)
        while dt.datetime.now() < deadline and not (total and last >= total):
            page.evaluate(f"() => {{ const r = [...document.querySelectorAll('{ROW}')].pop(); if (r) r.scrollIntoView(); }}")
            n, waited = last, 0
            while n == last and waited < 6000:
                page.wait_for_timeout(250)
                waited += 250
                n = count()
            if n == last:
                stall += 1
                if stall >= 3:
                    break
                page.evaluate("() => window.scrollBy(0, -300)")
            else:
                stall, last = 0, n
        rows = page.evaluate(EXTRACT)
        b.close()
    return {"rows": rows, "total": total, "loaded": len(rows), "complete": bool(total and len(rows) >= total),
            "seconds": round((dt.datetime.now() - t0).total_seconds(), 1),
            "scraped_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}


def save(date, res):
    json.dump(res, open(_path(date), "w"), indent=1)
    return _path(date)


def load(date):
    try:
        return json.load(open(_path(date)))
    except (OSError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args()
    import signal                                      # hard stop: a logged-out page can crawl (12/02 test: 15 min)

    def _stop(*_):
        raise TimeoutError(f"double-double scrape over {MAX_MINUTES + 2} min")
    signal.signal(signal.SIGALRM, _stop)
    signal.alarm(60 * (MAX_MINUTES + 2))
    try:
        res = scrape(a.date, headed=a.headed)
    except TimeoutError as e:
        print(f"Double-double page {a.date}: stopped ({e}); nothing saved.")
        return 3
    finally:
        signal.alarm(0)
    if not res["rows"]:
        print(f"Double-double page {a.date}: no rows loaded (page empty, logged out, or changed); nothing saved.")
        return 2
    save(a.date, res)
    print(f"Double-double page {a.date}: {res['loaded']} of {res['total'] or '?'} players"
          f"{'' if res['complete'] else ' (INCOMPLETE)'} in {res['seconds']} s.")
    from nbaprops.rules import doubledouble as DD
    DD.main_run(a.date)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
