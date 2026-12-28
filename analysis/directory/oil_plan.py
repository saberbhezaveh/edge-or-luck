"""The plan of the weekly crude oil stocks forecasts (`docs/preregistration-oil.md`)."""

DOC = "docs/preregistration-oil.md"
DATA = "data/econ/oil.json"
BACKTEST = "data/econ/oil-backtest.json"
STORE = "data/econ/oil-forecasts.json"
SOURCE = "https://www.eia.gov/dnav/pet/hist_xls/WCESTUS1w.xls"
SERIES = "WCESTUS1"
CREDIT = "Data: U.S. Energy Information Administration."
CHECK_WEEK = "2026-07-17"
CHECK_FIGURE = 411700                      # thousand barrels, as EIA said (411.7 million)
CHECK_TOLERANCE = 100                      # thousand barrels
YEARS = (5, 10, 15)
PSEUDO = (0.5, 1.0, 2.0)
BURN_IN = range(1983, 2000)
TRAIN = range(2000, 2015)
TEST = range(2015, 2026)
FIRST_EVIDENCE_YEAR = 1983
BOOTSTRAP = 2000
SEED = 20261229
FEWEST_LIVE = 30
STALE_AFTER_DAYS = 28
PAGE_DIR = "oil"
INDEX = "oil.html"
