"""SharpAPI (sharpapi.io), free tier: FanDuel's NBA player-prop main lines, 60 s delayed, 12 calls a minute, no daily cap.

Used to price a board that has projections but no FanDuel prices (a pasted cheat sheet): each row gets FanDuel's main
line and both sides' prices. When FanDuel's line differs from the projection's line, the row moves to FanDuel's line and
is re-sided by the projection. Free tier = DraftKings + FanDuel only (no Pinnacle, no no-vig / EV feed), so this is a price
source, not a fair-price source. Key: SHARPAPI_KEY in .env (X-API-Key), never printed. Data stays in this personal tool
(terms 5.2: no redistribution of raw data); from 12/1/2026 any odds shown to others credit "Data provided by SharpAPI".

    python3 -m nbaprops.sources.sharpapi [--date YYYY-MM-DD] [--dry-run]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

BASE = "https://api.sharpapi.io/api/v1"
MIN_GAP = 5.1                     # seconds between calls (12 a minute)
MAX_PAGES = 40
ET = ZoneInfo("America/New_York")
MARKETS = {"player_points": "PTS", "player_rebounds": "REB", "player_assists": "AST", "player_made_threes": "3PM",
           "player_points_+_assists": "P+A", "player_points_+_rebounds": "P+R", "player_rebounds_+_assists": "R+A",
           "player_points_+_rebounds_+_assists": "PRA"}
_last = [0.0]


def key():
    import bp_props
    bp_props.load_dotenv()
    return os.environ.get("SHARPAPI_KEY")


def _get(params, k):
    wait = MIN_GAP - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(f"{BASE}/odds?{urllib.parse.urlencode(params)}", headers={"X-API-Key": k})
    _last[0] = time.time()
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch(date, k=None, book="fanduel", main_only=True):
    """All NBA player-prop rows from `book` (fanduel / draftkings on the free tier) for games starting on `date` (ET);
    main lines only unless main_only=False. Raw rows cached in history/."""
    k = k or key()
    if not k:
        raise RuntimeError("no SHARPAPI_KEY in .env")
    params = {"league": "nba", "market": "props", "sportsbook": book, "limit": 200}
    if main_only:
        params["is_main_line"] = "true"
    rows, calls = [], 0
    while calls < MAX_PAGES:
        d = _get(params, k)
        calls += 1
        rows += d.get("data") or []
        pg = d.get("pagination") or {}
        if not pg.get("has_more") or not pg.get("next_cursor"):
            break
        params = {**params, "cursor": pg["next_cursor"]}
    rows = [x for x in rows if not x.get("is_live") and x.get("event_start_time")
            and dt.datetime.fromisoformat(x["event_start_time"].replace("Z", "+00:00")).astimezone(ET).date().isoformat() == date]
    from nbaprops.rules import ledger as L
    os.makedirs(os.path.join(L.HERE, "history", date), exist_ok=True)
    json.dump({"fetched_at": L.utc_now(), "calls": calls, "rows": rows},
              open(os.path.join(L.HERE, "history", date, f"sharpapi_{book}.json"), "w"))
    return rows, calls


def lines(rows):
    """{(norm player, market): {line, over_odds, under_odds, tip}} from raw rows (both sides needed)."""
    from nbaprops.sources import rotowire as RW
    out = {}
    for x in rows:
        mk = MARKETS.get(x.get("market_type"))
        sd = (x.get("selection_type") or "").lower()
        if not mk or sd not in ("over", "under") or x.get("odds_american") is None or x.get("line") is None:
            continue
        e = out.setdefault((RW.norm(x["player_name"]), mk), {"line": float(x["line"]), "tip": x["event_start_time"]})
        if float(x["line"]) == e["line"]:
            e[f"{sd}_odds"] = float(x["odds_american"])
    return {k: v for k, v in out.items() if "over_odds" in v and "under_odds" in v}


def fill(date, fd, dry=False):
    """Price board rows that have no FanDuel price. Returns (priced, moved line, unmatched)."""
    from nbaprops.rules import ledger as L
    from nbaprops.sources import rotowire as RW
    path = os.path.join(L.HERE, f"bp_props_{date}.csv")
    rows = list(csv.DictReader(open(path)))
    fields = list(rows[0].keys()) if rows else []
    for f in ("over_odds", "under_odds", "price_source"):
        if f not in fields:
            fields.append(f)
    priced = moved = miss = 0
    for r in rows:
        if r.get("price_is_fanduel") == "True" and r.get("fd_odds_rec"):
            continue
        p = fd.get((RW.norm(r["player"]), r["market"]))
        if not p:
            miss += 1
            continue
        line, proj = p["line"], float(r["bp_proj"]) if r.get("bp_proj") not in (None, "") else None
        if float(r["line"]) != line:
            moved += 1
            r["bp_line"] = r.get("bp_line") or r["line"]
            r["line"] = line
            if proj is not None and proj != line:
                r["rec_side"] = "over" if proj > line else "under"
        if proj is not None:
            gap = proj - line
            r["diff"], r["pct_gap"] = round(gap, 2), (round(100 * gap / line, 1) if line else "")
        side = r.get("rec_side") if r.get("rec_side") in ("over", "under") else None   # no side: projection on the line
        r.update({"over_odds": p["over_odds"], "under_odds": p["under_odds"],
                  "fd_odds_rec": p[side + "_odds"] if side else "",
                  "price_book": "FanDuel", "price_is_fanduel": "True", "price_source": "SharpAPI (60 s delayed)"})
        priced += 1
    if not dry:
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
    return priced, moved, miss


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    raw, calls = fetch(a.date)
    fd = lines(raw)
    priced, moved, miss = fill(a.date, fd, a.dry_run)
    print(f"SharpAPI: {calls} calls (free tier), {len(raw)} FanDuel rows, {len(fd)} two-sided main lines for {a.date}. "
          f"Board: priced {priced} props ({moved} moved to FanDuel's line), {miss} with no FanDuel line"
          + (" (dry run, nothing written)" if a.dry_run else "") + ".")


if __name__ == "__main__":
    main()
