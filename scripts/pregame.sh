#!/bin/bash
# Scheduled pregame runs (standing approval from the owner; see CLAUDE.md):
#   pregame.sh primary  (1 hour before the day's first tip; started by scripts/firsttip.sh, which launchd runs every
#                        15 min)  The PRIMARY board (owner, 2026-11-30): scrape BettingPros' public cheat sheet headless
#                        (bp_scrape, the scraper's own logged-in profile; no API key requests), FanDuel prices from
#                        SharpAPI (free). If the scrape fails or loads under 95% of the page's own prop total, FALL BACK
#                        to ONE BettingPros API pull (whole daily allowance left, --unfiltered-props). Then ONE Unabated
#                        board call (BETs, alt ladder, Unabated + Proj Model, Steam) with The Odds API as its fallback
#                        (<= 25 credits per ET day), and a note / site rebuild.
#   pregame.sh early    (12 PM ET; firsttip.sh) Early access for the site (owner, 12/01): the same headless scrape (a partial
#                        scrape is still used, never an API fallback), SharpAPI FanDuel prices, ONE free Unabated board call
#                        (--max-credits 0: never The Odds API), rebuild and publish.
#   Both primary and early also scrape BettingPros' public double-double odds page (owner, 12/02) and log the
#                        "Double-double +EV" algorithm (nbaprops.rules.doubledouble; its own record).
#   pregame.sh pull     the old API-first run (manual use / emergencies): API pull + the same board call.
#   pregame.sh prescan  (every 15 min before the 12 PM run, once FanDuel props exist; owner 12/05) ONE free Unabated
#                        call on Unabated's own FanDuel lines (no BettingPros board yet); logs qualifiers like a noon pick.
#   pregame.sh scan     (every 45 min after the primary run until the last tip; firsttip.sh decides) ONE Unabated board
#                        call: the free pregame +EV screen (Unabated consensus + CrazyNinja worst case, logged into every
#                        algorithm like a paste). Never uses The Odds API (--max-credits 0).
#   pregame.sh close    (6:30 PM ET) ONE Unabated call for closing prices / CLV, the RotoWire lineup re-check (flags any
#                        of Tonight's bets whose player or teammate changed status), then a rebuild.
#   After each of those: the free fallback fair (nbaprops/pricing/fallback.py: DraftKings via SharpAPI + Kalshi) for any
#   FanDuel line Unabated couldn't price; display only (Mkt EV on the board, never a BET).
# Nothing runs if there is no slate.
cd /Users/sambucks/Documents/BettingProsAPI || exit 1
PY=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3
mkdir -p logs
D=$(TZ=America/New_York date +%Y-%m-%d)
CAP=100                                   # BettingPros API daily limit (fallback pull uses what is left)
OA_CAP=25                                 # The Odds API: most credits per ET day (500 a month)

api_pull() {
  USED=$("$PY" -c "import json,datetime as d;print(json.load(open('bp_requests.json')).get(d.datetime.now(d.timezone.utc).strftime('%Y-%m-%d'),0))" 2>/dev/null || echo 0)
  LEFT=$((CAP - USED))
  if [ "$LEFT" -ge 10 ]; then
    "$PY" bp_props.py --date "$D" --no-grade --unfiltered-props --max-requests "$LEFT" | tail -4
    # the API often has no FanDuel offer for a market (12/02: no R+A at all): fill FanDuel's lines from SharpAPI (free)
    "$PY" -m nbaprops.sources.sharpapi --date "$D" 2>&1 | tail -1
  else
    echo "BettingPros pull skipped: $USED of the $CAP daily requests already used today (UTC day)."
  fi
}

# The scrape writes the board unscored (placeholder / score / balanced blank); rescore it at once (free, 0 requests) so the
# value run never reads a board with no Proj* flags (12/14: the 6 PM board read as 0 placeholders for 2 minutes).
rescore() {
  [ -f "bp_props_$D.csv" ] && "$PY" bp_props.py --from-csv --date "$D" > /dev/null 2>&1
}

board_call() {
  OA_USED=$("$PY" -c "import json,datetime as d,zoneinfo as z;t=d.datetime.now(z.ZoneInfo('America/New_York')).date();print(sum(c.get('cost',0) for c in json.load(open('odds_credits.json')).get('calls',[]) if d.datetime.fromisoformat(c['at'].replace('Z','+00:00')).astimezone(z.ZoneInfo('America/New_York')).date()==t))" 2>/dev/null || echo "$OA_CAP")
  OA_LEFT=$((OA_CAP - OA_USED)); [ "$OA_LEFT" -lt 0 ] && OA_LEFT=0
  echo "The Odds API: $OA_USED of $OA_CAP credits used today; fallback may spend up to $OA_LEFT."
  "$PY" bp_value.py --date "$D" --board --go --shortlist 20 --budget "$OA_LEFT" --max-credits "$OA_LEFT" | tail -10
}

{
  echo "=== pregame $1 $D ($(date)) ==="
  if [ "$1" = "primary" ]; then
    "$PY" -m nbaprops.sources.bp_scrape --date "$D" --board 2>&1 | grep -vE "^\s+at |^Call log" | tail -4
    RC=${PIPESTATUS[0]}
    rescore                                                                     # flags (Proj*) before any value run reads the board
    "$PY" -m nbaprops.sources.bp_doubledouble --date "$D" 2>&1 | tail -8      # double-double +EV (owner, 12/02)
    if [ "$RC" -ne 0 ]; then
      echo "Scrape not used (exit $RC): BettingPros API pull as the fallback."
      api_pull
    fi
    board_call
  elif [ "$1" = "early" ]; then
    "$PY" -m nbaprops.sources.bp_scrape --date "$D" --board --allow-partial 2>&1 | grep -vE "^\s+at |^Call log" | tail -4
    rescore
    "$PY" -m nbaprops.sources.bp_doubledouble --date "$D" 2>&1 | tail -8      # double-double +EV (owner, 12/02)
    "$PY" bp_value.py --date "$D" --board --go --shortlist 20 --max-credits 0 | tail -6
  elif [ "$1" = "pull" ]; then
    api_pull
    board_call
  elif [ "$1" = "prescan" ]; then
    # owner, 12/05: before the noon scrape, one free Unabated call on its own FanDuel lines; logs qualifiers like any scan
    "$PY" bp_value.py --date "$D" --early-scan --go 2>&1 | grep -E "Early scan|NEW |^  [a-z_]+:|Public site" | tail -12
  elif [ "$1" = "scan" ]; then
    "$PY" bp_value.py --date "$D" --board --go --shortlist 20 --max-credits 0 | grep -E "BET|Daily counts|CrazyNinja|Unabated priced" | tail -8
  elif [ "$1" = "close" ]; then
    "$PY" bp_value.py --date "$D" --close --go | tail -6
    "$PY" -m nbaprops.rules.lineupcheck --date "$D"
  fi
  if [ "$1" != "close" ] && [ -f "bp_props_$D.csv" ]; then
    "$PY" -m nbaprops.pricing.fallback --date "$D" | tail -1     # free DK / Kalshi fair for lines Unabated can't price
  fi
  [ -f "bp_props_$D.csv" ] && "$PY" bp_props.py --from-csv --date "$D" | tail -1
  "$PY" bp_site.py --publish | tail -1
  echo "=== done $1 ($(date)) ==="
  if [ "$1" = "primary" ]; then "$PY" -m nbaprops.output.status --date "$D" --when primary | tail -1; fi   # owner, 12/14   # 12/19: after the done line, so this run reads as finished, not failed
} >> logs/pregame.log 2>&1
