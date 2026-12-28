"""The plan of the weekly jobless-claims forecasts (`docs/preregistration-claims.md`)."""

DOC = "docs/preregistration-claims.md"
DATA = "data/econ/claims.json"
BACKTEST = "data/econ/claims-backtest.json"
STORE = "data/econ/claims-forecasts.json"
SOURCE = "https://oui.doleta.gov/unemploy/csv/ar539.csv"
CREDIT = "Data: U.S. Department of Labor, Employment and Training Administration."
JURISDICTIONS = 53                        # 50 states, DC, Puerto Rico, Virgin Islands
CHECK_WEEK = "2026-12-05"
CHECK_FIGURE = 264267
YEARS = (5, 10, 15)
PSEUDO = (0.5, 1.0, 2.0)
EXCLUDED_YEARS = (2020, 2021)
BURN_IN = range(1987, 2000)
TRAIN = range(2000, 2015)
TEST = range(2015, 2026)
BOOTSTRAP = 2000
SEED = 20261228
FEWEST_LIVE = 30
STALE_AFTER_DAYS = 28
PAGE_DIR = "claims"
INDEX = "claims.html"
