#!/bin/bash
# Nightly (cron, 4:00 AM local): grade yesterday from free box scores (0 BettingPros requests), grade halftime flags,
# adapt the Sam score weights to results, write the weekly review, and rebuild yesterday's note and dashboard.
# No paid API calls. Publishing the dashboard to claude.ai happens in the next Claude session.
cd "$(dirname "$0")/.." || exit 1
PY=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3
D=${1:-$(TZ=America/New_York date -v-1d +%Y-%m-%d)}
{
  echo "=== nightly $D ($(date)) ==="
  "$PY" -c "from nbaprops.app import value as V; print('Closes copied from the last pregame price:', V.finalize_day('$D'))"   # 12/14
  for P in $("$PY" -m nbaprops.grading.grade --open-before "$D"); do   # 1/2: retry earlier nights left ungraded (free box scores)
    echo "Regrading $P (picks still open)"
    if "$PY" bp_props.py --grade "$P" --max-requests 0; then "$PY" -m nbaprops.rules.learns_feed --night "$P" | head -1; fi
  done
  "$PY" bp_props.py --grade "$D" --max-requests 0
  GRADE_RC=$?
  "$PY" bp_halftime.py --grade "$D"
  "$PY" -m nbaprops.rules.livepastes --grade "$D"
  "$PY" -m nbaprops.rules.doubledouble --grade "$D"        # double-double +EV record (owner, 12/02)
  "$PY" -m nbaprops.rules.longshot --grade "$D"            # Longshots record (owner, 12/03)
  "$PY" -m nbaprops.rules.parlay --grade "$D"              # Parlay candidates record (owner, 12/14)
  "$PY" -m nbaprops.pricing.samfit --adapt --date "$D"
  if [ "$(TZ=America/New_York date +%d)" = "01" ]; then   # monthly recap for the month that just ended (owner, 12/01)
    "$PY" -m nbaprops.rules.monthly
  fi
  "$PY" bp_props.py --weekly --date "$D" > /dev/null && echo "weekly_$D.md written"
  if [ -f "bp_props_$D.csv" ]; then "$PY" bp_props.py --from-csv --date "$D" | tail -3; fi
  T=$(TZ=America/New_York date -v+1d -j -f %Y-%m-%d "$D" +%Y-%m-%d)          # today's slip: last night's results on top
  if [ -f "bp_props_$T.csv" ]; then "$PY" bp_props.py --from-csv --date "$T" | tail -1; fi
  # daily learns (owner, 12/14): the night's public-safe entry; a failed grading run is published as "Grading delayed"
  if [ "$GRADE_RC" -eq 0 ]; then "$PY" -m nbaprops.rules.learns_feed --night "$D" | head -1
  else "$PY" -m nbaprops.rules.learns_feed --night "$D" --grading-failed | head -1; fi
  "$PY" bp_site.py --publish            # public site: build + secret check; pushes only if config.SITE_PUBLISH
  bash scripts/advisor_merge.sh         # 12/19, 1/2: merge tested advisor/* bug fixes (never rules, stakes or weights); takes effect next run
  echo "=== done $(date) ==="
  "$PY" -m nbaprops.output.status --date "$(TZ=America/New_York date +%Y-%m-%d)" --when nightly   # status/ for the advisor chat (owner, 12/14); 0 API requests   # 12/19: after the done line, so this run reads as finished, not failed
} >> "logs/nightly.log" 2>&1
