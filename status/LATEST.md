# ScuseBET status: 2026-12-25

_Written Dec 25, 11:28 AM ET after the primary run. Local files only (0 API requests). No dollar amounts, unit size, placed bets or keys._

## Scheduled runs

| Job | Start | End | OK | BettingPros | Unabated calls | Odds API | RotoWire |
|---|---|---|:-:|---|--:|---|---|
| prescan x29 | 12:08 AM | 11:16 AM | yes | – | 29 | – | – |
| primary | 11:16 AM | – | **no** | scrape 563/563 (complete), 458 usable; 0 API requests | 1 | 0/25 used today, 464 left | 83 players |
| nightly (grading) | 4:00 AM | 4:06 AM | yes | 0 API requests (free box scores) | 0 | – | – |

CNO screener pastes logged today: 0 (distinct paste times).

## Tonight's bets (as logged)

| Prop | FD | Entry EV | Entry Sam | Tier | Stake | Rule |
|---|--:|--:|--:|:-:|--:|---|
| Victor Wembanyama REB o11.5 | +114 | +16.8% | 41.7 | D | 1.50u | v2.5 (re-entry) |
| Jamal Murray R+A o10.5 | -108 | +4.0% | 43.6 | D | 1.07u | v2.5 |
| Austin Reaves AST o7.5 | +180 | +6.5% | 56.6 | C | 0.50u | v2.5 |
| Shai Gilgeous-Alexander AST u4.5 | +130 | +8.5% | 53.3 | C | 1.50u | v2.5 |
| Alex Caruso AST u2.5 | +104 | +3.8% | 43.8 | D | 0.58u | v2.5 |
| Yaxel Lendeborg AST o5.5 | +270 | +8.3% | 48.6 | D | 0.50u | v2.5 |
| Bam Adebayo 3PM o1.5 | +164 | +5.1% | 47.4 | D | 0.78u | v2.5 |
| Jaylen Brown R+A u8.5 | +108 | +3.7% | 42.2 | D | 0.85u | v2.5 |
| Jaden McDaniels REB o7.5 | +280 | +8.8% | 44.4 | D | 0.50u | v2.5 |
| OG Anunoby REB o5.5 | +162 | +4.7% | 44.2 | D | 0.50u | v2.5 |
| Giannis Antetokounmpo AST u4.5 | +120 | +5.1% | 42.2 | D | 1.06u | v2.5 |
| Jonathan Kuminga AST o2.5 | +158 | +5.4% | 45.6 | D | 0.51u | v2.5 |

Total: 9.85u across 12 props.

Held (5):

- Payton Pritchard AST u4.5 +118: entry Sam 28.9 under 40 (v2.5)
- Devin Vassell AST o2.5 -102: entry Sam 36.2 under 40 (v2.5)
- Victor Wembanyama PTS o34.5 +220: paper: alt rung, DvP hurts the side
- Nikola Jokic REB o11.5 +138: paper: alt rung, DvP hurts the side
- Klay Thompson R+A o4.5 +146: paper: alt rung, DvP hurts the side

## Last night (2026-12-24) by record

_No graded rows for last night yet._

## CLV coverage, last 7 nights (props with a close / props logged)

_CLV figures are marked "low coverage" when under 70%._

- BET: +EV + proj agrees: 13/22 (59%) low coverage
- BET: +EV only: 65/106 (61%) low coverage
- Alt, market only: 16/93 (17%) low coverage
- Alt, market + projection: 0/0
- Your rule: CNO +EV + BP agrees: 0/0
- CNO screener: 0/4 (0%) low coverage
- CrazyNinja +EV: 60/104 (58%) low coverage
- Unabated +EV & BP agrees: 61/110 (55%) low coverage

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

- nightly (grading): NBA.com schedule unavailable (HTTP Error 403: Forbidden).

## Daily learns (2026-12-24)

- Nothing changed.

## Open decisions waiting on the owner

- Parlay pick cap after 30 graded parlays: keep 0.25u, or the rule as set (¼K capped at the boost's max if average CLV > 0)?
- Double-double page: it has failed 3 refreshes in a row (8-min timeouts, then 10 of 137). Look into the scraper, or skip it on hand runs?
- The Odds API fallback (25 credits a day, approved 11/29): keep it, or ask before every credit spend?
- Dashboard artifact: unattended republish isn't wired (needs a signed-in session); the dashboard links the live site instead.
- v2.5 stake gate at entry Sam 40 is provisional: review when every band has 150 graded first entries.
- Projection agreement: Unabated +EV & BP agrees is -17.2u, CLV -0.26% (n 34); BET +EV only is +15.6u, CLV +2.97% (n 32). Review whether projection agreement should stay in your rule and how much weight it gets in the Sam score.
- Your rule and CNO screener logged 1 prop each in the last 7 nights. Review the screener settings (+2% minimum, 4 books, main lines only) against what pastes are turning up, vs. leaning on the market-only and alt records.

<!-- last_commit: 9067a4e -->
