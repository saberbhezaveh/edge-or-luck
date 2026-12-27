"""The plan of the poll-based election forecasts (`docs/preregistration-polls.md`)."""

DOC = "docs/preregistration-polls.md"
RESULTS = "data/polls/polls.json"
BACKTEST = "data/polls/backtest.json"
SOURCE = "https://raw.githubusercontent.com/fivethirtyeight/data/master/pollster-ratings/raw_polls.csv"
SOURCE_PAGE = "https://github.com/fivethirtyeight/data"
CREDIT = "Polling data: FiveThirtyEight (CC BY 4.0)."
TYPES = ("Pres-G", "Sen-G", "Gov-G", "House-G")
HORIZON = 14
WINDOW = 30
HALF_LIFE = 10.0
MIN_POLLS = 3
FEWEST_TYPE = 30
TRAIN = range(2000, 2015)
TEST = (2016, 2018, 2020, 2022)
BOOTSTRAP = 2000
SEED = 20261227
FEWEST_LIVE = 30
