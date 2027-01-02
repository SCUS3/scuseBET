# ScuseBET status: 2027-01-02

_Written Jan 2, 4:12 AM ET after the nightly run. Local files only (0 API requests). No dollar amounts, unit size, placed bets or keys._

## Scheduled runs

| Job | Start | End | OK | BettingPros | Unabated calls | Odds API | RotoWire |
|---|---|---|:-:|---|--:|---|---|
| prescan x36 (01/01) | 12:09 AM | 11:51 AM | yes | – | 36 | – | – |
| early (01/01) | 12:07 PM | – | **no** | scrape 660/660 (complete), 560 usable; 0 API requests | 1 | 452 left | 112 players |
| primary (01/01) | 4:04 PM | – | **no** | scrape 700/702 (incomplete), 590 usable; 0 API requests | 1 | 0/25 used today, 498 left | 115 players |
| scan (01/01) | 5:02 PM | 5:14 PM | yes | – | 1 | – | – |
| scan (01/01) | 6:03 PM | 6:13 PM | yes | – | 1 | – | – |
| close (01/01) | 6:30 PM | 6:35 PM | yes | – | 1 | – | – |
| scan (01/01) | 7:02 PM | 7:13 PM | yes | – | 1 | – | – |
| scan (01/01) | 8:02 PM | 8:11 PM | yes | – | 1 | – | – |
| scan (01/01) | 9:00 PM | 9:08 PM | yes | – | 1 | – | – |
| prescan x12 | 12:08 AM | 4:04 AM | yes | – | 12 | – | – |
| nightly (grading) | 4:00 AM | 4:12 AM | yes | 0 API requests (free box scores) | 0 | – | – |

CNO screener pastes logged today: 0 (distinct paste times).

## Tonight's bets (as logged)

| Prop | FD | Entry EV | Entry Sam | Tier | Stake | Rule |
|---|--:|--:|--:|:-:|--:|---|
| Terrence Shannon PRA u18.5 | -110 | +6.8% | 50.6 | C | 0.20u | v2.5 |
| Keyonte George AST u7.5 | +106 | +6.4% | 49.6 | D | 1.50u | v2.5 |
| Quentin Grimes REB u2.5 | +116 | +4.5% | 45.6 | D | 0.97u | v2.5 |
| Cameron Johnson REB u3.5 | +114 | +4.1% | 43.1 | D | 0.90u | v2.5 |
| Jamal Murray PRA u36.5 | -122 | +3.6% | 40.1 | D | 1.10u | v2.5 |
| Terrence Shannon R+A u4.5 | -120 | +3.6% | 41.1 | D | 1.09u | v2.5 |

Total: 5.76u across 6 props.

Held (9):

- Moussa Diabaté REB u9.5 -152: entry Sam 34.2 under 40 (v2.5)
- Jarrett Allen R+A o9.5 +130: pending score: board, script, total not in yet
- OG Anunoby PTS o19.5 +235: pending score: board, script, total not in yet
- Naz Reid AST o3.5 +210: pending score: board, script, total not in yet
- Caleb Wilson REB o5.5 +230: check: outlier EV (13.8%, 3 sources)
- Tre Jones REB o3.5 +144: pending score: board, script, total not in yet
- Terrence Shannon PTS u13.5 -104: check: outlier EV (10.3%, 3 sources)
- Mikel Brown REB u2.5 -114: entry Sam 39.5 under 40 (v2.5)
- Dejounte Murray PRA o24.5 +280: check: outlier EV (10.8%, 3 sources)

## Last night (2027-01-01) by record

_No graded rows for last night yet._

## CLV coverage, last 7 nights (props with a close / props logged)

_CLV figures are marked "low coverage" when under 70%._

- BET: +EV + proj agrees: 5/16 (31%) low coverage
- BET: +EV only: 95/145 (66%) low coverage
- Alt, market only: 16/94 (17%) low coverage
- Alt, market + projection: 0/0
- Your rule: CNO +EV + BP agrees: 1/1 (100%)
- CNO screener: 0/7 (0%) low coverage
- CrazyNinja +EV: 63/115 (55%) low coverage
- Unabated +EV & BP agrees: 75/148 (51%) low coverage

## Record by entry Sam band (first entry per prop, since Nov 24; rows tagged 'weights bug' left out)

| Band | n | W-L | Flat | ROI | CLV (n) |
|---|--:|---|--:|--:|---|
| under 40 | 594 | 289-305 | +16.91u | +2.8% | +1.75% (281) |
| 40-49.9 | 358 | 174-184 | +49.08u | +13.7% | +2.89% (156) |
| 50+ | 150 | 62-88 | -3.36u | -2.2% | +6.75% (58) |

_Review trigger (v2.5): recheck the stake cutoff when every band has 150 graded first entries._

## Sam weights vs. the previous night

2026-12-13 -> 2026-12-14: total 0 -> 3

_Stale: the last weight snapshot is for 2026-12-14, but the last graded night is 2027-01-01. The nightly fit (samfit --adapt) or its snapshot did not run; check logs/nightly.log. Weights since 2026-12-14 are unverified._

## Commits since the last status file

- ce84837 Keep status/debug/ untracked: it holds provider prices (public repo)
- 2085943 Auto-merge that can actually merge, plus a debug export for the cloud check-in
- cccdab9 Nightly auto-merge of tested advisor/* bug-fix branches
- b6243e2 Merge remote-tracking branch 'origin/advisor/2026-12-31-clv-fixes'
- cce31b7 Status: a graded record line labeled 'data error' is not listed under Errors
- 6ce700e Status: prescan failures no longer shown as BettingPros failures; unfinished scans named in errors
- dc4473b Status: count BettingPros requests from a fallback pull that stopped on the budget
- 5f96d76 Status: scrape and double-double lines go to the open early/primary run, not an overlapping close
- f698ae8 Nightly status lists the previous day's pregame runs (scans, close, early/primary end)
- 6ee00b5 Status: flag a stale Sam weight snapshot
- e07b7cf Latest and close prices keyed by line: main line and alt rung no longer share one price
- e816438 Fix CLV closes blocked by unpriced 6:30 close; write status after the done line

## Rule-version changes

_None today._

## Errors, timeouts and data gaps

- early (01/01): Double-double page 2027-01-01: stopped (double-double scrape over 8 min); nothing saved.
- primary (01/01): Scrape 2027-01-01: page total 702, loaded 700 (INCOMPLETE), 700 unique rows, 590 usable props (steals/blocks skipped), 30 scrolls, 155.9 s
- primary (01/01): Double-double page 2027-01-01: stopped (double-double scrape over 8 min); nothing saved.

## Daily learns (2027-01-01)

- Fixed: Nightly auto-merge of tested advisor/* bug-fix branches
- Fixed: Merge remote-tracking branch 'origin/advisor/2026-12-31-clv-fixes'

## Open decisions waiting on the owner

- Parlay pick cap after 30 graded parlays: keep 0.25u, or the rule as set (¼K capped at the boost's max if average CLV > 0)?
- Double-double page: it has failed 3 refreshes in a row (8-min timeouts, then 10 of 137). Look into the scraper, or skip it on hand runs?
- The Odds API fallback (25 credits a day, approved 11/29): keep it, or ask before every credit spend?
- Dashboard artifact: unattended republish isn't wired (needs a signed-in session); the dashboard links the live site instead.
- v2.5 stake gate at entry Sam 40 is provisional: review when every band has 150 graded first entries.
- Projection agreement: Unabated +EV & BP agrees is -17.2u, CLV -0.26% (n 34); BET +EV only is +15.6u, CLV +2.97% (n 32). Review whether projection agreement should stay in your rule and how much weight it gets in the Sam score.
- Your rule and CNO screener logged 1 prop each in the last 7 nights. Review the screener settings (+2% minimum, 4 books, main lines only) against what pastes are turning up, vs. leaning on the market-only and alt records.

<!-- last_commit: ce84837 -->
