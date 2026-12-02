"""Tonight's bets, checked against the CURRENT box score (owner, 11/30: "pull up the box score for each before the final
rating"). For every staked prop: the stat now vs. the line, clock, score margin, fouls, minutes (ESPN, free), BettingPros'
pregame projection with its dot (🟢 on the bet's side of the line, 🔴 against), DvP with its dot (🟢 helps the side, 🔴 hurts),
and the live Sam score re-computed from that state at the prop's latest pasted price. Pregame props whose game hasn't started show
'not started'. Display only: stakes and records are not changed here.

    python3 -m nbaprops.rules.betsnow [--date YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import datetime as dt
from zoneinfo import ZoneInfo

from nbaprops.sources.rotowire import norm

ET = ZoneInfo("America/New_York")


def rows(date):
    from nbaprops.rules import halftime as H
    from nbaprops.rules import livepastes as LP
    from nbaprops.rules import screener as S
    from nbaprops.rules import tonight as T
    stats = S.live_stats(date)                              # {name key: (live box, game)} for games under way
    finals = {}
    for g in H.games(date):
        if g["status"] == "STATUS_FINAL":
            for k, p in H.half_box(g["id"]).items():
                finals[k] = (p, g)
    names = S.names_map(date)
    from nbaprops.pricing import projctx as P
    listed = T.load_listed(date)
    try:                                                    # pregame bets: first sighting in the ledger
        from nbaprops.rules import ledger as _L
        first_led = {}
        for r0 in _L._read(_L.LEDGER):
            if r0["date"] == date and r0.get("entry_at"):
                kk = f"{r0['player']}|{r0['market']}|{r0['side']}|{float(r0['line']):g}"
                first_led[kk] = min(first_led.get(kk, r0["entry_at"]), r0["entry_at"])
    except Exception:  # noqa: BLE001
        first_led = {}
    now_utc = dt.datetime.now(dt.UTC)
    out = []
    for x in T.build(date):
        if (x.get("stake") or 0) <= 0:
            continue
        k = norm(names.get(norm(x["player"]), x["player"]))
        lv = stats.get(k) or finals.get(k)
        kk = f"{x['player']}|{x['market']}|{x['side']}|{x['line']:g}"
        fl = (listed.get(kk) or {}).get("first_listed") or first_led.get(kk)
        new = bool(fl) and (now_utc - dt.datetime.fromisoformat(fl.replace("Z", "+00:00"))).total_seconds() <= 15 * 60
        r = {"new": new, "player": x["player"], "market": x["market"], "side": x["side"], "line": x["line"], "stake": x["stake"],
             "price": x.get("price_now") or x.get("price"), "live": bool(x.get("live")), "sam_then": x.get("score")}
        try:
            c = P.context(date, x["player"], x["market"], x["side"], float(x["line"]))
            r["proj"] = c.get("proj")
            r["proj_dot"] = "🟢" if c["tag"] in ("agrees", "lean agrees") else "🔴" if c["tag"] in ("disagrees", "lean disagrees") else "⚪"
        except Exception:  # noqa: BLE001
            r["proj"], r["proj_dot"] = None, ""
        try:
            r["dvp"] = P.dvp_of(date, x["player"], x["market"])
            r["dvp_dot"] = P.dvp_dot(x["side"], r["dvp"]) or "–"
        except Exception:  # noqa: BLE001
            r["dvp"], r["dvp_dot"] = None, "–"
        if not lv:
            r.update(now=None, status="not started", sam_now=None)
            out.append(r)
            continue
        p, g = lv
        now = sum(p.get(m) or 0 for m in H.PARTS[x["market"]])
        el = LP.elapsed_min(g.get("period"), g.get("detail")) or 0
        done = g.get("status") == "STATUS_FINAL"
        res = ("✅ cashed" if (now > x["line"]) == (x["side"] == "over") else "❌ lost") if done else (
            "✅ cashed" if x["side"] == "over" and now > x["line"] else "❌ lost" if x["side"] == "under" and now > x["line"] else "")
        base = dict(x.get("live_row") or {}, date=date, player=x["player"], market=x["market"], side=x["side"], line=x["line"])
        if not base.get("odds"):
            base.update(odds=x.get("price"), ev=100 * (x.get("ev") or 0), books=x.get("sources"))
        base.update(live_now=now, min=p.get("MIN"), pf=p.get("PF"), margin=g.get("margin"), period=g.get("period"),
                    elapsed=el, live_parts="")
        sc = LP.live_sam(base)[0] if not done else None
        need = (x["line"] + 0.5 - now) if x["side"] == "over" else (x["line"] - now)
        r.update(now=now, need=need, clock=g.get("detail") or "", margin=g.get("margin"), pf=p.get("PF"), min=p.get("MIN"),
                 status=res or ("final" if done else "live"), sam_now=sc, score=" - ".join(f"{t} {v}" for t, v in g.get("score", {}).items()))
        out.append(r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    fmt = lambda v: "–" if v is None else f"{float(v):g}"   # noqa: E731
    for r in rows(ap.parse_args().date):
        if r["now"] is None:
            print(f"{'🆕 ' if r.get('new') else ''}{r['player']}|{r['market']} {r['side'][0]}{r['line']:g}|{r['price']}|{r['stake']}|not started|||||"
                  f"{r.get('proj_dot', '')} {fmt(r.get('proj'))}|{r.get('dvp_dot', '–')}|{r['sam_then']}|")
            continue
        need = (f"needs {r['need']:g}" if r["side"] == "over" else f"{r['need']:g} room") if r["status"] in ("live",) else r["status"]
        print(f"{'🆕 ' if r.get('new') else ''}{r['player']}|{r['market']} {r['side'][0]}{r['line']:g}|{r['price']}|{r['stake']}|{r['now']}|{need}|{r['clock']}|"
              f"{r['score']}|{r['pf']} PF, {r['min']} min|{r.get('proj_dot', '')} {fmt(r.get('proj'))}|{r.get('dvp_dot', '–')}|{r['sam_then']}|"
              f"{'' if r['sam_now'] is None else r['sam_now']}")


if __name__ == "__main__":
    main()
