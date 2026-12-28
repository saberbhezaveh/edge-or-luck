"""The plan of the weekly gasoline stocks forecasts (`docs/preregistration-gasoline.md`, written once the data are seen)."""

DATA = "data/econ/gasoline.json"
BACKTEST = "data/econ/gasoline-backtest.json"
STORE = "data/econ/gasoline-forecasts.json"
SOURCE = "https://www.eia.gov/dnav/pet/hist_xls/WGTSTUS1w.xls"
SERIES = "WGTSTUS1"                         # U.S. ending stocks of total gasoline, thousand barrels
CREDIT = "Data: U.S. Energy Information Administration."
CHECK_WEEK = "2026-12-18"
CHECK_FIGURE = 227200                       # thousand barrels, as EIA said (227.2 million)
CHECK_TOLERANCE = 100
CHECK_PREVIOUS_WEEK = "2026-12-11"
CHECK_CHANGE = 877                          # thousand barrels, as EIA said (+877,000)
CHECK_CHANGE_TOLERANCE = 2
