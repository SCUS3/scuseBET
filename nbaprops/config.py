"""Project-wide settings. ROOT is the project folder: every data file (CSVs, ledgers, history/, caches, .env) lives
there, wherever the code sits."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------- rule versions (see RECORDS.md)
RULE_VERSIONS = [("v1", "0000-00-00"), ("v2", "2026-11-24"), ("v2.1", "2026-11-24"), ("v2.2", "2026-11-28"), ("v2.3", "2026-12-05"), ("v2.4", "2026-12-14"), ("v2.5", "2026-12-14")]   # v2.x rows count in the v2 views   # a rule change adds a line here and in RECORDS.md
SAM_STAKE_MIN = {"v2.5": 40}   # entry Sam needed for a stake by rule version (earlier versions: 50)
RULE_NOTES = {
    "v2.5": "Provisional (12/14, rows logged after the change): the stake gate is entry Sam 40 (was 50). Tiers for display: "
            "A 80+, B 65-79, C 50-64, D 40-49 (staked); under 40 = paper. Paper props with a current Sam of 40+ that still "
            "have an edge at FanDuel's current price are logged again as NEW v2.5 entries at that time and price. Missing "
            "DvP / form (and other parts) are stored as null in the entry fractions, apart from a real neutral value. "
            "Review the cutoff when each band (under 40, 40-49.9, 50+) has 150 graded first entries.",
    "v2.4": "From 12/14 (rows logged after the change; earlier 12/14 rows keep v2.3): the under-50 gate uses the Sam score "
            "frozen at entry; a paper prop that later scores 50+ is logged again as a NEW entry at that time and FanDuel's "
            "price; an alt rung with DvP hurting its side is paper; the entry score waits ('pending score') until the board "
            "has the player and the game's spread and total are in, then is computed once and frozen.",                  # what each version's staked rules are (RECORDS.md has the full text)
    "v2.3": "From 12/05: under-50 Sam score = paper (no stake) on every slate (through 12/04 v2.2 staked them until 200 graded scored props; Dec 4 stakes, incl. Embiid's 0.50u, stay as staked); live rows need 30 graded forward live qualifiers; 13-part Sam score (price band neutral until 100 graded per bucket; parts move off hand-set only when "
            "their 90% CI excludes 0); live rows staked only while their qualifying record has 30+ graded props; same staked rules "
            "as v2.2. Its own record, so the new score is judged on its own slates.",
    "v1": "Unabated BETs, CrazyNinja +EV, CNO screener, alt ladder, halftime; old 'your score' model lists",
    "v2": "Your rule (CNO +EV + BP agrees); Unabated +EV & BP agrees; Triple green (+EV + BP agrees + DvP helps, added "
          "before the first v2 slate); BETs with CNO > 0; alt ladder by DvP; Tonight's bets = BETs + alt BETs + your rule + "
          "Triple green, largest stake per prop, caps across the list",
    "v2.2": "Tonight's bets = BETs + alt BETs + Your rule + CNO screener (Triple green retired: merged into Your rule as a "
            "DvP flag); the Sam score ranks and trims but holds nothing out until SAM_GATE_MIN_N graded props; 2 of 3 counts "
            "only pairs with +EV; new research records Steam and Live +EV; Reddit paused",
    "v2.1": "Sam score (0-100, display and ranking only): Tonight's bets sorted by score, under 50 = paper only, the 8u "
            "nightly cap trims the lowest scores first; score frozen at logging for the record splits",
}

# ---------------------------------------------------------------- BettingPros (requests cost; ask first)
BP_DAILY_LIMIT = 100           # Free/Plus requests per UTC day (resets 7 PM ET in winter)
BP_MAX_PICK_LOOKUPS = 8        # per slate per grading run: single game+market lookups
PULL_LEAD_MIN = 90             # suggested first pull: earliest tip - 90 min
PULL_PER_GAME = 5.7            # estimate: full pull pages per game (+1 /events)
REPRICE_PER_GAME = 2.4         # estimate: re-price pages per game
SIM_PER_GAME = 1.5             # estimate: sim pull pages per game
SEASON_START = "2026-10-20"
REAL_PROJ_MARKETS = {"3PM", "P+R"}                     # BettingPros' real projections; other markets are side leans
SCORE_WEIGHTS = (0.40, 0.35, 0.25)                     # old score formula: edge, EV, matchup (v1; no longer logs picks)

# ---------------------------------------------------------------- BETs (Unabated market +EV)
BET_MIN_EV = 0.02              # market EV at FanDuel's price
UNABATED_MIN_SOURCES = 3       # sources pricing both sides at FanDuel's line
ODDSAPI_MIN_BOOKS = 4          # The Odds API fallback: other books at FanDuel's line
ODDSAPI_PLAN_MIN_BOOKS = 3
BET_KELLY_CAP = 1.25           # u, until BET_CAP_MIN_BETS graded BETs show positive average CLV
BET_KELLY_MAX = 2.5            # u, after
BET_CAP_MIN_BETS = 50
PLAYER_CAP = 1.5               # u per player per day (all BETs combined)
GAME_CAP = 3.5                 # u per game per day
NIGHT_CAP = 8.0                # u: Tonight's bets total before NIGHT_CAP_OFF_FROM (lowest Sam trimmed first / scaled)
NIGHT_CAP_OFF_FROM = "2026-12-06"   # owner, 12/06: "make nightly cap unlimited ... value is value" -> no nightly cap


def night_cap(date: str) -> float:
    """Nightly unit cap for a slate: 8u before 12/06, none from then (earlier slates keep the cap they were staked under)."""
    return float("inf") if (date or "") >= NIGHT_CAP_OFF_FROM else NIGHT_CAP
OUTLIER_EV = 0.10              # entry EV above this needs OUTLIER_MIN_SOURCES and a price no older than OUTLIER_MAX_AGE_MIN
OUTLIER_MIN_SOURCES = 5
OUTLIER_MAX_AGE_MIN = 10
LIVE_STALE_EV = 0.15           # live: EV above this is FanDuel's price not yet updated (owner, 12/02: "high numbers... not updated. ignore")
# ---------------------------------------------------------------- Sam score (v2.1): display and ranking only
SAM_WEIGHTS = {"edge": 24, "quality": 8, "bp": 16, "dvp": 8, "move": 8, "role": 8, "form": 4, "consensus": 4,
               "threes": 0,
               # owner, 12/04: five new parts debut at 20 points; the original eight scaled x0.8 to make room
               "price": 6, "script": 5, "minutes": 4, "total": 3, "rest": 2,
               "oppdef": 0}   # owner, 12/24: opponent defense by stat starts at 0; it earns weight only through the 95%/3-night gate       # points at full marks; each part is a 0-1 fraction x its weight ('threes' = 3PM market, off)
SAM_WEIGHTS_V1 = {"edge": 30, "quality": 10, "bp": 20, "dvp": 10, "move": 10, "role": 10, "form": 5, "consensus": 5, "threes": 0}
SAM_WEIGHTS_V2_FROM = "2026-12-05"   # the 13-part hand-set weights apply to slates from this date (scored rows before: V1)
SAM_PENALTIES = {"long_odds": -10, "dtd": -10, "outlier": -20, "unverified": -15}
SAM_NEUTRAL = {"bp": 0.2, "dvp": 0.3, "form": 0.4, "role": 0.3, "script": 0.5, "minutes": 0.5, "total": 0.5, "rest": 0.5, "oppdef": 0.5}   # missing data = 4/20, 3/10, 2/5, 3/10
SAM_TIERS = [(80, "A"), (65, "B"), (50, "C")]                     # below 50 = paper only (never in Tonight's bets)
SAM_EDGE_FULL = 0.06           # entry EV for full edge marks
SAM_ADAPT_N0 = 500            # nightly adaptation: weight on the fit = n / (n + 500) graded player-games
SAM_FIT_MIN = 500              # graded v2 player-games before fitted weights may replace the hand-set ones
SAM_LONG_ODDS = 200
UNVERIFIED_BEFORE_TIP_MIN = 10
# ---------------------------------------------------------------- public site (GitHub Pages)
SITE_PUBLISH = True            # each run pushes site/ to the public site repo (confirmed by the owner 2026-11-26)
SITE_REPO = "https://github.com/scusebet/scusebet.github.io.git"   # public repo holding only the built site (GitHub Pages from main)
SITE_URL = "https://scusebet.github.io/"
SITE_PUBLISH_DELAY_MIN = 0     # bets appear on the public page this many minutes after they are logged
SITE_PLAYABLE_MARGIN = 0.02    # "playable to" = worst FanDuel price still +2% EV at the fair price
SITE_PUSH_EVERY_MIN = 10       # at most one public push per this many minutes  # both-sides conflict still unchecked this close to tip: keep the stronger side at half stake
CNO_MIN_EV = 0.02              # CrazyNinja +EV record: median worst-case EV
BOARD_MARKETS = ["PTS", "REB", "AST", "3PM", "P+A", "P+R", "PRA", "R+A"]
R_A_FROM = "2026-11-24"        # R+A on from this slate
WATCH_EVERY_S = 20 * 60        # watch: seconds between scans
CLOSE_LEAD_S = 5 * 60          # watch: scans 5 min before and after each tip
GRACE_MIN = 10                 # tip-time rule: bettable until scheduled start + 10 min unless ESPN shows it under way
CLOSE_AFTER_MIN = 5            # closing CLV finalized at tip + 5 min

# ---------------------------------------------------------------- model picks (research)
MODEL_KELLY_MAX = 2.5
CALIBRATION_MIN_PICKS = 50
PICKS_PER_STRATEGY = 5

# ---------------------------------------------------------------- The Odds API (credits; ask first)
ODDSAPI_MIN_REMAINING = 50     # stop before going under this many credits this month
ODDSAPI_DAILY_CREDITS = 8      # aim per day

# ---------------------------------------------------------------- Unabated / CrazyNinja
UNABATED_ODDS_INTERVAL = 5.0   # seconds between odds calls (free key)
UNABATED_ODDS_TIMEOUT = 90
CNO_MIN_INTERVAL = 1.0         # seconds between CrazyNinja calls

# ---------------------------------------------------------------- CrazyNinja screener paste / your rule
SCREENER_MIN_EV = 0.02         # screener record bar
SAM_GATE_FROM = "2026-12-05"   # v2.3: under 50 = paper on every slate from this date (Dec 4 stakes stay as staked under v2.2)
SAM_GATE_MIN_N = 200           # v2.2: under-50 Sam scores are held out only once this many graded scored props exist
STEAM_MIN = 0.01               # Steam: fair probability moved toward the side by 1+ point since its first sighting
REDDIT_ACTIVE = False          # Reddit picks paused (no app; paste-only) -- hidden from the note and the Record tab
# Live Sam score v1 (owner, 2026-11-29): live rows get their own parts. +EV, the Projection Model agreeing, a slow start
# the projection still backs (the price is a discount), a close game, no foul trouble and normal minutes = a high score.
LIVE_SAM_WEIGHTS = {"edge": 25, "proj": 20, "discount": 15, "game": 15, "fouls": 10, "minutes": 10, "books": 5}
LIVE_IN_TONIGHT = "2026-11-29"  # from this slate, live rows meeting Your rule or the CNO screener are staked in Tonight's bets
LIVE_BET_MIN_SAM = 65          # ...when their live Sam score is B or better (65+)
LIVE_BET_MIN_EV = 0.02         # ...and CrazyNinja EV at the latest paste is +2% or more
LIVE_FORWARD_FROM = "2026-12-05"   # live rows logged from this slate on are the forward record (earlier = backfilled research)
LIVE_GATE_COUNTS_BACKFILL = True   # owner, 12/05 evening: "yes" -- backfilled 11/24-12/04 qualifiers count toward the 30
LIVE_BET_MIN_N = 30            # ...and only while live rows that qualified (EV +2%, live Sam B+ at paste) have 30+ graded props
LIVE_SAM_MIN_N = 40            # graded live rows with parts before the weights start adapting
LIVE_SAM_SHRINK = 200          # adapt by n / (n + 200) toward the observed lift
EV10_MIN = 0.10                # "10%+ EV" record (any source, each prop once): rare, usually right as lines post
SCREENER_FIXED = {"devig": "LW-M", "min_books": 2, "max_odds": 500.0, "book": "FanDuel", "league": "NBA"}
SCREENER_ALT_GAP = 2.0         # a line this far from the pull's FanDuel main line is an alternate (dropped)
SCREENER_ALT_GAP_BY_MARKET = {"3PM": 1.0}   # threes: one make off the main line is already an alt rung (11/29)
NEAR_MISS_LOW_EV = -0.01       # "EV short" near misses: CNO EV in [-1%, 0] with BettingPros agreeing

# ---------------------------------------------------------------- alt ladder
ALT_MIN_EV = 0.04
ALT_MIN_SOURCES = 3
ALT_MAX_ODDS = 300
ALT_CAP = 0.5                  # u per rung

# ---------------------------------------------------------------- halftime live (experimental)
HALF_MIN_EV = 0.03
HALF_MIN_SOURCES = 3
HALF_BET_CAP = 0.5             # u per HALF BET
HALF_GAME_CAP = 1.5            # u per game
HALF_OVER_PACE = 0.25          # strong slow flag: first half <= 25% of the line ...
HALF_MIN_MINUTES = 12          # ... with 12+ first-half minutes
HALF_UNDER_PACE = 0.80         # strong fast flag: >= 80% of the line, still under
HALF_MIN_LINE = {"PTS": 14.5, "REB": 6.5, "AST": 4.5, "3PM": 2.5, "P+A": 20.5, "P+R": 20.5, "PRA": 20.5}
HALF_FOUL_FLAG = 3
HALF_MARGIN_FLAG = 20
HALF_SHRINK_N = 100            # expected-final share shrinks to 50% under this many rows

# ---------------------------------------------------------------- projection calibration (3PM, P+R)
CALIB_SHRINK_N = 200
USE_CALIBRATION = False        # off: display and tags use BettingPros' raw projection; calibrated value still logged

# ---------------------------------------------------------------- situation finder (candidate rules; never auto-adopted)
SITUATION_MIN_N = 100          # graded plays a split needs before it can be a candidate rule
SITUATION_P = 0.05             # and p below this that its average profit per play is really above 0
