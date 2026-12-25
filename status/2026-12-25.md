# ScuseBET status: 2026-12-25

_Written Dec 25, 4:06 AM ET after the nightly run. Local files only (0 API requests). No dollar amounts, unit size, placed bets or keys._

## Scheduled runs

| Job | Start | End | OK | BettingPros | Unabated calls | Odds API | RotoWire |
|---|---|---|:-:|---|--:|---|---|
| prescan x11 | 12:08 AM | – | **no** | 1 failed | 11 | – | – |
| nightly (grading) | 4:00 AM | – | **no** | 0 API requests (free box scores) | 0 | – | – |

CNO screener pastes logged today: 0 (distinct paste times).

## Tonight's bets (as logged)

| Prop | FD | Entry EV | Entry Sam | Tier | Stake | Rule |
|---|--:|--:|--:|:-:|--:|---|
| Austin Reaves AST o7.5 | +180 | +6.5% | 56.6 | C | 0.50u | v2.5 |
| Shai Gilgeous-Alexander AST u4.5 | +130 | +8.5% | 53.3 | C | 1.50u | v2.5 |
| Bam Adebayo 3PM o1.5 | +164 | +5.1% | 47.4 | D | 0.78u | v2.5 |
| Alex Caruso AST u2.5 | +104 | +3.8% | 43.8 | D | 0.58u | v2.5 |
| Jonathan Kuminga AST o2.5 | +158 | +5.4% | 45.6 | D | 0.51u | v2.5 |
| Giannis Antetokounmpo AST u4.5 | +120 | +5.1% | 42.2 | D | 1.06u | v2.5 |

Total: 4.93u across 6 props.

Held (4):

- Payton Pritchard AST u4.5 +118: entry Sam 28.9 under 40 (v2.5)
- Devin Vassell AST o2.5 -102: entry Sam 36.2 under 40 (v2.5)
- Victor Wembanyama PTS o34.5 +220: paper: alt rung, DvP hurts the side
- Nikola Jokic REB o11.5 +138: paper: alt rung, DvP hurts the side

## Last night (2026-12-24) by record

_No graded rows for last night yet._

## CLV coverage, last 7 nights (props with a close / props logged)

_CLV figures are marked "low coverage" when under 70%._

- BET: +EV + proj agrees: 13/22 (59%) low coverage
- BET: +EV only: 65/102 (64%) low coverage
- Alt, market only: 16/83 (19%) low coverage
- Alt, market + projection: 0/0
- Your rule: CNO +EV + BP agrees: 0/0
- CNO screener: 0/4 (0%) low coverage
- CrazyNinja +EV: 60/101 (59%) low coverage
- Unabated +EV & BP agrees: 61/101 (60%) low coverage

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

- a7d544f Sam score: opponent-defense part (opponent's allowed stat over its last 10 games vs league, from cached ESPN box scores; no lookahead) at we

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

<!-- last_commit: a7d544f -->
