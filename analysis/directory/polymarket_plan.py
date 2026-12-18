"""The pre-registered plan for the Polymarket source, as constants.

`docs/preregistration-directory-polymarket.md` is the document; this is the
half of it that a program has to agree with, and `tests/test_polymarket_plan.py`
reads the document and checks these against it. Nothing here is a tunable.
"""
import datetime as dt

SOURCE = "polymarket"

#: Ten minutes of the venue's trade feed, both sides of every fill.
WINDOW_MINUTES = 10

#: The first this-many distinct wallets, in order of first appearance.
ADDRESSES_TAKEN = 25

#: Days of trades and activity asked for, per wallet ...
HISTORY_DAYS = 180

#: ... but never from before this day: the fee schedule the engine holds took
#: effect then (`engine.markets.prediction.TABLE_IN_FORCE_FROM`).
HISTORY_NOT_BEFORE = dt.date(2026, 10, 1)

#: Fewer trades than this is not a record; more than the ceiling cannot be read
#: in one run. Both are about size, never about profit.
FEWEST_FILLS = 50
MOST_FILLS = 100_000         # provisional; see Amendment 1 of the document

#: The same publishing rules as the first source.
FEWEST_USABLE_TO_PUBLISH = 10
LEAST_READ_SHARE = 0.5

#: The cadence the workflow commits to.
CADENCE = "weekly, Wednesdays at 00:00 UTC"

#: Every trade is priced at this category's published rate, which is zero:
#: the kindest case, stated, as the zero spread is on the other venue.
PRICED_AS = "geopolitics"

__all__ = ["SOURCE", "WINDOW_MINUTES", "ADDRESSES_TAKEN", "HISTORY_DAYS",
           "HISTORY_NOT_BEFORE", "FEWEST_FILLS", "MOST_FILLS",
           "FEWEST_USABLE_TO_PUBLISH", "LEAST_READ_SHARE", "CADENCE",
           "PRICED_AS"]
