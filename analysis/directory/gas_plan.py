"""The plan of the weekly natural gas storage forecasts (`docs/preregistration-gas.md`, written once the data are seen)."""

DATA = "data/econ/gas.json"
BACKTEST = "data/econ/gas-backtest.json"
STORE = "data/econ/gas-forecasts.json"
SOURCES = ("https://www.eia.gov/dnav/ng/hist_xls/NW2_EPG0_SWO_R48_BCFw.xls",
           "https://www.eia.gov/dnav/ng/hist_xls/WGTSTUS1w.xls")
SERIES = "NW2_EPG0_SWO_R48_BCF"
CREDIT = "Data: U.S. Energy Information Administration."
CHECK_WEEK = "2026-12-18"
CHECK_FIGURE = 3655                        # billion cubic feet, as EIA said (Total, Lower 48)
CHECK_PREVIOUS = 3756                      # the week before, 2026-12-11
DOC = "docs/preregistration-gas.md"
USUAL_YEARS = 5
LAG_DAYS = 14
MEANS = (1, 2, 4)                          # M: how many weeks of deviations are averaged
PSEUDO = (0.5, 1.0, 2.0)
BURN_IN = range(2015, 2016)
TRAIN = range(2016, 2021)
TEST = range(2021, 2026)
BOOTSTRAP = 2000
SEED = 20261230
FEWEST_LIVE = 30
STALE_AFTER_DAYS = 28
PAGE_DIR = "gas"
INDEX = "gas.html"
