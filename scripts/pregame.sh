#!/bin/bash
# Scheduled pregame runs (standing approval from the owner, 2026-11-28; see CLAUDE.md):
#   pregame.sh pull   (2:00 PM ET)  ONE BettingPros pull for today's slate using the whole daily allowance (100 per UTC
#                                    day, minus anything already used), all books / every player BettingPros projects
#                                    (--unfiltered-props; results come from ESPN, so nothing is kept back for grading
#                                    or a re-price), then ONE Unabated board call
#                                    (BETs, alt ladder, Unabated + Proj Model, Steam) and a note / site rebuild.
#   pregame.sh close  (6:30 PM ET)  ONE Unabated call for closing prices / CLV, then a rebuild.
# The Odds API is never used here (--max-credits 0). Nothing runs if there is no slate.
cd /Users/sambucks/Documents/BettingProsAPI || exit 1
PY=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3
mkdir -p logs
D=$(TZ=America/New_York date +%Y-%m-%d)
CAP=100                                   # the daily limit: one pull a day uses all of it
{
  echo "=== pregame $1 $D ($(date)) ==="
  if [ "$1" = "pull" ]; then
    USED=$("$PY" -c "import json,datetime as d;print(json.load(open('bp_requests.json')).get(d.datetime.now(d.timezone.utc).strftime('%Y-%m-%d'),0))" 2>/dev/null || echo 0)
    LEFT=$((CAP - USED))
    if [ "$LEFT" -ge 10 ]; then
      "$PY" bp_props.py --date "$D" --no-grade --unfiltered-props --max-requests "$LEFT" | tail -4
    else
      echo "BettingPros pull skipped: $USED of the $CAP daily requests already used today (UTC day)."
    fi
    "$PY" bp_value.py --date "$D" --board --go --max-credits 0 | tail -8
  elif [ "$1" = "close" ]; then
    "$PY" bp_value.py --date "$D" --close --go | tail -6
  fi
  [ -f "bp_props_$D.csv" ] && "$PY" bp_props.py --from-csv --date "$D" | tail -1
  "$PY" bp_site.py --publish | tail -1
  echo "=== done $1 ($(date)) ==="
} >> logs/pregame.log 2>&1
