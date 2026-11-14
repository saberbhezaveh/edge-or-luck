"""Which way round a slashed date is written, settled from the whole file.

Task `p5k`, and it was found by probing the reader rather than by reading it.

`03/02/2026` is 3 February to most of the world, which writes the day first,
and 2 March in the United States, which writes the month first. The reader's format list held BOTH orders, day-first before
month-first, and tried them in turn until one parsed -- so every date from a US
broker's export that could be read either way was read the wrong way, silently.
It is not a cosmetic wrong: the day is what the clustered error groups by, so
scattering a record's trades into other months moves the one number `G2` is
about, and nothing on the sheet would have said a word.

A per-row parse cannot do better, because the evidence is not in the row. It is
in the file: ONE date with a day above 12 settles the order for all of them. So
the order is read off every date cell at once, and when the file does not
settle it, it is asked rather than assumed -- the same arrangement as the column
mapping, which is also a guess the submitter confirms rather than one we make.

Nothing here parses a date. It decides which formats `engine.record._moment` is
allowed to try, which is the only way to make sure a date is never read under a
convention nobody chose.
"""
import re

#: A date written with slashes and a four- or two-digit year at the end. Two
#: numbers and a year is the whole of the ambiguity; `2026/03/02` is not
#: ambiguous and does not match.
SLASHED = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/(\d{2,4})\b")

DAY_FIRST = "day first"
MONTH_FIRST = "month first"
#: The file holds slashed dates and does not say which order they are in.
EITHER = "either"
#: The file holds dates that cannot all be in the same order.
BOTH = "both"

READ_AS = {DAY_FIRST: "day/month/year", MONTH_FIRST: "month/day/year"}

#: The formats each order allows. The unambiguous ones are in every list,
#: because a file may hold both kinds and an ISO date means one thing.
PLAIN = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d",
         "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M", "%Y/%m/%d",
         "%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M")
FORMATS = {
    DAY_FIRST: PLAIN + ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"),
    MONTH_FIRST: PLAIN + ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%m/%d/%Y"),
    # What the reader did before this module existed, and what it still does
    # for a caller that has no file to look at: both orders, day first. A
    # record read through `read()` never gets here with a slashed date in it,
    # because `read()` settles the order first or refuses.
    EITHER: PLAIN + ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
                     "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%m/%d/%Y"),
}
FORMATS[BOTH] = FORMATS[EITHER]


def _pair(value):
    """The two leading numbers of a slashed date, if it could be a date at all.

    `13/40/2025` matches the pattern and is not a date in either order. It is
    not evidence of anything -- and an earlier version of this module read it
    as evidence of BOTH, which turned one broken cell into a refusal about
    conventions and, worse, stopped the reader before it had collected the
    rest of the file's problems. Found by an existing test:
    `test_every_problem_is_reported_at_once_not_the_first_one`.
    """
    found = SLASHED.match(str(value or ""))
    if not found:
        return None
    first, second = int(found.group(1)), int(found.group(2))
    one_way = 1 <= first <= 31 and 1 <= second <= 12
    other_way = 1 <= first <= 12 and 1 <= second <= 31
    if not (one_way or other_way):
        return None
    return first, second


def slashed(values) -> bool:
    """Whether anything in this file is a date whose order could be either."""
    return any(_pair(value) for value in values)


def order_in(values):
    """The order every slashed date in these cells must be in.

    Returns `(order, evidence)`. `evidence` is the cell that settled it, so
    that the sheet can say WHY it was read that way rather than asking to be
    believed. A file with no slashed dates in it comes back as EITHER with no
    evidence, and a caller looking at one should ask `slashed()` first.
    """
    day_first = month_first = None
    for value in values:
        both = _pair(value)
        if both is None:
            continue
        first, second = both
        # Evidence, not merely a big number: the OTHER component has to be a
        # possible month, or the cell is broken rather than informative.
        if first > 12 and second <= 12 and day_first is None:
            day_first = str(value).strip()
        if second > 12 and first <= 12 and month_first is None:
            month_first = str(value).strip()
    if day_first and month_first:
        return BOTH, (day_first, month_first)
    if day_first:
        return DAY_FIRST, day_first
    if month_first:
        return MONTH_FIRST, month_first
    return EITHER, None


def why(order: str, evidence) -> str:
    """The disclosure. It goes on the sheet, because the reading was a choice."""
    if evidence is None:
        return ("The dates in this file are written with slashes, like "
                "03/02/2026, which is 2 March in one convention and 3 February "
                "in the other. Nothing in the file settles which, so they were "
                "read as {} because that is what the submitter said."
                .format(READ_AS[order]))
    return ("The dates in this file are written with slashes, like 03/02/2026, "
            "which is 2 March in one convention and 3 February in the other. "
            "They were read as {}, because {} is in the file and can only be "
            "read that way.".format(READ_AS[order], evidence))


AMBIGUOUS = (
    "The dates in this file are written with slashes, like 03/02/2026. That is "
    "2 March in one convention and 3 February in the other, and nothing in this "
    "file settles which -- not one date in it has a day above 12. Read the wrong "
    "way round, the trades move into other months, which changes what this "
    "report measures and would change its verdict without saying so. So it is "
    "not read until somebody says which order the dates are in: tell us on the "
    "page, or export the file again with its dates written 2026-03-02."
)


def contradictory(evidence) -> str:
    first, second = evidence
    return ("The dates in this file cannot all be in the same order: {} can "
            "only be day/month/year, and {} can only be month/day/year. One "
            "file, two conventions, and nothing here can tell which rows are "
            "in which -- so it is refused rather than half read. If the export "
            "was assembled from two sources, send them separately."
            .format(first, second))


__all__ = ["SLASHED", "DAY_FIRST", "MONTH_FIRST", "EITHER", "BOTH", "READ_AS",
           "FORMATS", "PLAIN", "slashed", "order_in", "why", "AMBIGUOUS",
           "contradictory"]
