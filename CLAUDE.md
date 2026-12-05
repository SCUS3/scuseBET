# BettingProsAPI

## API permission rule (permanent)

Before ANY call to api.bettingpros.com, stop and ask the user first. Say what you will call and the
estimated request count. This covers everything that touches the API: /props runs, grading,
tip-time (`/events`) checks, regrades, market or book lookups, and one-off diagnostic calls.

- No call counts as free unless the BettingPros API docs show it does not count against the daily
  limit, and you show the user where they say so.
- /props asks before it pulls, too (state the estimate first).
- Exception: the user may pre-approve a specific call in their message; that approval covers only
  that call, not later ones.
- No permission needed: reading local files (CSVs, `history/`, `bp_cache.json`, ledgers, saved raw
  responses), re-scoring with `--from-csv` (0 requests), reading the public RotoWire page, and public box
  scores from ESPN / NBA.com (`bp_boxscore.py`; `--grade DATE --max-requests 0` grades with no BettingPros calls).

**Standing approval (owner, 2026-11-28; primary source changed 2026-11-30): scheduled pregame runs.** launchd runs
`scripts/firsttip.sh` every 15 min; it starts `scripts/pregame.sh primary` ONCE a day, **one hour before the day's first
tip** (ESPN, free; never before 10 AM ET). The primary run:
- **Scrapes BettingPros' public cheat sheet headless** (`nbaprops/sources/bp_scrape.py`, Playwright, the scraper's own
  browser profile the owner logged into once; owner, 2026-11-30: "make this primary"). The page itself loads its rows from
  api.bettingpros.com/v3/props, 25 per scroll (~30 page requests a slate) on the website's own access, not the API key, so
  they don't count against the 100/day. The owner approved this scrape. The scrape must load at least 95% of the page's own
  prop total, else it isn't used. Never remove or get around BettingPros' sign-up wall; if logged out, the scrape fails over.
- FanDuel prices from SharpAPI (free).
- **Fallback:** if the scrape fails or is incomplete, ONE BettingPros API pull (`--unfiltered-props`, the whole daily
  allowance left: 100 per UTC day minus anything used; owner, 2026-11-28: "use all of the daily allowed").
- Then ONE Unabated board call (`--max-credits` per the Odds API cap below) and a note / site rebuild and publish.
**12 PM early run** (owner, 2026-12-01: "make first bettingpros free scrape 12pm for early bettors"): `pregame.sh early` once a day at 12 PM ET (skipped when the run before first tip is within 30 min): the same headless scrape (a partial scrape is still used; never an API fallback), SharpAPI FanDuel prices, ONE free Unabated board call (`--max-credits 0`), publish. **Every BettingPros scrape is followed by a free Unabated board call** (owner, 2026-12-01: "if free, run unabated after each bettingpros scrape"), including scrapes done in Chrome by hand.
**Pregame +EV scans** (owner, 2026-11-30: option 3): after the primary run, `pregame.sh scan` every 45 min until the last game tips: ONE Unabated board call each (free, `--max-credits 0`, never The Odds API), the free stand-in for CrazyNinja's screener (Unabated consensus + CNO worst case), logged into every algorithm.
**Pre-noon scans** (owner, 2026-12-05: "Run an Unabated scan now and on every 15-minute tick once FanDuel props exist for today"): before the 12 PM early run, `pregame.sh prescan` on each 15-min tick (firsttip.sh) when today's slate has games: ONE free Unabated board call (`bp_value.py --early-scan --go`, never The Odds API, no BettingPros requests) on Unabated's own FanDuel lines; qualifiers are logged under the current rules like a noon pick; the dashboard and public site rebuild.
`close` at 6:30 PM ET: one Unabated close call, then the RotoWire lineup re-check (free; flags Tonight's bets whose player or a teammate changed status).
**Double-double page** (owner, 2026-12-02: "add this as a daily scrape and list +ev double doubles in a separate algorithm"): the primary and early runs also scrape https://www.bettingpros.com/nba/odds/player-props/double-double/ headless (same profile; ~15 page loads on the website's own access, not the API key) and log the "Double-double +EV" algorithm (nbaprops.rules.doubledouble, its own record, graded nightly from free box scores).
The 2 PM BettingPros API pull is no longer scheduled (`pregame.sh pull` stays for manual use).
The board call also uses **The Odds API as its fallback** (owner, 2026-11-29: "add it with 25 credit daily cap"): only for
shortlist plays Unabated can't price, at most 25 credits per ET day minus anything already spent that day, never in the close job.
This approval covers only those scheduled jobs; every other BettingPros, Unabated or Odds API call still needs asking.

The daily limit is 100 requests (Free/Plus) and resets at midnight UTC (7 PM ET in winter, 8 PM in summer).
Never print, cat or echo `.env` or the API key.

## The Odds API (value check, bp_value.py)

500 credits per month. Ask the user before every call that costs credits, and show the credit cost and the
credits remaining (`odds_credits.json`, from the x-requests-* headers). `python3 bp_value.py --picks` (or
`--top N`) with no `--go` only plans: it prints the cost and makes no call. Run with
`--go --max-credits <approved>` only after the user approves. `GET /events` is free; each event-odds call
costs (markets in the call) x 1 region (FanDuel + up to 9 books). The script stops before going under 50
credits. Key: `ODDS_API_KEY` in `.env`, never printed.

## Unabated (primary fair-price source, bp_unabated.py)

Ask the user before any Unabated odds call (`bp_value.py --go` makes one props odds call for the whole board
when Unabated is enabled). Discovery (`python3 bp_unabated.py --discover`: /league, /bettype, props sources,
period types, people) doesn't use the odds rate limit; run it when the user asks. Free API: at most one odds call
every 5 seconds per key (the script enforces it). A 401/403 disables Unabated (`unabated_state.json`) and
bp_value.py falls back to The Odds API and says so. Key: `UNABATED_API_KEY` in `.env` (X-Api-Key header),
never printed.

## Crazy Ninja Odds (worst-case devig, bp_crazyninja.py)

Open pre-release devigger API (`api=open`, no key); only odds numbers are sent. One call per source (LegOdds =
that source's "bet side/other side", FinalOdds = FanDuel's price; never several books comma-separated, which CNO
prices as a parlay). DevigMethod=4 with all four WorstCase flags. Throttled to 1 call per second, cached in
`cno_cache.json`, errors skipped silently. Part of the BET rule (median worst-case EV > 0); if CNO is down the BET
is flagged "no CNO check". No permission needed for CNO calls; `bp_boost.py --go` makes one Unabated odds call (ask).

## SharpAPI (FanDuel prices, nbaprops/sources/sharpapi.py)

Free tier (owner's key, 2026-11-29): DraftKings + FanDuel only, 60 s delayed, 12 calls a minute, no daily or monthly cap;
no Pinnacle and no no-vig / EV feed, so it is a price source, not a fair-price source. `python3 -m nbaprops.sources.sharpapi
--date D` pulls FanDuel's NBA prop main lines (about 6 calls, 5 s apart) and prices board rows that have no FanDuel price
(a pasted cheat sheet), moving a row to FanDuel's line when it differs. Raw rows go to `history/D/sharpapi_fanduel.json`.
Key `SHARPAPI_KEY` in `.env` (X-API-Key), never printed. Terms: no redistribution of raw data; from 12/1/2026 odds shown
to others credit "Data provided by SharpAPI". Not in the scheduled jobs unless the owner says so.

## TheRundown (not used)

Key `RUNDOWN_API_KEY` is in `.env`, but the free plan has no player props (Starter, $69/mo, is the lowest tier with them) and
is for internal use only. Nothing calls it.

## Reddit (picks threads, nbaprops/sources/reddit.py)

Reddit's official API, app-only OAuth, read-only. Free; the client keeps to at most one call per 1.1 s and honours the
rate-limit headers. Keys `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` (and `REDDIT_USERNAME` for the User-Agent) in `.env`,
never printed. No permission needed for these calls. No Reddit app exists for now (Reddit blocked app creation), so the
user pastes the thread text and you run `bp_value.py --reddit-paste FILE` (no network calls); keep `--reddit` for later.

