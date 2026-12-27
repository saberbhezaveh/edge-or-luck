"""The plan of the season forecasts, as constants.

`docs/preregistration-season.md` is the document; this is the half of it a
program has to agree with, and `tests/test_season.py` reads both.
"""

DOC = "docs/preregistration-season.md"
BACKTEST = "data/football/season-backtest.json"
STORE = "data/football/season.json"

QUESTIONS = ("first", "top4", "bottom3")
TOP, BOTTOM = 4, 3
SIMULATIONS = 20_000
SEED = 20261227
SNAPSHOT_FRACTION = 0.5
BOOTSTRAP = 2000
FEWEST_RESOLVED = 15          # resolved questions before a verdict
FEWEST_LEFT = 10              # matches left in a season, to forecast it live
CYCLE_START = "2027-01-02"    # the Saturday the weekly order starts from
TEST_SEASONS = ("2022-23", "2023-24", "2024-25", "2025-26")
