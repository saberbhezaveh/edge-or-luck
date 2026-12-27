"""The plan of the NFL forecasts, as constants (`docs/preregistration-nfl.md`)."""

DOC = "docs/preregistration-nfl.md"
RESULTS = "data/nfl/games.json"
BACKTEST = "data/nfl/backtest.json"
STORE = "data/nfl/forecasts.json"
SOURCE = "https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv"
SOURCE_PAGE = "https://github.com/nflverse/nflverse-data"
CREDIT = "NFL data from nflverse (CC BY 4.0)."
CODES = {"OAK": "LV", "SD": "LAC", "STL": "LA"}

START = 1500.0
REGRESS = 1 / 3
KS = (10, 15, 20, 25)
HFAS = (30, 48, 65)
MOVS = (False, True)
BURN_IN = range(1999, 2006)
TRAIN = range(2006, 2016)
TEST = range(2016, 2026)
BOOTSTRAP = 2000
SEED = 20261227
FEWEST_LIVE = 30
MIN_HOURS_AHEAD = 24
WINDOW_DAYS = (2, 8)
STALE_AFTER_DAYS = 3
