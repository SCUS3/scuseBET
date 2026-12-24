# ScuseBET status: 2026-12-24

_Written Dec 24, 4:06 AM ET after the nightly run. Local files only (0 API requests). No dollar amounts, unit size, placed bets or keys._

## Scheduled runs

| Job | Start | End | OK | BettingPros | Unabated calls | Odds API | RotoWire |
|---|---|---|:-:|---|--:|---|---|
| nightly (grading) | 4:00 AM | – | **no** | 0 API requests (free box scores) | 0 | – | – |

CNO screener pastes logged today: 0 (distinct paste times).

## Tonight's bets (as logged)

_Nothing staked._

## Last night (2026-12-23) by record

| Record | n | W-L | Flat | ¼K | CLV (n) |
|---|--:|---|--:|--:|---|
| All +EV (any source, deduped) | 292 | 140-152 | -1.92u | +3.56u | +0.49% (231) |
| Alt, market only | 23 | 8-15 | -0.10u | -0.05u | +39.07% (4) low coverage |
| Top 5 balanced | 5 | 5-0 | +4.13u | +0.00u | – (0) |
| BET: +EV + proj agrees | 6 | 2-4 | -1.86u | +0.05u | +2.41% (5) low coverage |
| BET: +EV only | 45 | 20-25 | -2.50u | -1.13u | +1.62% (31) low coverage |
| CrazyNinja +EV | 39 | 18-21 | -1.48u | +1.11u | +2.22% (26) low coverage |
| Top 5 projection gap | 5 | 5-0 | +4.12u | +0.00u | – (0) |
| Top 5 learned | 5 | 5-0 | +3.98u | +0.00u | – (0) |
| Steam: +EV and the fair price moving your way (research, flat 1u) | 132 | 59-73 | -15.15u | +0.00u | – (0) |
| 2 of 3: +EV plus Proj Model or DvP (research, flat 1u) | 41 | 21-20 | +0.53u | +0.00u | +0.86% (24) low coverage |
| Unabated +EV & BP agrees | 28 | 15-13 | +1.46u | +2.25u | +1.16% (19) low coverage |
| Watch list (shortlist, not bet) | 18 | 9-9 | -2.31u | +0.00u | – (0) |

Running totals (v2, counted pre-tip):

| Record | W-L | Flat | ¼K | CLV (n) |
|---|---|--:|--:|---|
| All +EV (any source, deduped) | 862-990 | +3.79u | +19.71u | +1.18% (1045) |
| Alt, market only | 71-116 | +18.82u | +8.57u | +20.06% (37) low coverage |
| Top 5 balanced | 82-55 | +7.79u | +0.00u | +0.04% (45) low coverage |
| BET: +EV + proj agrees | 28-43 | -16.60u | -20.33u | +3.94% (36) low coverage |
| BET: +EV only | 118-103 | +29.98u | +16.91u | +1.84% (121) low coverage |
| CrazyNinja +EV | 114-118 | +2.18u | -0.70u | +1.94% (123) low coverage |
| Top 5 projection gap | 75-60 | -6.07u | +0.00u | -0.04% (49) low coverage |
| Top 5 learned | 78-51 | +9.04u | +0.00u | +0.00% (49) low coverage |
| Steam: +EV and the fair price moving your way (research, flat 1u) | 294-324 | -32.56u | +0.00u | – (0) |
| 2 of 3: +EV plus Proj Model or DvP (research, flat 1u) | 217-248 | -23.14u | +0.00u | +0.67% (151) low coverage |
| Unabated +EV & BP agrees | 129-147 | -28.36u | -21.36u | -0.15% (129) low coverage |
| Watch list (shortlist, not bet) | 349-307 | -32.72u | +0.00u | +0.08% (171) low coverage |

## CLV coverage, last 7 nights (props with a close / props logged)

_CLV figures are marked "low coverage" when under 70%._

- BET: +EV + proj agrees: 13/27 (48%) low coverage
- BET: +EV only: 70/107 (65%) low coverage
- Alt, market only: 17/93 (18%) low coverage
- Alt, market + projection: 0/0
- Your rule: CNO +EV + BP agrees: 0/0
- CNO screener: 0/4 (0%) low coverage
- CrazyNinja +EV: 64/109 (59%) low coverage
- Unabated +EV & BP agrees: 65/115 (57%) low coverage

## Record by entry Sam band (first entry per prop, since Nov 24; rows tagged 'weights bug' left out)

| Band | n | W-L | Flat | ROI | CLV (n) |
|---|--:|---|--:|--:|---|
| under 40 | 391 | 185-206 | +0.45u | +0.1% | +1.93% (160) |
| 40-49.9 | 194 | 97-97 | +35.14u | +18.1% | +3.91% (78) |
| 50+ | 79 | 32-47 | -2.45u | -3.1% | +6.22% (27) |

_Review trigger (v2.5): recheck the stake cutoff when every band has 150 graded first entries._

## Sam weights vs. the previous night

2026-12-13 -> 2026-12-14: total 0 -> 3

## Commits since the last status file

_None._

## Rule-version changes

_None today._

## Errors, timeouts and data gaps

_None logged._

## Daily learns (2026-12-23)

- Results: Alt, market only: 8-15, -0.10u flat
- Results: BET: +EV + proj agrees: 2-4, -1.86u flat
- Results: BET: +EV only: 20-25, -2.50u flat
- Results: CrazyNinja +EV: 18-21, -1.48u flat
- Results: Unabated +EV & BP agrees: 15-13, +1.46u flat

## Open decisions waiting on the owner

- Parlay pick cap after 30 graded parlays: keep 0.25u, or the rule as set (¼K capped at the boost's max if average CLV > 0)?
- Double-double page: it has failed 3 refreshes in a row (8-min timeouts, then 10 of 137). Look into the scraper, or skip it on hand runs?
- The Odds API fallback (25 credits a day, approved 11/29): keep it, or ask before every credit spend?
- Dashboard artifact: unattended republish isn't wired (needs a signed-in session); the dashboard links the live site instead.
- v2.5 stake gate at entry Sam 40 is provisional: review when every band has 150 graded first entries.
- Projection agreement: Unabated +EV & BP agrees is -17.2u, CLV -0.26% (n 34); BET +EV only is +15.6u, CLV +2.97% (n 32). Review whether projection agreement should stay in your rule and how much weight it gets in the Sam score.
- Your rule and CNO screener logged 1 prop each in the last 7 nights. Review the screener settings (+2% minimum, 4 books, main lines only) against what pastes are turning up, vs. leaning on the market-only and alt records.

<!-- last_commit: 285c6c2 -->
