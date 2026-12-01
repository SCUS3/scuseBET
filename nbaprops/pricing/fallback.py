"""Fallback fair prices for FanDuel props Unabated can't price (owner, 12/01: "add the fd+dk fallback, other books if
free"). Free sources at FanDuel's exact line:
  - DraftKings, two-sided, devigged multiplicatively (SharpAPI free tier: DraftKings + FanDuel),
  - Kalshi's open two-sided quote (exchange mid; free public API).
Fair = the median of what's available; FanDuel's own price is never part of its fair. Rows get Mkt EV and a Fair src
like "Fallback: DK + Kalshi (2)" on the board. DISPLAY ONLY: they never become BETs or enter a staked record (1-2 books
is too thin to stake on). Saved to history/<date>/fallback_ev_<date>.json; the board re-score attaches them.

    python3 -m nbaprops.pricing.fallback --date YYYY-MM-DD
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import statistics
from zoneinfo import ZoneInfo

from nbaprops.rules import ledger as L
from nbaprops.sources.rotowire import norm

ET = ZoneInfo("America/New_York")


def _imp(a):
    a = float(a)
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def _dec(a):
    a = float(a)
    return 1 + (a / 100 if a > 0 else 100 / -a)


def path(date):
    return os.path.join(L.HERE, "history", date, f"fallback_ev_{date}.json")


def dk_two_way(raw):
    """{(norm player, market, line): over fair prob} from DraftKings rows with both sides at the same line."""
    from nbaprops.sources import sharpapi as SA
    sides: dict = {}
    for x in raw:
        mk = SA.MARKETS.get(x.get("market_type"))
        sd = (x.get("selection_type") or "").lower()
        if not mk or sd not in ("over", "under") or x.get("odds_american") is None or x.get("line") is None or x.get("is_live"):
            continue
        sides.setdefault((norm(x["player_name"]), mk, float(x["line"])), {})[sd] = float(x["odds_american"])
    out = {}
    for k, v in sides.items():
        if "over" in v and "under" in v:
            po, pu = _imp(v["over"]), _imp(v["under"])
            out[k] = po / (po + pu)
    return out


def _shift(p_over_at, line_from, line_to):
    """P(over line_to) from P(over line_from), normal approximation (sd = 1.1 * sqrt(line)): infer the mean, re-price."""
    from statistics import NormalDist
    sd = 1.1 * max(line_from, 1.0) ** 0.5
    nd = NormalDist()
    p = min(max(p_over_at, 0.02), 0.98)
    mu = line_from + sd * nd.inv_cdf(p)                 # P(X > line) = p  ->  mu = line + sd * z(p)
    return 1 - nd.cdf((line_to - mu) / sd)


def run(date) -> dict:
    """Price every FanDuel board line the day's market check left without a fair. -> the saved {key: entry}."""
    from nbaprops.app import props as P
    from nbaprops.sources import sharpapi as SA
    board = [r for r in csv.DictReader(open(os.path.join(L.HERE, f"bp_props_{date}.csv"))) if r.get("price_is_fanduel") == "True"]
    val = P.load_value(date)
    need = []
    for r in board:
        line = L._num(r.get("line"))
        if line is None:
            continue
        e = val.get(f"{r['player']}|{r['market']}|{line:g}")
        has = (e and "sides" in e and any((s or {}).get("fair_mult") is not None for s in e["sides"].values())) or \
            val.get(f"{r['player']}|{r['market']}|{r.get('rec_side')}|{line:g}")
        if not has:
            need.append(r)
    try:
        dk = dk_two_way(SA.fetch(date, book="draftkings", main_only=False)[0])
    except Exception as e:  # noqa: BLE001
        print(f"DraftKings via SharpAPI unavailable ({e})")
        dk = {}
    try:
        from nbaprops.sources import kalshi as K
        kq = K.quotes(date)
    except Exception:  # noqa: BLE001
        kq = {}
    out = {}
    for r in need:
        line = float(r["line"])
        k3 = (norm(r["player"]), r["market"], line)
        srcs, fairs = [], []
        if k3 in dk:
            srcs.append("DK")
            fairs.append(dk[k3])
        else:                                           # DraftKings one line away: shift its fair to FanDuel's line
            near = [(abs(l - line), l) for (pp, mm, l) in dk if pp == k3[0] and mm == k3[1] and 0 < abs(l - line) <= 1.0]
            if near:
                lf = min(near)[1]
                srcs.append(f"DK adj. from {lf:g}")
                fairs.append(_shift(dk[(k3[0], k3[1], lf)], lf, line))
        kk = kq.get(k3)
        if kk and kk.get("fair") is not None and (kk.get("spread") or 1) <= 0.12:   # wide Kalshi books are noise
            srcs.append("Kalshi")
            fairs.append(float(kk["fair"]))
        if not fairs:
            continue
        p_over = statistics.median(fairs)
        for sd, p in (("over", p_over), ("under", 1 - p_over)):
            price = r.get(f"{sd}_odds") or (r.get("fd_odds_rec") if r.get("rec_side") == sd else None)
            if price in (None, ""):
                continue
            out[f"{r['player']}|{r['market']}|{sd}|{line:g}"] = {
                "fair_mult": round(p, 4), "ev_mult": round(p * _dec(price) - 1, 4), "books": len(fairs),
                "fair_src": f"Fallback: {' + '.join(srcs)} ({len(fairs)})", "sources": srcs, "price_used": float(price),
                "fallback": True, "at": L.utc_now()}
    os.makedirs(os.path.dirname(path(date)), exist_ok=True)
    json.dump(out, open(path(date), "w"), indent=1)
    lines = {k.rsplit("|", 2)[0] + "|" + k.rsplit("|", 1)[1] for k in out}
    print(f"Fallback fair: {len(need)} FanDuel lines without a market price; priced {len(lines)} "
          f"(DraftKings two-way at the line: {len(dk)} lines available; Kalshi quotes: {len(kq)}). Display only.")
    return out


def load(date) -> dict:
    try:
        return json.load(open(path(date)))
    except (OSError, ValueError):
        return {}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    run(ap.parse_args().date)
