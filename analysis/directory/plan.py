"""The pre-registered plan for the directory, as constants.

`docs/preregistration-directory.md` is the document; this is the half of it
that a program has to agree with, and `tests/test_directory.py` reads the
document and checks these against it -- the arrangement `analysis/real_record`
uses, for the same reason: a pre-registration the code quietly departs from is
a claim of discipline with no discipline under it.

Nothing here is a tunable. A pre-registered number that can be edited without
a commit is not pre-registered.
"""

#: One source at the start. Another is added by a new document, not an edit.
SOURCES = ("hyperliquid",)

#: Ten minutes of the public trades stream, opening when the run starts.
WINDOW_MINUTES = 10

#: The coin whose stream is listened to. One, so a window is a window.
COIN = "BTC"

#: The first this-many distinct addresses, in order of appearance.
ADDRESSES_TAKEN = 25

#: Days of fills and funding asked for, per address.
HISTORY_DAYS = 180

#: Fewer fills than this is not a record. About size, never about profit.
FEWEST_FILLS = 50

#: Fewer usable records than this and the run is recorded as "too few" and
#: nothing is posted about it.
FEWEST_USABLE_TO_PUBLISH = 10

#: A run in which fewer than this share of the usable records were read end to
#: end is published as a failure of the pipeline, not as a finding.
LEAST_READ_SHARE = 0.5

#: The cadence the workflow commits to.
CADENCE = "weekly, Sundays at 00:00 UTC"

#: The assumptions the numbers are measured under.
SPREAD = 0.0
VARIANTS = 1

ASSUMPTIONS = (
    "The spread is taken as zero and one version of the idea is assumed, the "
    "kindest possible pricing: a record that fails anyway fails even then, "
    "but one that clears has not been shown to clear at the spread it really "
    "paid.")

#: The line that is not crossed, where a future reader of the code meets it.
NOT_DONE = (
    "No address, name, verdict, rank or score is attached to any individual "
    "record. The directory holds counts across a whole sample and nothing "
    "finer.")

__all__ = ["SOURCES", "WINDOW_MINUTES", "COIN", "ADDRESSES_TAKEN",
           "HISTORY_DAYS", "FEWEST_FILLS", "FEWEST_USABLE_TO_PUBLISH",
           "LEAST_READ_SHARE", "CADENCE", "SPREAD", "VARIANTS",
           "ASSUMPTIONS", "NOT_DONE"]
