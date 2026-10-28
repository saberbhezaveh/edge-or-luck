"""The pre-registered plan, as constants, so the code cannot drift from it.

`docs/preregistration-real-record.md` is the document; this is the half of it
that a program has to agree with, and `tests/test_real_record.py` reads the
document and checks these against it. The same arrangement `p7b` used for the
session boundary, for the same reason: a pre-registration the code quietly
departs from is a claim of discipline with no discipline under it.

Nothing here is a tunable and nothing here belongs in `config.toml`. A
pre-registered number that can be edited without a commit is not
pre-registered -- the argument `analysis/candidates.py` already makes for the
published R-squared it is scored against.
"""
import datetime as dt

#: The venue. Chosen because fills AND funding are both public and need no
#: authentication, which no other venue surveyed offers.
VENUE = "hyperliquid"

#: The coin whose public trade stream is listened to. One, so that the window
#: is a window and not a search across markets.
COIN = "BTC"

#: Minutes of the public `trades` stream to collect addresses from, starting
#: at the first 00:00 UTC after the document was committed.
WINDOW_MINUTES = 10

#: Which midnight that resolved to. The document was committed as 34741d4 at
#: 2026-10-25 05:30:49 UTC, so the first 00:00 UTC after it is the one below.
#: Amendment 1 of the document records the same arithmetic. A missed window is
#: recorded as missed and NOT moved to the next convenient midnight.
WINDOW_STARTS = dt.datetime(2026, 10, 26, 0, 0, 0, tzinfo=dt.timezone.utc)

#: The commit the window was measured from, so the arithmetic is checkable.
FROM_COMMIT = "34741d4"

#: Distinct addresses taken, in the order they first appear.
ADDRESSES_TAKEN = 25

#: Days of history fetched for each of them.
HISTORY_DAYS = 180

#: Fewer fills than this is not a record: the sheet would say so and we would
#: learn nothing about the pipeline. A usability filter and not an outcome
#: filter -- it is about size, never about profit. The number dropped by it is
#: reported.
FEWEST_FILLS = 50

#: How many survive to be inspected. Fewer is reported as fewer.
RECORDS_WANTED = 10

#: What the sheet calls it when a verdict moves with the rule below -- beside
#: `pairing` (p5e) and `session boundary` (p7b), and for the same reason.
NAMED = "funding attribution"

#: The rule itself, in the words the document fixed it in.
FUNDING_RULE = (
    "Each funding payment is split across the lots open in that coin at that "
    "moment, in proportion to their size. A payment that finds no open lot at "
    "its moment is reported, not dropped.")

#: The line that is not crossed. Here so that a future reader of the code
#: meets it without having to go looking for the document.
NOT_DONE = (
    "No signed report is issued for any address, no sheet produced here is "
    "shown to anyone, and no document or commit attaches a verdict to an "
    "address. Verdicts are reported only as a count across the whole set.")

__all__ = ["VENUE", "COIN", "WINDOW_MINUTES", "WINDOW_STARTS", "FROM_COMMIT", "ADDRESSES_TAKEN", "HISTORY_DAYS",
           "FEWEST_FILLS", "RECORDS_WANTED", "NAMED", "FUNDING_RULE", "NOT_DONE"]
