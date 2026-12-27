"""The plan of the football forecasts, as constants.

`docs/preregistration-football.md` is the document; this is the half of it a
program has to agree with, and `tests/test_football.py` reads both.
"""

DOC = "docs/preregistration-football.md"
STORE = "data/football/results.json"
RAW = "https://raw.githubusercontent.com/openfootball/football.json/master/{season}/{league}.json"

LEAGUES = ("en.1", "de.1", "es.1", "it.1", "fr.1")
FIRST_SEASON = 2014          # the season 2014-15

M = 1.35                     # goals per side, the prior of attack and defence
HOME_DEFAULT, AWAY_DEFAULT = 1.5, 1.2
FEWEST_LEAGUE_MATCHES = 50   # before that, the defaults above
FEWEST_TEAM_MATCHES = 5      # a match is scored only if both teams have this many
MAX_GOALS = 10

HALF_LIVES = (180, 365, 730)  # days
KS = (3, 6, 12)

BURN_IN = ("2014-15", "2015-16")
TRAIN = ("2016-17", "2017-18", "2018-19", "2019-20", "2020-21", "2021-22")
TEST = ("2022-23", "2023-24", "2024-25", "2025-26")

BOOTSTRAP = 2000
SEED = 20261227
FEWEST_LIVE = 30             # live matches before a verdict
MIN_HOURS_AHEAD = 24

#: A league is forecast only if no match older than this many days is still without a score.
STALE_AFTER_DAYS = 3

# The current season comes from football-data.org (free plan), read with a token
# kept as a GitHub secret. Its rows are used in memory and never written to the
# repository; only our own forecasts and their scores are.
LIVE_API = "https://api.football-data.org/v4/competitions/{code}/matches?season={year}"
LIVE_CODES = {"en.1": "PL", "de.1": "BL1", "es.1": "PD", "it.1": "SA", "fr.1": "FL1"}
LIVE_TOKEN_ENV = "FOOTBALL_DATA_TOKEN"
LIVE_CREDIT = "Football data provided by the Football-Data.org API."
SOURCE_CHECK = "data/football/source-check.json"
#: API club name -> the name used in our history, for the few clubs whose names
#: differ by more than legal tags. Filled only after a source check shows them.
ALIASES = {}

#: A match with one of these statuses is known not to have been played on its
#: date; it does not make a league "stale". Anything else without a score does.
EXCUSED_STATUSES = ("POSTPONED", "CANCELLED", "SUSPENDED")
