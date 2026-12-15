# Open decisions (hand-kept; the status file lists every "- " line)

- Parlay pick cap after 30 graded parlays: keep 0.25u, or the rule as set (¼K capped at the boost's max if average CLV > 0)?
- Double-double page: it has failed 3 refreshes in a row (8-min timeouts, then 10 of 137). Look into the scraper, or skip it on hand runs?
- The Odds API fallback (25 credits a day, approved 11/29): keep it, or ask before every credit spend?
- Dashboard artifact: unattended republish isn't wired (needs a signed-in session); the dashboard links the live site instead.
- v2.5 stake gate at entry Sam 40 is provisional: review when every band has 150 graded first entries.
- Projection agreement: Unabated +EV & BP agrees is -17.2u, CLV -0.26% (n 34); BET +EV only is +15.6u, CLV +2.97% (n 32). Review whether projection agreement should stay in your rule and how much weight it gets in the Sam score.
- Sam weight gate: the nightly adaptation gates on a 90% CI (your 12/04 rule), but the report used to print 95%. At 90%, "total" (3 points) moves to 0 tonight (CI [-1.02, -0.00]). Keep the 90% gate, or gate at 95% so all 13 stay hand-set for now?
