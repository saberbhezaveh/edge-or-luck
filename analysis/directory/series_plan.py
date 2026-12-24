"""The plan of the mini-series, as constants.

`docs/preregistration-series.md` is the document; this is the half of it that
a program has to agree with, and `tests/test_series.py` reads both.
"""

DOC = "docs/preregistration-series.md"
SLUG = "nineties"
PAGE = "series/nineties.html"
SOURCE_WORD = "Polymarket"          # every text says where the data comes from

#: Days after the series' Monday: question, answer, question, answer.
DAYS = (0, 3, 7, 10)
KINDS = ("question-high", "answer-high", "question-low", "answer-low")

#: A post goes out on its day or up to this many days later, never after.
LATE_DAYS = 3

#: The two ends of the price scale, as bin numbers of the ten bins (the high
#: bin is [0.9, 1], the low bin is [0, 0.1)), at the one-day horizon.
HIGH_BIN, LOW_BIN, HORIZON = 9, 0, "1"

#: A topic is shown at an end only with at least this many markets in that bin.
#: The pooled row (all topics) is shown whenever it has that many. No number of
#: topics is required beside it (amendment 1: it was 3 before the counts were read).
FEWEST_IN_BIN = 100
FEWEST_GROUPS = 0

#: The guesses offered, the same for both questions, fixed before any result.
POLL = ("Under 2%", "2% to 5%", "5% to 10%", "Over 10%")
POLL_HOURS = 72

POOLED = "All topics"
