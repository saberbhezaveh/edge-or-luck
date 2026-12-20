"""The pre-registered plan for the weekly calibration, as constants.

`docs/preregistration-calibration-weekly.md` is the document; this is the half
of it that a program has to agree with, and `tests/test_calibration_weekly.py` reads
the document and checks these against it. Nothing here is a tunable.
"""

SOURCE = "polymarket_calibration"
DOC = "docs/preregistration-calibration-weekly.md"

GAMMA = "https://gamma-api.polymarket.com"
DATA_API = "https://data-api.polymarket.com"

#: Traded volume over a market's life, in dollars. About size, never outcome.
VOLUME_FLOOR = 10_000

#: Days before the market closed at which its Yes price is read.
HORIZONS_DAYS = (7, 1)

#: Ten equal bins of the price.
BINS = 10

#: A point older than this, at the moment asked, is a stale price.
STALE_HOURS = 12

#: A price outside these is a market whose answer was already known.
DECIDED_BELOW, DECIDED_ABOVE = 0.01, 0.99

#: Fewest markets in a bin before it may be called above or below its price.
FEWEST_IN_BIN = 30

#: Fewer markets than this in a week at the 1-day horizon: nothing is posted.
FEWEST_IN_WEEK = 30

#: The first run looks back this many weeks.
FIRST_WINDOW_WEEKS = 8

#: The closed-market list is read by scheduled end date: this many days before
#: the window starts and this many after it ends (see the third amendment).
LOOK_BACK_DAYS = 120
LOOK_AHEAD_DAYS = 60

WILSON_Z = 1.96

CADENCE = "weekly, Tuesdays at 14:00 UTC"

#: The reasons a listed market is not counted, in the order they are tried.
REJECTIONS = ("not_resolved", "not_yes_no", "not_decisive", "negrisk")
