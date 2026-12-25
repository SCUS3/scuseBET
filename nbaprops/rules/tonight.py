"""Tonight's bets: the only list meant to be bet. The union of BETs (Unabated EV >= +2% and CrazyNinja worst case > 0;
a BET logged while CNO was down is kept and flagged), alt BETs (alt ladder) and Your-rule props (CNO +EV and BettingPros
agrees). Each prop (player, market, side, line) is listed once with the LARGEST qualifying ¼K stake (never summed), then
the 1.5u-per-player and 3.5u-per-game caps are applied across the whole list. Every other record stays a paper record.
"""
from __future__ import annotations

import os

from nbaprops import config as C
from nbaprops.rules import ledger as L
from nbaprops.sources.rotowire import norm

SOURCES = {"bet_agree": "BET", "bet_only": "BET", "alt_mkt": "Alt BET", "alt_proj": "Alt BET", "my_rule": "Your rule",
           "triple": "Triple green", "cno_scr": "CNO screener"}
GATE_ON_ENTRY_FROM = "2026-12-14"                       # owner, 12/14: under-50 gate on the Sam score frozen at entry
V22 = "2026-11-28"                                      # v2.2: CNO screener in, Triple green out (merged into Your rule)


def sources_for(date: str) -> dict:
    """The records that feed Tonight's bets on a slate date (rule versions never re-decide a past night)."""
    if date >= V22:
        return {k: v for k, v in SOURCES.items() if k != "triple"}
    return {k: v for k, v in SOURCES.items() if k != "cno_scr"}


def sam_gate_on(date: str) -> bool:
    """Is 'under 50 = paper only' in force? Always before v2.2; from v2.2 only once SAM_GATE_MIN_N graded scored props exist."""
    if date < V22 or date >= C.SAM_GATE_FROM:            # owner, 12/05: from the 12/05 slate, under 50 is always paper
        return True
    from nbaprops.pricing import samscore as SS
    return SS.graded_n() >= C.SAM_GATE_MIN_N


def _dec_path(date):
    return os.path.join(L.HERE, "history", date, f"tonight_scores_{date}.json")


def load_decisions(date):
    """{player|market|side|line: Sam score the list used} -- written while each game is open, frozen at its tip."""
    import json
    try:
        return json.load(open(_dec_path(date)))
    except (OSError, ValueError):
        return {}


def save_decisions(date, dec):
    import json
    os.makedirs(os.path.dirname(_dec_path(date)), exist_ok=True)
    json.dump(dec, open(_dec_path(date), "w"), indent=1)


def candidates(date: str, led: list[dict] | None = None) -> list[dict]:
    """One item per prop (player, market, side, line) from the betting records, at its largest qualifying ¼K stake."""
    from nbaprops.app import value as V
    src = sources_for(date)
    rows = [r for r in (L._read(L.LEDGER) if led is None else led) if r["date"] == date and r["strategy"] in src
            and (L._num(r.get("kelly_u")) or 0) > 0 and not r.get("hold_reprice")]   # held: price not yet re-confirmed
    groups: dict = {}
    for r in rows:
        groups.setdefault((norm(r["player"]), r["market"], r["side"], L._num(r["line"])), []).append(r)
    key = V.game_resolver(rows)
    out = []
    for g in groups.values():
        pool = [r for r in g if r.get("reentry")] or g          # a re-entry (Sam 50+ later) replaces the paper entry
        best = max(pool, key=lambda r: (r.get("pulled_at") or "", L._num(r["kelly_u"]))) if pool is not g else \
            max(g, key=lambda r: L._num(r["kelly_u"]))
        recs = sorted({SOURCES[r["strategy"]] for r in g}, key=["BET", "Alt BET", "Your rule", "CNO screener", "Triple green"].index)
        ev = L._num(best.get("entry_ev") or best.get("oa_ev"))
        last = max([t for t in (best.get("entry_at") or best.get("pulled_at"), best.get("latest_at")) if t] or [""])
        out.append({"player": best["player"], "team": best.get("team"), "market": best["market"], "side": best["side"],
                    "line": L._num(best["line"]), "price": L._num(best.get("entry_price") or best.get("odds")), "ev": ev,
                    "sources": int(L._num(best.get("entry_sources") or best.get("sources")) or 0), "price_at": last,
                    "entry_at": best.get("entry_at") or best.get("pulled_at"),
                    "price_now": L._num(best.get("latest_price")), "line_now": L._num(best.get("latest_fd_line")),
                    "fair_entry": L._num(best.get("entry_fair") or best.get("oa_fair")), "fair_now": L._num(best.get("latest_fair")),
                    "bp_agrees": (best.get("proj_tag") or "") in ("agrees", "lean agrees"), "dvp_tag": best.get("dvp_tag"),
                    "stake_raw": L._num(best["kelly_u"]), "stake": L._num(best["kelly_u"]), "records": recs,
                    "from": SOURCES[best["strategy"]], "tip": best.get("tip"), "event_id": best.get("event_id"),
                    "game": key(best), "flags": "no CNO check" if any(r.get("cno_flag") for r in g if r["strategy"] in ("bet_agree", "bet_only")) else "",
                    "held": "", "case": "", "rows": g, "reentry": bool(best.get("reentry")), "best": best})
    return out


LIVE_SRC = {"rule": "Your rule (live)", "scr": "CNO screener (live)"}


def _listed_path(date):
    return os.path.join(L.HERE, "history", date, f"live_bets_listed_{date}.json")


def load_listed(date) -> dict:
    """{player|market|side|line: {stake, at, score}} - every live bet as it was LISTED (frozen: a later rule or weight
    change never removes a listed bet from the record; owner, 11/30)."""
    import json
    try:
        return json.load(open(_listed_path(date)))
    except (OSError, ValueError):
        return {}


def _removed_path(date):
    return _listed_path(date).replace("live_bets_listed", "removed_by_owner")


def load_removed(date) -> dict:
    """{player|market|side|line: removed-at} - bets the owner took off Tonight's bets (owner, 12/02: "remove maluach and
    sabonis"); held at 0u. Only before the game starts: a bet already in play stays as listed."""
    import json
    try:
        return json.load(open(_removed_path(date)))
    except (OSError, ValueError):
        return {}


def remove(date, player, market, side, line):
    """Take a bet off Tonight's bets (before its game starts)."""
    import json
    cur = load_removed(date)
    cur[f"{player}|{market}|{side}|{float(line):g}"] = L.utc_now()
    os.makedirs(os.path.dirname(_removed_path(date)), exist_ok=True)
    json.dump(cur, open(_removed_path(date), "w"), indent=1)
    return cur


def _pre_path(date):
    return _listed_path(date).replace("live_bets_listed", "pregame_stakes")


def load_pre(date) -> dict:
    """{player|market|side|line: stake} - each pregame bet's final stake (after every cap) at the last build before its
    game started; a started game's bet keeps that stake (owner, 12/01)."""
    import json
    try:
        return json.load(open(_pre_path(date)))
    except (OSError, ValueError):
        return {}


def _save_pre(date, items, now=None):
    import json
    from nbaprops.app import props as _P
    from nbaprops.rules import tipoff as T
    if date != _P.eastern_today():
        return
    cur = load_pre(date)
    for x in items:
        if not x.get("live") and (not x.get("tip") or T.is_open(x["tip"], now=now)):
            cur[f"{x['player']}|{x['market']}|{x['side']}|{x['line']:g}"] = 0.0 if x.get("held") else x.get("stake") or 0.0
    os.makedirs(os.path.dirname(_pre_path(date)), exist_ok=True)
    json.dump(cur, open(_pre_path(date), "w"), indent=1)


def _save_listed(date, items):
    import json
    from nbaprops.app import props as _P
    if date != _P.eastern_today():
        return
    cur = load_listed(date)
    for x in items:
        if x.get("live") and (x.get("stake") or 0) > 0:
            if not (x.get("live_row") or {}).get("at"):
                continue
            k = f"{x['player']}|{x['market']}|{x['side']}|{x['line']:g}"
            if k in cur:                                # frozen at first listing: later builds never resize it
                continue
            cur[k] = {"first_listed": L.utc_now(), "stake": x["stake"], "at": x["live_row"]["at"],
                                                                              "score": x.get("score")}
    os.makedirs(os.path.dirname(_listed_path(date)), exist_ok=True)
    json.dump(cur, open(_listed_path(date), "w"), indent=1)


def live_candidates(date: str) -> list[dict]:
    """Live rows that meet Your rule or the CNO screener at the live price (owner, 11/29: "the only way to get EV is live
    when I paste"), with CrazyNinja EV of LIVE_BET_MIN_EV+ and a live Sam score of LIVE_BET_MIN_SAM+ (B or better) at the
    latest qualifying paste. Each prop once at that paste's price, fair and EV, ¼K stake; graded at that price.
    Game key from the pregame board, so pregame and live bets share the per-game cap."""
    from nbaprops.rules import livepastes as LP
    try:                                               # owner, 12/05: from the 12/05 slate, live rows stay on paper until 30
        if (date >= C.LIVE_FORWARD_FROM and LP.qualified_record(forward_only=not C.LIVE_GATE_COUNTS_BACKFILL)["n"]
                < C.LIVE_BET_MIN_N):                   # graded qualifiers (backfilled rows count: owner, 12/05 evening)
            return []                                  # (earlier slates keep the rule they were staked under)
    except Exception:  # noqa: BLE001
        return []
    if date < C.LIVE_IN_TONIGHT:
        return []
    from nbaprops.app import value as V
    from nbaprops.rules import livepastes as LP
    first, latest = LP.algo_rows(date), LP.algo_rows(date, latest=True)
    board = {}
    try:
        import csv
        for b in csv.DictReader(open(os.path.join(L.HERE, f"bp_props_{date}.csv"))):
            board.setdefault(norm(b["player"]), b)
    except OSError:
        pass
    cap = V.bet_cap()[0]
    groups: dict = {}
    for k in LIVE_SRC:
        for r in first.get(k) or []:
            groups.setdefault((norm(r["player"]), r["market"], r["side"], L._num(r["line"])), []).append((k, r))
    lat: dict = {}                                       # the most recent paste of each prop across both algorithms
    for k in LIVE_SRC:
        for r in latest.get(k) or []:
            kk = (norm(r["player"]), r["market"], r["side"], L._num(r["line"]))
            if kk not in lat or r["at"] > lat[kk]["at"]:
                lat[kk] = r
    for r in LP.read(date):                              # a newer paste that no longer qualifies anywhere still wins
        kk = (norm(r["player"]), r["market"], r["side"], L._num(r["line"]))
        if kk in lat and r["at"] > lat[kk]["at"]:
            lat[kk] = r
    out = []
    for key, g in groups.items():
        r = lat.get(key) or min((x[1] for x in g), key=lambda r: r["at"])   # the latest qualifying paste: the price you can get
        fair, odds = LP.fair_prob(r.get("fair")), L._num(r.get("odds"))
        if not fair or odds is None or (LP.ev_pct(r) or 0) / 100 < C.LIVE_BET_MIN_EV:
            continue
        if (LP.live_sam(r)[0] or 0) < C.LIVE_BET_MIN_SAM:
            continue
        stake = V.bet_kelly(fair, odds, cap)
        if stake <= 0:
            continue
        b = board.get(key[0]) or {}
        t, d = LP.tags(r)
        now_r = lat.get(key) or r
        out.append({"player": r["player"], "team": b.get("team"), "market": r["market"], "side": r["side"], "line": key[3],
                    "price": odds, "ev": (LP.ev_pct(r) or 0) / 100, "sources": int(L._num(r.get("books")) or 0),
                    "price_at": r["at"], "entry_at": r["at"], "price_now": L._num(now_r.get("odds")), "line_now": key[3],
                    "fair_entry": fair, "fair_now": LP.fair_prob(now_r.get("fair")),
                    "bp_agrees": t in ("agrees", "lean agrees"), "dvp_tag": d, "stake_raw": stake, "stake": stake,
                    "records": sorted({LIVE_SRC[k] for k, _ in g}), "from": LIVE_SRC[g[0][0]], "tip": r["at"],
                    "event_id": b.get("event_id") or "", "game": str(b.get("event_id") or "").split(".")[0] or f"live:{r.get('game')}",
                    "flags": "live", "held": "", "case": "", "rows": [], "live": True, "live_row": now_r, "live_first": r,
                    "clock": now_r.get("clock") or "", "live_now": now_r.get("live_now")})
    return out


def _now_eff(x, now):
    """Decision time for a prop: now, but never past its tip (so a past slate decides the same way it did pregame)."""
    from nbaprops.rules import tipoff as T
    return min(now, T._t(x["tip"])) if x.get("tip") else now


def outlier(x, now) -> bool:
    """Sanity gate: entry EV above OUTLIER_EV needs OUTLIER_MIN_SOURCES sources AND a price no older than
    OUTLIER_MAX_AGE_MIN at decision time."""
    from nbaprops.rules import tipoff as T
    if x.get("live") and (x.get("ev") or 0) > C.LIVE_STALE_EV:
        return True                                     # live: a price this far off is a lagging FanDuel line, not an edge
    if (x.get("ev") or 0) <= C.OUTLIER_EV:
        return False
    if (x.get("sources") or 0) < C.OUTLIER_MIN_SOURCES or not x.get("price_at"):
        return True
    return (_now_eff(x, now) - T._t(x["price_at"])).total_seconds() > 60 * C.OUTLIER_MAX_AGE_MIN


def _strength(x, other):
    return ((x.get("ev") or 0) > (other.get("ev") or 0)) + bool(x.get("bp_agrees")) + (x.get("dvp_tag") == "helps")


PRICE_MAX_AGE_MIN = 60


def current_price(b, now_iso):
    """(FanDuel price, fair, at) for a ledger row's prop: the freshest of the ledger's latest_* and today's Unabated / CNO
    stores, only if seen in the last PRICE_MAX_AGE_MIN minutes; (None, None, None) otherwise."""
    import datetime as dt
    import json
    from nbaprops.app import value as V
    from nbaprops.rules import screener as S
    k = f"{b['player']}|{b['market']}|{b['side']}|{float(b['line']):g}"
    cands = [(b.get("latest_at"), b.get("latest_price"), b.get("latest_fair"))]
    try:
        e = json.load(open(V.ua_store_path(b["date"]))).get(k) or {}
        cands.append((e.get("at"), e.get("price"), e.get("fair")))
    except (OSError, ValueError):
        pass
    e = S.store(b["date"]).get(k) or {}
    cands.append((e.get("last_seen"), e.get("odds"), e.get("fair")))

    def t(x):
        return dt.datetime.strptime(str(x)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.UTC)
    now = t(now_iso)
    ok = [(t(a), L._num(p), L._num(f)) for a, p, f in cands if a and L._num(p) is not None and L._num(f) is not None]
    ok = [c for c in ok if (now - c[0]).total_seconds() <= PRICE_MAX_AGE_MIN * 60]
    if not ok:
        return None, None, None
    a, p, f = max(ok)
    return p, f, a


AVAILABLE_MAX_AGE_MIN = 60     # a price older than this isn't shown as available


def available_now(items, now=None) -> list[dict]:
    """Owner, 12/25: Tonight's bets you can still get right now. Staked props whose game is still open (or a live add),
    at FanDuel's same line, with a price seen in the last AVAILABLE_MAX_AGE_MIN minutes that is still +EV on the fair.
    -> [{**item, price_live, ev_live, seen_at}] best EV first. Display only: never changes a stake or a record."""
    import datetime as dt
    from nbaprops.rules import tipoff as TO
    now = now or dt.datetime.now(dt.UTC)

    def t(x):
        return dt.datetime.strptime(str(x)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.UTC)
    out = []
    for x in items:
        if (x.get("stake") or 0) <= 0:
            continue
        if not x.get("live") and not TO.is_open(x.get("tip"), now=now):
            continue
        p = x.get("price_now") if x.get("price_now") is not None else x.get("price")
        f = x.get("fair_now") if x.get("fair_now") is not None else x.get("fair_entry")
        if p is None or not f or (x.get("line_now") is not None and x["line_now"] != x["line"]):
            continue
        seen = x.get("price_at")
        if not seen or (now - t(seen)).total_seconds() > AVAILABLE_MAX_AGE_MIN * 60:
            continue
        dec = 1 + (p / 100 if p > 0 else 100 / -p)
        ev = f * dec - 1
        if ev > 0:
            out.append(dict(x, price_live=p, ev_live=ev, seen_at=seen))
    return sorted(out, key=lambda x: -x["ev_live"])


def reentry_why(x, now_iso):
    """Why a paper prop can't be logged again right now: 'no fresh price for re-entry' / 'no edge at FanDuel's current
    price (P)'; '' when it can."""
    price, fair, _ = current_price(x["best"], now_iso)
    if price is None or fair is None:
        return f"no fresh FanDuel price for re-entry (none in the last {PRICE_MAX_AGE_MIN} min)"
    d = 1 + (price / 100 if price > 0 else 100 / -price)
    if fair * d - 1 <= 0:
        return f"no edge at FanDuel's current price ({price:+g}, EV {100 * (fair * d - 1):+.1f}%)"
    return ""


def reentry_row(x, s_now, now_iso):
    """A new ledger entry for a paper prop whose current Sam clears today's gate: logged at this time and FanDuel's
    current price (owner, 12/14). None if there's no fresh price / fair or no edge at the current price."""
    from nbaprops.app import value as V
    b = x["best"]
    price, fair, at = current_price(b, now_iso)
    if price is None or fair is None:
        return None
    d = 1 + (price / 100 if price > 0 else 100 / -price)
    k = (fair * d - 1) / (d - 1) / 4 * 100
    if k <= 0:
        return None
    cap = C.ALT_CAP if b["strategy"].startswith("alt_") else V.bet_cap()[0]
    keep = {k_: b.get(k_) for k_ in ("date", "tip", "strategy", "player", "team", "market", "side", "line", "event_id",
                                     "fair_src", "proj_tag", "proj_note", "bp_proj_raw", "bp_proj_cal", "dvp_tag", "dvp",
                                     "rule_version", "src_names", "exch_led")}
    ev = fair * d - 1
    return dict(keep, rule_version=L.CURRENT_VERSION, pulled_at=now_iso, odds=price, oa_fair=fair, oa_ev=round(ev, 4), our_prob=fair, nv_prob=fair,
                sources=b.get("latest_sources") or b.get("entry_sources") or b.get("sources"),
                kelly_u=round(min(k, cap), 2), entry_at=now_iso, entry_fd_line=b.get("latest_fd_line") or b.get("line"),
                entry_price=price, entry_fair=fair, entry_ev=round(ev, 4),
                entry_sources=b.get("latest_sources") or b.get("entry_sources") or b.get("sources"),
                score_entry=s_now["score"], score_tier=s_now["tier"], reentry="1",
                cap_note=f"re-entry: Sam {s_now['score']:g} at {now_iso} (paper entry Sam {x['score_entry']:g})")


def build(date: str, led: list[dict] | None = None, now=None, _again=True, write=True) -> list[dict]:
    """Every candidate prop, biggest stake first; held-out props keep stake 0 and a 'held' reason (outlier EV, both
    sides +EV, re-checked other side). Order: sanity gate -> both-sides resolution -> per-player/per-game caps ->
    nightly cap (NIGHT_CAP, proportional). Reads the ledger and the conflicts file only (no API calls)."""
    import datetime as dt
    from nbaprops.app import value as V
    from nbaprops.rules import conflicts as CF
    from nbaprops.rules import tipoff as T
    now = now or dt.datetime.now(dt.UTC)
    out = candidates(date, led)
    try:                                               # a player RotoWire lists as Out is never on the list (owner, 11/30)
        _rw = {norm(p["name"]): (p.get("status") or "").strip().lower() for p in (L.load_rotowire(date) or [])}
    except Exception:  # noqa: BLE001
        _rw = {}
    _out_names = {k for k, v in _rw.items() if v == "out"}
    pre_keys = {(norm(x["player"]), x["market"], x["side"], x["line"]) for x in out}
    try:
        out += [x for x in live_candidates(date) if (norm(x["player"]), x["market"], x["side"], x["line"]) not in pre_keys]
    except Exception:  # noqa: BLE001
        pass
    _removed = {(norm(k.split("|")[0]),) + tuple(k.split("|")[1:3]) + (float(k.split("|")[3]),) for k in load_removed(date)}
    for x in out:
        if norm(x["player"]) in _out_names:
            x["held"] = "player out (RotoWire)"
            continue
        if (norm(x["player"]), x["market"], x["side"], float(x["line"])) in _removed:
            x["held"] = "removed by owner (before tip)"
            continue
        if outlier(x, now):
            x["held"] = f"check: outlier EV ({100 * x['ev']:.1f}%, {x['sources']} sources)"
            continue
        if x.get("from") == "Alt BET" and x.get("dvp_tag") == "hurts":     # owner, 12/14: like Longshots
            x["held"] = "paper: alt rung, DvP hurts the side"
    both, contra = CF.find(out)
    st = CF.load(date)
    for o, u in both:
        e = st.get(CF.key(o["player"], o["market"], o["line"])) or {}
        case = e.get("case")
        if case == "re-checked":
            for x in (o, u):
                if x["side"] == e.get("kept_side"):
                    x["case"] = "re-checked"
                elif not x["held"]:
                    x["held"] = "both sides +EV: re-checked, this side not +EV"
        elif case == "data error":
            for x in (o, u):
                x["held"], x["case"] = "both sides +EV: data error (" + e.get("cause", "") + ")", "data error"
        else:
            near = all(x.get("tip") and _now_eff(x, now) >= T._t(x["tip"]) - dt.timedelta(minutes=C.UNVERIFIED_BEFORE_TIP_MIN)
                       for x in (o, u))
            if near:                                    # never re-priced before tip: stronger side at half stake
                keep, drop = (o, u) if (_strength(o, u), o.get("ev") or 0) >= (_strength(u, o), u.get("ev") or 0) else (u, o)
                keep["case"], keep["stake"] = "unverified", round(keep["stake"] / 2, 2)
                drop["held"] = drop["held"] or "both sides +EV: unverified, other side kept"
            else:
                for x in (o, u):
                    x["held"] = x["held"] or "both sides +EV: re-checking at the next scan"
    sam = date >= L.SAM_START
    if sam:                                             # v2.1: latest Sam score on every prop; under 50 = paper only
        from nbaprops.pricing import samscore as SS
        try:
            ctx = SS.stores(date)
        except Exception:  # noqa: BLE001
            ctx = ({}, {})
        from nbaprops.app import props as _P
        past = date < _P.eastern_today()                # later weight changes never re-decide a past night
        dec = load_decisions(date)
        dec0 = dict(dec)
        if not past:
            dec["_gate"] = sam_gate_on(date)                # frozen with the night's decisions (past nights keep theirs)
        gate = bool(dec.get("_gate", date < V22 or sam_gate_on(date)))
        new_rows = []
        for x in out:
            if x.get("live"):                          # live rows: the live Sam score (frozen once the paste is in)
                from nbaprops.rules import livepastes as LP
                sc, tr = LP.live_sam(x["live_row"])
                x.update(score=sc, tier=tr or "", score_entry=sc)
                if tr == "paper" and not x["held"] and gate:
                    x["held"] = f"Bench: live Sam score {sc:g} (under 50)"
                continue
            best = x.get("best") or max(x["rows"], key=lambda r: L._num(r["kelly_u"]))
            try:
                s = SS.score(best, latest=True, unverified=x["case"] == "unverified", ctx=ctx)
            except Exception:  # noqa: BLE001
                s = None
            if s:
                x.update(score=s["score"], tier=s["tier"], score_parts=s["parts"], score_flags=s["flags"],
                         score_entry=L._num(best.get("score_entry")))
                kd = f"{x['player']}|{x['market']}|{x['side']}|{x['line']:g}"
                open_now = not x.get("tip") or T.is_open(x["tip"])
                if open_now and not past:
                    dec[kd] = s["score"]                        # the score the list uses, updated until this game tips
                elif kd in dec:                                 # tipped / past: the score it was decided on at tip
                    x["score"], x["tier"] = dec[kd], SS.tier(dec[kd])
                elif past and x["score_entry"] is not None:     # no saved decision: the score frozen at logging
                    x["score"], x["tier"] = x["score_entry"], SS.tier(x["score_entry"])
                fz = x["score_entry"]                           # owner, 12/14: the gate uses the score frozen at entry
                if fz is None and best.get("score_tier") == "pending" and not x["held"]:
                    x["held"] = "pending score: " + (best.get("score_flags") or "").replace("pending score: ", "") + " not in yet"
                elif fz is not None and date >= GATE_ON_ENTRY_FROM:
                    smin = L.stake_min(best)                    # v2.5: 40; rows logged under earlier rules: 50
                    ver = L.rule_version(best)
                    now_min = L.stake_min(L.CURRENT_VERSION)
                    x["tier"] = SS.tier(fz, ver)
                    if fz < smin and not x["held"] and gate:   # 12/14: the reason names the rule in force
                        if ver == L.CURRENT_VERSION or not (open_now and not past):
                            x["held"] = f"entry Sam {fz:g} under {smin:g} ({ver})"
                        elif s["score"] < now_min:
                            x["held"] = (f"entry Sam {fz:g} under {smin:g} ({ver} entry); now {s['score']:g}, under "
                                         f"{now_min:g} for a {L.CURRENT_VERSION} re-entry")
                        else:
                            x["held"] = (f"entry Sam {fz:g} under {smin:g} ({ver} entry); {L.CURRENT_VERSION} re-entry "
                                         f"blocked: {reentry_why(x, L.utc_now()) or 'pending'}")
                    if (open_now and not past and fz < smin and s["score"] >= L.stake_min(L.CURRENT_VERSION)
                            and not x.get("reentry") and _again and write):
                        r_new = reentry_row(x, s, L.utc_now())
                        if r_new:
                            new_rows.append(r_new)
                elif x["tier"] == "paper" and not x["held"] and gate:
                    x["held"] = f"Bench: Sam score {x['score']:g} (under 50)"
        if new_rows:                                    # log the re-entries, then rebuild once so they replace the paper rows
            led_all = L._read(L.LEDGER)
            L._write(L.LEDGER, led_all + new_rows, L.LEDGER_FIELDS)
            if sam and dec != dec0:
                save_decisions(date, dec)
            return build(date, None, now, _again=False)
    if sam and dec != dec0 and write:
        save_decisions(date, dec)
    for o, u in contra:
        o["flags"] = ", ".join(f for f in (o["flags"], f"contradicts {u['side'][0]}{u['line']:g}") if f)
        u["flags"] = ", ".join(f for f in (u["flags"], f"contradicts {o['side'][0]}{o['line']:g}") if f)
    act = [x for x in out if not x["held"]]
    listed_now = load_listed(date)

    def _key(x):
        return f"{x['player']}|{x['market']}|{x['side']}|{x['line']:g}"

    def _locked(x):                                    # a bet already in play never changes size later (owner, 12/01)
        if x.get("live"):
            return _key(x) in listed_now
        return bool(x.get("tip")) and not T.is_open(x["tip"], now=now)
    pre_open = [x for x in act if not x.get("live") and not _locked(x)]
    pre_locked = [x for x in act if not x.get("live") and _locked(x)]
    cands = [{"player": norm(x["player"]), "game": x["game"], "ev": x["ev"] or 0, "stake": x["stake"]} for x in pre_locked + pre_open]
    V.apply_exposure(cands, [], lambda r: r["game"])  # pregame bets: the caps as they were before tip
    for x, c in zip(pre_locked + pre_open, cands):
        x["stake"], x["cap"] = round(c["stake"], 2), c["cap"]
    pre_snap = load_pre(date)
    for x in pre_locked:                               # started: the stake it had at the last build before tip
        if _key(x) in pre_snap:
            x["stake"] = pre_snap[_key(x)]
            if x["stake"] <= 0:
                x["held"] = "trimmed: nightly cap (before tip)"
    live_locked = [x for x in act if x.get("live") and _locked(x)]
    for x in live_locked:                              # live bets keep the stake they were listed at
        x["stake"], x["cap"] = listed_now[_key(x)]["stake"], x.get("cap") or ""
    used_p, used_g = {}, {}
    for x in pre_locked + pre_open + live_locked:
        used_p[norm(x["player"])] = used_p.get(norm(x["player"]), 0) + x["stake"]
        used_g[x["game"]] = used_g.get(x["game"], 0) + x["stake"]
    room = C.night_cap(date) - sum(x["stake"] for x in pre_locked + live_locked)
    for x in sorted([x for x in act if x.get("live") and not _locked(x)], key=lambda x: -(x.get("score") or 0)):
        p_, g_ = norm(x["player"]), x["game"]       # new live bets: only the room left under each cap
        fit = min(x["stake"], C.PLAYER_CAP - used_p.get(p_, 0), C.GAME_CAP - used_g.get(g_, 0), max(room, 0))
        fit = max(round(fit, 2), 0.0)
        if fit < x["stake"]:
            x["cap"] = ", ".join(c for c in (x.get("cap"), "fit to the room left under the caps") if c)
        x["stake"] = fit
        if fit <= 0:
            x["held"] = "no room left under the player / game / nightly caps"
        used_p[p_] = used_p.get(p_, 0) + fit
        used_g[g_] = used_g.get(g_, 0) + fit
        room -= fit
    total = sum(x["stake"] for x in act if not x["held"])
    if total > C.night_cap(date) and sam:                    # v2.1: trim the lowest scores first (C before B before A), only
        excess = round(total - C.night_cap(date), 2)         # among bets not yet locked in (game not started / not yet listed)
        for x in sorted([x for x in act if not _locked(x)], key=lambda x: (x.get("score") or 0, -(x.get("ev") or 0))):
            if excess <= 0:
                break
            cut = min(x["stake"], excess)
            x["stake_capped"] = x["stake"]
            x["stake"] = round(x["stake"] - cut, 2)
            excess = round(excess - cut, 2)
            x["cap"] = ", ".join(c for c in (x.get("cap"), "trimmed: nightly cap") if c)
            if x["stake"] <= 0:
                x["held"] = "trimmed: nightly cap (lowest Sam score first)"
    elif total > C.night_cap(date):
        f = C.night_cap(date) / total
        for x in act:
            x["stake_capped"] = x["stake"]
            x["stake"] = int(x["stake"] * f * 100) / 100
            x["cap"] = ", ".join(c for c in (x.get("cap"), "scaled: nightly cap") if c)
    for x in out:
        if x["held"]:
            x["stake"] = 0.0
    try:
        if write:                                      # write=False: a read-only view (the status file)
            _save_listed(date, out)
            _save_pre(date, out, now)
    except Exception:  # noqa: BLE001
        pass
    live = [x for x in out if x["stake"] > 0]
    live.sort(key=(lambda x: (-(x.get("score") or 0), -x["stake"])) if sam else (lambda x: (-x["stake"], -(x["ev"] or 0))))
    return live + [x for x in out if x["stake"] <= 0]


def totals(items):
    """(total staked, total before the nightly cap, capped?) -- scaled (v2) or trimmed lowest score first (v2.1)."""
    act = [x for x in items if x["stake"] > 0 or "stake_capped" in x]      # trimmed-to-zero props count in the pre-cap total
    pre = sum(x.get("stake_capped", x["stake"]) for x in act)
    return round(sum(x["stake"] for x in act), 2), round(pre, 2), any("stake_capped" in x for x in act)


def record_rows(version: str | None = None) -> tuple[list[dict], list]:
    """Graded 'Tonight's bets' plays across every slate: one synthetic row per listed prop, at the CAPPED stake.
    Result and flat units come from the prop's ledger row (all its records share one result); ¼K profit = flat profit per
    1u x capped stake; CLV from that row. Only plays counted for their record (logged before tip) count. -> (rows, clvs)."""
    led = L._read(L.LEDGER)
    counted, clv = L.counted_flags(led)
    ok = {id(r): (c, v) for r, c, v in zip(led, counted, clv)}
    out, clvs = [], []
    for date in sorted({r["date"] for r in led if r["strategy"] in sources_for(r["date"])}):
        for x in build(date, led):
            if x.get("live"):
                continue                                   # live bets: graded from the live log below
            best = max(x["rows"], key=lambda r: L._num(r["kelly_u"]))
            c, v = ok.get(id(best), (False, None))
            if not c or best.get("result") not in ("W", "L", "P") or (version and not L.in_version(best, version)):
                continue
            pu = L._num(best.get("profit_u")) or 0.0
            held = ("outlier" if x["held"].startswith("check: outlier") else "data error" if x["case"] == "data error" else
                    "paper" if x["held"].startswith(("paper only", "Bench")) else "trimmed" if x["held"].startswith("trimmed") else
                    "removed" if x["held"].startswith("removed by owner") else "other side" if x["held"] else "")
            out.append(dict(best, strategy="tonight", kelly_u=x["stake"], profit_kelly=round(pu * x["stake"], 4),
                            tn_case=x["case"], tn_held=held))
            clvs.append(v)
    led_dates = {r["date"] for r in led}                  # live bets belong to a slate in this ledger (sims/tests use their own)
    for date in sorted({r["date"] for r in __import__("nbaprops.rules.livepastes", fromlist=["read"]).read()
                        if r["date"] >= C.LIVE_IN_TONIGHT and r["date"] in led_dates}):
        from nbaprops.rules import livepastes as LP
        rows_by = {(r["player"], r["market"], r["side"], f"{float(r['line']):g}", r["at"]): r for r in LP.read(date)}
        listed = load_listed(date)                       # frozen: every live bet as listed (incl. ones a later rule drops)
        if not listed:                                   # older nights: as the list stands now
            listed = {f"{x['player']}|{x['market']}|{x['side']}|{x['line']:g}": {"stake": x["stake"], "at": x["live_row"].get("at")}
                      for x in build(date, led) if x.get("live") and x["stake"] > 0 and (x.get("live_row") or {}).get("at")}
        for k, e in listed.items():
            pl, mk, sd, ln = k.split("|")
            r = rows_by.get((pl, mk, sd, ln, e["at"]))
            if not r or r.get("result") not in ("W", "L", "P") or (version and not L.in_version({"date": date}, version)):
                continue
            pu = L._num(r.get("profit_u")) or 0.0
            out.append({"date": date, "strategy": "tonight", "player": r["player"], "market": r["market"], "side": r["side"],
                        "line": r["line"], "odds": r.get("odds"), "result": r["result"], "profit_u": pu, "kelly_u": e["stake"],
                        "profit_kelly": round(pu * e["stake"], 4), "tn_case": "live", "tn_held": "",
                        "our_prob": LiveFair(r), "nv_prob": LiveFair(r),
                        # carried for the public site / history (12/04: Bam 12/3 showed a W with no final stat)
                        "actual": r.get("actual"), "entry_at": r.get("at"), "entry_price": r.get("odds"),
                        "entry_fair": LiveFair(r), "clv_ev": r.get("clv_ev"), "books": r.get("books")})
            clvs.append(None)                              # live CLV is in the live log (different basis); not mixed in here
    return out, clvs


def LiveFair(r):                                          # noqa: N802 - small helper for record rows
    from nbaprops.rules import livepastes as LP
    return LP.fair_prob(r.get("fair"))


def payload(date: str) -> list[dict]:
    """JSON-safe rows for the note and dashboard: game status, BettingPros projection (dot, number, gap) and side-aware DvP."""
    from nbaprops.pricing import projctx as P
    from nbaprops.rules import tipoff as T
    res = []
    for x in build(date):
        y = {k: v for k, v in x.items() if k != "rows"}
        try:
            c = P.context(date, x["player"], x["market"], x["side"], x["line"])
            y.update(bp_tag=c["tag"], bp_proj=c["proj"], bp_gap=c["gap"], bp_note=c["text"])
        except Exception:  # noqa: BLE001
            y.update(bp_tag="none", bp_proj=None, bp_gap=None, bp_note="")
        try:
            d = P.dvp_of(date, x["player"], x["market"])
            y.update(dvp=d, dvp_tag=P.dvp_effect(x["side"], d) if d is not None else None)
        except Exception:  # noqa: BLE001
            y.update(dvp=None, dvp_tag=None)
        if x.get("live"):
            y = {k: v for k, v in y.items() if k not in ("live_row", "live_first")}
            y["status"] = "live" + (f" ({x['clock']})" if x.get("clock") else "")
            res.append(y)
            continue
        try:
            y["status"] = "open" if not x.get("tip") or T.is_open(x["tip"], [x.get("team")] if x.get("team") else None) else "started"
        except Exception:  # noqa: BLE001
            y["status"] = ""
        res.append(y)
    return res
