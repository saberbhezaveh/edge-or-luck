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
