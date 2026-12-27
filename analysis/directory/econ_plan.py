"""The plan of the official economic-release forecasts (`docs/preregistration-econ.md`)."""

DOC = "docs/preregistration-econ.md"
DATA = "data/econ/bls.json"
BACKTEST = "data/econ/backtest.json"
STORE = "data/econ/forecasts.json"
API = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
CREDIT = "Data: U.S. Bureau of Labor Statistics."
SERIES = {"cpi": "CUSR0000SA0", "unemployment": "LNS14000000"}
FIRST_YEAR = 1999
CHUNK_YEARS = 10
WINDOWS = (6, 12, 24)
LAMBDAS = (0.0, 0.25, 0.5)
SIGMA_FLOOR = 0.05
STEP = 0.05                       # half of the 0.1 the figures are published in
BURN_IN = range(1999, 2006)
TRAIN = range(2006, 2016)
TEST = range(2016, 2026)
BOOTSTRAP = 2000
SEED = 20261227
FEWEST_LIVE = 30
OUTCOMES = ("lower", "same", "higher")
