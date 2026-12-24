"""The pre-registered plan for calibration by topic, as constants.

`docs/preregistration-calibration-topics.md` is the document; this is the half
of it that a program has to agree with, and `tests/test_calibtopics.py` reads
the document and checks these against it. Nothing here is a tunable.
"""

SOURCE = "polymarket_calibration_topics"
DOC = "docs/preregistration-calibration-topics.md"

#: (group, the venue words that give a market to it), in the order tried.
GROUPS = (
    ("Crypto", ("crypto", "crypto prices")),
    ("Sports", ("sports", "games")),
    ("Politics and elections", ("politics", "elections", "global elections",
                                "us election", "midterms")),
    ("World affairs", ("geopolitics", "world", "middle east",
                       "military actions")),
    ("Finance", ("finance", "stocks", "equities")),
    ("Technology", ("tech", "ai", "big tech", "ai releases")),
    ("Culture", ("culture", "gaming")),
)
OTHER = "Other topics"
UNLABELLED = "Unlabelled"

#: Fewest counted markets at the one-day horizon before a group is reported
#: alone, and fewest in a bin before it may be called above or below its price.
FEWEST_IN_GROUP = 100
FEWEST_IN_BIN = 100

#: A study is posted only if at least this many groups are reported alone.
FEWEST_GROUPS = 3

#: The window of the first edition: the weekly calibration's first edition.
FIRST_FROM = "2026-10-25T18:15:52+00:00"
FIRST_TO = "2026-12-20T18:15:52+00:00"
WEEKLY_FIRST_COUNTED = 4044

NONE_STOOD_OUT = "No group of markets stood out from the others in this sample."
