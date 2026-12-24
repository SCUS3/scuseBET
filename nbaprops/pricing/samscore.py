"""Sam score (v2.1): 0-100 display and ranking score for staked plays. It never qualifies a -EV play and never changes a
stake; it orders Tonight's bets, keeps scores under 50 off it (paper only), and decides what the nightly cap trims first.

Each part is a 0-1 fraction times its weight (config.SAM_WEIGHTS), plus fixed penalties, clipped to 0-100:
  edge       entry EV / 6% (6%+ = full)
  quality    8+ sources .3 · exchange in the market .2 · CrazyNinja worst case > 0 .3 · Unabated and CNO both +EV .2
  bp         3PM/P+R: agrees, |gap| / SD (1 SD = full; SD = 1.1 sqrt(max(proj, line))) · leans: agrees .4 · disagrees 0
  dvp        side-aware: 1-5 / 26-30 helping = 1 · 6-10 / 21-25 helping = .6 · 11-20 = .3 · hurts = 0
  move       line/price since first seen: toward the side 1 · none .5 · against 0
  role       projected starter .5 · rotation teammate ruled out (overs) .5
  form       side hit rate >= 60% = 1 · 50-59% = .6 · < 50% = 0
  consensus  2+ CrazyNinja pastes .4 · proven Reddit poster on the same side .6
  threes     1 for the 3PM market (weight 0: exists for the fit report)
  price      price band: +100 to +199 best, -101 to -150 worst (12/04)
  script     pregame spread: close games help overs, likely blowouts help unders (ESPN, 12/04)
  minutes    last-5 minutes, trend and fouls (ESPN game logs, 12/04)
  total      game over/under: high totals help overs (ESPN, 12/04)
  rest       back-to-back / 3 in 4 nights hurt overs (ESPN schedule, 12/04)
  oppdef     opponent's allowed stat (last 10 games) vs league, from cached ESPN box scores (12/24; weight 0 until the gate)
Missing data is neutral (config.SAM_NEUTRAL); 2+ missing of the original parts = "partial data".
Penalties: FanDuel longer than +200, player DTD, outlier EV, unverified both-sides.
"""
from __future__ import annotations

import csv
import json
import math
import os

from nbaprops import config as C
from nbaprops.sources.rotowire import norm

PARTS = list(C.SAM_WEIGHTS)
REAL = {"3PM", "P+R"}
_CSV: dict = {}


def label(score, tier_=None) -> str:
    """Display form of a Sam score: '51 (C)', '44.4 (Bench)'. '' if no score."""
    try:
        sc = float(score)
    except (TypeError, ValueError):
        return ""
    t = tier_ or tier(sc)
    return f"{sc:g} ({'Bench' if t == 'paper' else t})"     # owner, 12/05: under 50 is shown as 'Bench' (stored as 'paper')


def label_row(row) -> str:
    """' | Sam 51 (C)' for an alert line, from a row's frozen score; '' if none."""
    lab = label(row.get("score_entry"), row.get("score_tier") or None)
    return f" | Sam {lab}" if lab else ""


def tier(score, version=None):
    """A 80+ / B 65-79 / C 50-64 / paper; from rules v2.5 (pass the row's version) 40-49 = D (staked)."""
    if score is None:
        return ""
    t = next((t for lo, t in C.SAM_TIERS if score >= lo), "paper")
    if t == "paper" and version:
        from nbaprops.rules import ledger as L
        if score >= L.stake_min(version) and L.version_at_least(version, "v2.5"):
            return "D"
    return t


def _num(v):
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def _implied(a):
    a = _num(a)
    if a is None:
        return None
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def board_row(date, player, market):
    """The day's BettingPros pull row for player/market (cached per date), {} if none."""
    from nbaprops.rules import ledger as L
    p = os.path.join(L.HERE, f"bp_props_{date}.csv")
    key = (p, os.path.getmtime(p)) if os.path.exists(p) else (p, 0)
    if key not in _CSV:
        _CSV.clear()
        rows = list(csv.DictReader(open(p))) if os.path.exists(p) else []
        _CSV[key] = {(norm(r["player"]), r["market"]): r for r in rows}
    return _CSV[key].get((norm(player), market)) or {}


def stores(date):
    """(Unabated EV store, CrazyNinja screener store) for the date."""
    from nbaprops.app import value as V
    from nbaprops.rules import screener as S
    try:
        ua = json.load(open(V.ua_store_path(date)))
    except (OSError, ValueError):
        ua = {}
    return ua, S.store(date)


def movement(side, first, cur):
    """'toward' / 'none' / 'against' from first sighting (line, price) to now (line, price)."""
    if not first or not cur or first[0] is None or cur[0] is None:
        return "none"
    if cur[0] != first[0]:
        up = cur[0] > first[0]
        return "toward" if (up if side == "over" else not up) else "against"
    a, b = _implied(first[1]), _implied(cur[1])
    if a is None or b is None or abs(b - a) < 0.01:
        return "none"
    return "toward" if b > a else "against"


def first_sighting(ua, cno, player, market, side):
    """Earliest (time, line, price) this player/market/side was seen in either store, or None."""
    seen = []
    for e in list(ua.values()) + list(cno.values()):
        if norm(e.get("player", "")) == norm(player) and e.get("market") == market and e.get("side") == side:
            t = e.get("entry_at") or e.get("first_seen")
            if t:
                seen.append((t, _num(e.get("line")), _num(e.get("entry_price"))))
    return min(seen) if seen else None


_PROVEN: dict = {}


def _proven_today(date, RP):
    """{(player, market, side)} picked today by proven Reddit posters (cached on the ledger's mtime)."""
    from nbaprops.rules import ledger as L
    try:
        key = (date, os.path.getmtime(L.LEDGER))
    except OSError:
        return set()
    if key not in _PROVEN:
        try:
            pp = RP.proven_posters()
            _PROVEN[key] = {(norm(r["player"]), r["market"], r["side"]) for r in L._read(L.LEDGER)
                            if r["date"] == date and r["strategy"] == RP.KEY and r.get("fair_src") in pp} if pp else set()
        except Exception:  # noqa: BLE001
            _PROVEN[key] = set()
    return _PROVEN[key]


def features(row, *, latest=False, unverified=False, ctx=None) -> dict:
    """Parts (0-1), missing parts, penalties and the movement label for a ledger-style row."""
    from nbaprops.pricing import projctx as P
    from nbaprops.rules import reddit_picks as RP
    date, player, market, side = row["date"], row["player"], row["market"], row["side"]
    line = _num(row.get("latest_fd_line") if latest and row.get("latest_fd_line") else row.get("line"))
    price = _num(row.get("latest_price") if latest and row.get("latest_price") else (row.get("entry_price") or row.get("odds")))
    ev = _num(row.get("entry_ev") or row.get("oa_ev")) or 0.0
    sources = int(_num(row.get("entry_sources") or row.get("sources")) or 0)
    ua, cno = ctx if ctx is not None else stores(date)
    lk = f"{player}|{market}|{side}|{float(row['line']):g}"
    ue, ce = ua.get(lk) or {}, cno.get(lk) or {}
    br = board_row(date, player, market)
    f, missing = {}, []
    f["edge"] = max(0.0, min(ev / C.SAM_EDGE_FULL, 1.0))
    cno_ev = _num(row.get("cno_ev"))
    f["quality"] = (0.3 if sources >= 8 else 0) + (0.2 if ue.get("exchange") else 0) + (0.3 if cno_ev is not None and cno_ev > 0 else 0) \
        + (0.2 if (ue.get("ev") or 0) > 0 and (ce.get("ev") or 0) > 0 else 0)
    try:
        c = P.context(date, player, market, side, row["line"])
    except Exception:  # noqa: BLE001
        c = {"tag": "none", "proj": None}
    tag, proj = c.get("tag") or "none", _num(c.get("proj"))
    if tag in ("agrees", "lean agrees"):
        if market in REAL and proj is not None:
            sd = 1.1 * math.sqrt(max(proj, float(row["line"]), 0.5))
            f["bp"] = min(abs(proj - float(row["line"])) / sd, 1.0)
        else:
            f["bp"] = 0.4
    elif tag in ("disagrees", "lean disagrees"):
        f["bp"] = 0.0
    else:
        f["bp"] = C.SAM_NEUTRAL["bp"]
        missing.append("bp")
    d = _num(br.get("dvp_softness")) if br else None
    if d is None:
        d = _num(row.get("dvp"))
    eff = P.dvp_effect(side, d) if d is not None else None
    if eff is None:
        f["dvp"] = C.SAM_NEUTRAL["dvp"]
        missing.append("dvp")
    elif eff == "hurts":
        f["dvp"] = 0.0
    elif eff == "neutral":
        f["dvp"] = 0.3
    else:
        f["dvp"] = 1.0 if (d <= 5 or d >= 26) else 0.6
    fs = first_sighting(ua, cno, player, market, side)
    mv = movement(side, (fs[1], fs[2]) if fs else None, (line, price))
    f["move"] = {"toward": 1.0, "none": 0.5, "against": 0.0}[mv]
    if not br or (br.get("lineup") in (None, "") and br.get("starter") in (None, "")):
        f["role"] = C.SAM_NEUTRAL["role"]
        missing.append("role")
    else:
        f["role"] = (0.5 if br.get("starter") == "True" else 0) + (0.5 if side == "over" and (_num(br.get("tm_out")) or 0) >= 1 else 0)
    rate = _num(br.get("form_rate")) if br else None
    if rate is None:
        f["form"] = C.SAM_NEUTRAL["form"]
        missing.append("form")
    else:
        rate = rate if (br.get("rec_side") or "").lower() == side else 1 - rate
        f["form"] = 1.0 if rate >= 0.6 else 0.6 if rate >= 0.5 else 0.0
    proven = (norm(player), market, side) in _proven_today(date, RP)
    f["consensus"] = (0.4 if (ce.get("seen") or 0) >= 2 else 0) + (0.6 if proven else 0)
    f["threes"] = 1.0 if market == "3PM" else 0.0
    f.update(context_parts(date, player, market, side, price, br, missing))
    pen = []
    if price is not None and price > C.SAM_LONG_ODDS and not band_active():   # once the price band scores, no double count
        pen.append("long_odds")
    if (row.get("injury") or (br or {}).get("injury")) == "DTD":
        pen.append("dtd")
    if ev > C.OUTLIER_EV and sources < C.OUTLIER_MIN_SOURCES:
        pen.append("outlier")
    if unverified:
        pen.append("unverified")
    return {"parts": {k: round(v, 3) for k, v in f.items()}, "missing": missing, "penalties": pen, "move": mv}


PRICE_BUCKETS = [("-151 or shorter", -10000, -151), ("-150 to -111", -150, -111), ("-110 to -101", -110, -101),
                 ("+100 to +199", 100, 199), ("+200 to +299", 200, 299), ("+300 or longer", 300, 100000)]
PRICE_MIN_N = 100                                       # every bucket needs this many graded bets before the band scores
_BAND: dict = {}


def _bucket(price):
    return next((b for b, lo, hi in PRICE_BUCKETS if lo <= price <= hi), None)


def price_band_stats():
    """{bucket: (n, roi)} over graded bets with a frozen Sam score (each prop once, flat 1u), cached on the ledger mtime."""
    from nbaprops.rules import ledger as L
    try:
        key = os.path.getmtime(L.LEDGER)
    except OSError:
        return {}
    if _BAND.get("key") != key:
        seen, agg = set(), {}
        for r in L._read(L.LEDGER):
            if r.get("strategy") not in L.SAM_KEYS or r.get("score_entry") in (None, "") or r.get("result") not in ("W", "L"):
                continue
            k = (r["date"], r["player"], r["market"], r["side"], r["line"])
            pr = _num(r.get("entry_price") or r.get("odds"))
            if k in seen or pr is None:
                continue
            seen.add(k)
            b = _bucket(pr)
            if b is None:
                continue
            d = 1 + (pr / 100 if pr > 0 else 100 / -pr)
            n, u = agg.get(b, (0, 0.0))
            agg[b] = (n + 1, u + (d - 1 if r["result"] == "W" else -1))
        _BAND.update(key=key, stats={b: (n, round(u / n, 3)) for b, (n, u) in agg.items()})
    return _BAND["stats"]


def band_active():
    st = price_band_stats()
    return all(st.get(b, (0, 0))[0] >= PRICE_MIN_N for b, _, _ in PRICE_BUCKETS)


def price_part(price):
    """Price band. Owner, 12/04 follow-up: the first bucket results were in-sample, so every price scores a neutral .5
    until each bucket has PRICE_MIN_N graded bets; then a smooth curve by implied probability (each bucket's ROI at its
    centre, linear in between, .5 + 2 x ROI clipped 0-1), and the -10 long-odds penalty stops (no double count)."""
    if price is None or not band_active():
        return 0.5
    st = price_band_stats()
    imp = lambda a: 100 / (a + 100) if a > 0 else -a / (-a + 100)     # noqa: E731
    pts = sorted((imp((lo + hi) / 2 if abs(hi) < 10000 and abs(lo) < 10000 else (lo if abs(lo) < 10000 else hi)),
                  max(0.0, min(0.5 + 2 * st[b][1], 1.0))) for b, lo, hi in PRICE_BUCKETS)
    x = imp(price)
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return round(y0 + (y1 - y0) * (x - x0) / (x1 - x0), 3)
    return pts[-1][1]


BENCH_MIN = 22                                          # under this many minutes a game, blowouts add minutes


def script_part(side, spread, avg_min=None):
    """Game script from the pregame spread: overs want a close game (|spread| <= 4 = 1 · <= 7 = .7 · <= 10 = .4 · more = 0);
    unders the reverse (a likely blowout sits starters). Players averaging under BENCH_MIN minutes get the opposite:
    blowouts give the bench more minutes (owner, 12/04)."""
    a = abs(spread)
    close = 1.0 if a <= 4 else 0.7 if a <= 7 else 0.4 if a <= 10 else 0.0
    if avg_min is not None and avg_min < BENCH_MIN:
        close = 1 - close
    return close if side == "over" else 1 - close


def total_part(side, total):
    """Game total / pace: 210 or lower = 0 up to 240 or higher = 1 for overs; unders the reverse."""
    x = max(0.0, min((float(total) - 210) / 30, 1.0))
    return x if side == "over" else 1 - x


def minutes_part(side, m):
    """Minutes security from (avg MIN last 5, avg MIN games 6-15, avg PF last 10): 32+ min = 1 · 28 = .75 · 24 = .5 ·
    18 = .25 · less = 0; trending up/down 4+ min = +/-.25; 3.5+ fouls a game = -.25. Overs use it; unders the reverse."""
    a5, a15, pf = m
    f = 1.0 if a5 >= 32 else 0.75 if a5 >= 28 else 0.5 if a5 >= 24 else 0.25 if a5 >= 18 else 0.0
    if a15 is not None:
        f += 0.25 if a5 - a15 >= 4 else -0.25 if a5 - a15 <= -4 else 0
    if pf is not None and pf >= 3.5:
        f -= 0.25
    f = max(0.0, min(f, 1.0))
    return f if side == "over" else 1 - f


def rest_part(side, r):
    """Rest: rested = 1 · 3 games in 4 nights = .5 · back-to-back = 0 for overs; unders the reverse."""
    f = {"rested": 1.0, "3in4": 0.5, "b2b": 0.0}[r]
    return f if side == "over" else 1 - f


def context_parts(date, player, market, side, price, br, missing):
    """The five 12/04 parts. Missing context = neutral (and listed in `missing`)."""
    from nbaprops.sources import gamectx as G
    out = {"price": price_part(price)}
    tm = G.team((br or {}).get("team"))
    fetch = date >= G._today()                         # never fetch while scoring old rows (backfill fills the caches)
    try:
        gl = (G.lines(date, fetch=fetch) or {}).get(tm) if tm else None
    except Exception:  # noqa: BLE001
        gl = None
    try:
        rs = (G.rest(date, fetch=fetch) or {}).get(tm) if tm else None
    except Exception:  # noqa: BLE001
        rs = None
    try:
        mn = G.minutes(player, date)
    except Exception:  # noqa: BLE001
        mn = None
    from nbaprops.pricing import oppdef as OD
    try:
        od = OD.ratio(date, gl["opp"], market) if gl and gl.get("opp") else None
    except Exception:  # noqa: BLE001
        od = None
    for k, ok, fn in (("script", gl and gl.get("spread") is not None, lambda: script_part(side, gl["spread"], mn[0] if mn else None)),
                      ("total", gl and gl.get("total") is not None, lambda: total_part(side, gl["total"])),
                      ("minutes", mn is not None, lambda: minutes_part(side, mn)),
                      ("rest", rs is not None, lambda: rest_part(side, rs)),
                      ("oppdef", od is not None, lambda: OD.part(side, od))):
        if ok:
            out[k] = fn()
        else:
            out[k] = C.SAM_NEUTRAL[k]
            missing.append(k)
    return out


def total(feat, weights=None) -> float:
    w = weights or C.SAM_WEIGHTS
    s = sum(w[k] * feat["parts"].get(k, 0) for k in w) + sum(C.SAM_PENALTIES[p] for p in feat["penalties"])
    return round(max(0.0, min(100.0, s)), 1)


def points(feat, weights=None):
    """Part -> points (fraction x weight), for display and the record splits."""
    w = weights or C.SAM_WEIGHTS
    return {k: round(w[k] * feat["parts"].get(k, 0), 1) for k in w}


def score(row, **kw) -> dict:
    """{score, tier, parts (points), penalties, flags} for a row."""
    feat = features(row, **kw)
    s = total(feat, active_weights())
    flags = (["partial data"] if len([m for m in feat["missing"] if m in ("bp", "dvp", "form", "role")]) >= 2 else []) + feat["penalties"]
    return {"score": s, "tier": tier(s), "parts": points(feat, active_weights()), "fractions": feat["parts"],
            "missing": list(feat["missing"]),
            "penalties": feat["penalties"], "flags": flags, "move": feat["move"]}


def active_weights():
    """Hand-set weights unless a fitted set was switched on by the weekly check (sam_weights.json, active)."""
    from nbaprops.rules import ledger as L
    try:
        j = json.load(open(os.path.join(L.HERE, "sam_weights.json")))
        if j.get("active") and j.get("weights"):
            return dict(C.SAM_WEIGHTS, **j["weights"])
    except (OSError, ValueError):
        pass
    return C.SAM_WEIGHTS


def freeze(row) -> None:
    """Set score_entry / score_tier / score_parts / score_flags on a row at its first write (logging time)."""
    try:
        s = score(row)
    except Exception:  # noqa: BLE001
        return
    row.update(score_entry=s["score"], score_tier=s["tier"], score_parts=json.dumps(s["parts"], separators=(",", ":")),
               score_flags=", ".join(s["flags"]),
               score_fracs=json.dumps({k: round(v, 4) for k, v in s["fractions"].items()}, separators=(",", ":")))


PENDING = "pending"
_BOARD: dict = {}


def board_has(date, player) -> bool:
    """Today's board CSV exists and lists the player (projections in)."""
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), f"bp_props_{date}.csv")
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return False
    if _BOARD.get(date, (None,))[0] != mt:
        try:
            _BOARD[date] = (mt, {norm(r["player"]) for r in csv.DictReader(open(p)) if r.get("bp_proj") not in (None, "")})
        except OSError:
            return False
    return norm(player) in _BOARD[date][1]


def freeze_when_ready(row, now=None) -> str:
    """v2.4 (owner, 12/14): compute the entry score only once the board lists the player and the game's spread and total
    are in; until then mark the row 'pending score'. -> 'frozen' / 'pending' / 'error'. Never scores after tip."""
    from nbaprops.rules import tipoff as T
    try:
        s = score(row)
    except Exception:  # noqa: BLE001
        return "error"
    ready = board_has(row.get("date"), row.get("player")) and not ({"script", "total"} & set(s.get("missing") or []))
    if not ready:
        row.update(score_tier=PENDING, score_flags="pending score: " + ", ".join(
            (["board"] if not board_has(row.get("date"), row.get("player")) else []) + [m for m in s.get("missing") or [] if m in ("script", "total")]))
        return "pending"
    if row.get("tip") and not T.is_open(row["tip"], now=now):
        return "pending"                                   # tipped while pending: never scored (stays paper)
    was = row.get("score_tier") == PENDING
    row.update(score_entry=s["score"], score_tier=s["tier"], score_parts=json.dumps(s["parts"], separators=(",", ":")),
               score_flags=", ".join(s["flags"] + ([f"scored after pending at {_utc_now()}"] if was else [])),
               score_fracs=json.dumps(fracs_for_store(row, s), separators=(",", ":")))
    return "frozen"


def fracs_for_store(row, s):
    """Entry fractions as stored. From v2.5 a part whose data was missing is stored as null, so a missing DvP / form is
    told apart from a real neutral value (DvP 11-20 = 0.3); the score itself still uses the neutral value."""
    from nbaprops.rules import ledger as L
    miss = set(s.get("missing") or []) if L.version_at_least(row, "v2.5") else set()
    return {k: (None if k in miss else round(v, 4)) for k, v in s["fractions"].items()}


def _utc_now():
    import datetime as dt
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def weights_on(date):
    """Sam weights in force when a row dated `date` was scored: the last nightly snapshot before that date, else hand-set."""
    from nbaprops.rules import learns as LR
    ws = [h for h in LR.history() if h["date"] < date and h.get("weights")]
    base = C.SAM_WEIGHTS if date >= C.SAM_WEIGHTS_V2_FROM else C.SAM_WEIGHTS_V1
    return dict(base, **ws[-1]["weights"]) if ws else dict(base)


def learned(row, weights=None):
    """The row's Sam score re-computed with the current learned weights (same frozen inputs, same penalties):
    fractions from score_fracs, or from score_parts / the weights in force on its date. None if never scored."""
    w = weights or active_weights()
    try:
        fr = json.loads(row.get("score_fracs") or "null")
        if fr is None:
            parts, then = json.loads(row.get("score_parts") or "null"), weights_on(row["date"])
            if parts is None:
                return None
            fr = {k: (float(parts.get(k, 0)) / then[k] if then.get(k) else 0.0) for k in then}
    except (ValueError, TypeError):
        return None
    fl = row.get("score_flags") or ""
    s = sum(w[k] * float(fr.get(k, 0)) for k in w) + sum(v for p, v in C.SAM_PENALTIES.items() if p in fl)
    return round(max(0.0, min(100.0, s)), 1)


def graded_n(rows=None) -> int:
    """Graded props with a frozen Sam score (each prop once) -- the sample the v2.2 'under 50' gate waits for."""
    from nbaprops.rules import ledger as L
    rows = L._read(L.LEDGER) if rows is None else rows
    return len({(r["date"], r["player"], r["market"], r["side"], r["line"]) for r in rows
                if r.get("strategy") in L.SAM_KEYS and r.get("score_entry") not in (None, "") and r.get("result") in ("W", "L", "P")})


def rescore_summary(rows=None):
    """Every scored prop (each prop once, its best entry score) re-scored with the current weights:
    {n, changed (tier), crossed (the 50 line), up, down, avg}."""
    from nbaprops.rules import ledger as L
    if rows is None:
        rows = L._read(L.LEDGER)
    best = {}
    for r in rows:
        if r.get("strategy") not in L.SAM_KEYS or r.get("score_entry") in (None, ""):
            continue
        k = (r["date"], r["player"], r["market"], r["side"], r["line"])
        if k not in best or float(r["score_entry"]) > float(best[k]["score_entry"]):
            best[k] = r
    pairs = [(float(r["score_entry"]), learned(r)) for r in best.values()]
    pairs = [(a, b) for a, b in pairs if b is not None]
    if not pairs:
        return {"n": 0}
    return {"n": len(pairs), "changed": sum(tier(a) != tier(b) for a, b in pairs),
            "crossed": sum((a >= 50) != (b >= 50) for a, b in pairs), "up": sum((a < 50) and (b >= 50) for a, b in pairs),
            "down": sum((a >= 50) and (b < 50) for a, b in pairs), "avg": round(sum(b - a for a, b in pairs) / len(pairs), 1)}


def for_paste(date, r, ctx=None):
    """(score, tier) for a pregame screener row (player, market, side, line, odds, ev as a fraction, books): the
    regular Sam score with the paste's EV and books as the edge and quality inputs. (None, '') on any error."""
    row = {"date": date, "player": r["player"], "market": r["market"], "side": r["side"], "line": r["line"],
           "odds": r.get("odds"), "entry_price": r.get("odds"), "entry_ev": r.get("ev"), "sources": r.get("books") or 0}
    try:
        x = score(row, ctx=ctx)
        return x["score"], x["tier"]
    except Exception:  # noqa: BLE001
        return None, ""
