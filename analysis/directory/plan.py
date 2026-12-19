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
SOURCES = ("hyperliquid", "polymarket", "hip3")

#: The sources one scheduled run of the Sunday workflow records. The second
#: source has its own document, its own cadence and its own workflow.
SUNDAY = ("hyperliquid",)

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

#: The watch list (docs/preregistration-directory.md, "The watch list").
#: The most Traders followed at once; nobody is dropped to make room.
WATCH_MAX = 200

#: A Trader's score is this many times the lower end of the Wilson interval
#: of the share of its taken tests that it passed, at this z.
SCORE_OUT_OF = 1000
WILSON_Z = 1.96

#: The name of the secret that seals the addresses of the Traders.
WATCH_KEY = "DIRECTORY_KEY"

#: The line that is not crossed, where a future reader of the code meets it.
NOT_DONE = (
    "No address or name is attached to any individual record, and no address "
    "is ever readable. A record that passes may be given a pseudonym and a "
    "score, and nothing finer than that.")

__all__ = ["SOURCES", "WINDOW_MINUTES", "COIN", "ADDRESSES_TAKEN",
           "HISTORY_DAYS", "FEWEST_FILLS", "FEWEST_USABLE_TO_PUBLISH",
           "LEAST_READ_SHARE", "CADENCE", "SPREAD", "VARIANTS",
           "ASSUMPTIONS", "NOT_DONE", "WATCH_MAX", "SCORE_OUT_OF", "WILSON_Z",
           "WATCH_KEY"]
