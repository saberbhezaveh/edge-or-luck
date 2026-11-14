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

#: The characters a two-number date is written with. Real exports use all
#: three: DEGIRO writes `19-12-2022`, CoinTracking and XTB write `18.01.2025`,
#: Schwab writes `11/01/2023` (`docs/real-exports-survey.md`). The ambiguity is
#: identical in all three, so they go through one machinery -- adding the
#: dash and the dot to the FORMATS without adding them here would have been
#: the same silent wrong day this module exists to stop, with a dash.
SEPARATORS = "/-."

#: A date written as two numbers and a year. `2026/03/02` and `2026-03-02` do
#: not match, because a four-digit year first is not ambiguous.
SLASHED = re.compile(r"^\s*(\d{1,2})([/.-])(\d{1,2})\2(\d{2,4})\b")

#: A trailing UTC offset or a `Z`, AND THE TIME IT FOLLOWS. Taken off before
#: parsing, deliberately and by us: `datetime.fromisoformat` grew the ability
#: to read `Z` in Python 3.11, so leaving it to the standard library would mean
#: the engine behaving ONE way in the Linux check (3.10), another on the Mac
#: (3.13) and another in the browser (Pyodide 3.14). An engine that reads a
#: file differently depending on where it runs is worse than one that cannot
#: read it.
#:
#: The time has to be in the pattern. The first version of this was
#: `[+-]\d{2}:?\d{2}$` on its own, which ate the YEAR off `02-Apr-2025` --
#: `-2025` is a sign and four digits -- and turned a date Saxo really writes
#: into `02-Apr`. An offset follows a clock; nothing else does.
OFFSET = re.compile(r"(\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?)\s*"
                    r"(Z|[+-]\d{2}:?\d{2})\s*$")


def without_offset(text: str) -> str:
    """The text with a trailing UTC offset taken off, the clock left alone."""
    return OFFSET.sub(r"\1", str(text))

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
         "%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M",
         # Found in real exports and ambiguous in no convention: Interactive
         # Brokers' flex writes `20230522`, Saxo writes `02-Apr-2025`, Revolut
         # writes `May 5, 2020, 10:10:57 PM` (`docs/real-exports-survey.md`).
         # A month's name cannot be mistaken for a day.
         "%Y%m%d",
         "%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d-%b-%Y",
         "%d %b %Y %H:%M:%S", "%d %b %Y %H:%M", "%d %b %Y",
         "%b %d, %Y, %I:%M:%S %p", "%b %d, %Y %H:%M:%S", "%b %d, %Y")


def _two_number(order: str):
    """The two-number formats for one reading, in all three separators."""
    first, second = ("%d", "%m") if order == DAY_FIRST else ("%m", "%d")
    out = []
    for mark in SEPARATORS:
        stamp = first + mark + second + mark + "%Y"
        out.extend((stamp + " %H:%M:%S", stamp + " %H:%M", stamp))
    return tuple(out)


FORMATS = {
    DAY_FIRST: PLAIN + _two_number(DAY_FIRST),
    MONTH_FIRST: PLAIN + _two_number(MONTH_FIRST),
    # What the reader did before this module existed, and what it still does
    # for a caller that has no file to look at: both orders, day first. A
    # record read through `read()` never gets here with a slashed date in it,
    # because `read()` settles the order first or refuses.
    EITHER: PLAIN + _two_number(DAY_FIRST) + _two_number(MONTH_FIRST),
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
    if not found or len(found.group(4)) != 4:
        # A two-digit year is a THIRD ambiguity -- `23/12/24` could be the 23rd
        # of December 2024 or the 24th of December 2023 -- so such a cell is
        # evidence of nothing and is refused by name (`two_digit_year`).
        return None
    first, second = int(found.group(1)), int(found.group(3))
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
        return ("The dates in this file are written as two numbers and a "
                "year, like 03/02/2026, which is 2 March in one convention "
                "and 3 February "
                "in the other. Nothing in the file settles which, so they were "
                "read as {} because that is what the submitter said."
                .format(READ_AS[order]))
    return ("The dates in this file are written as two numbers and a year, "
            "like 03/02/2026, which is 2 March in one convention and 3 "
            "February in the other. "
            "They were read as {}, because {} is in the file and can only be "
            "read that way.".format(READ_AS[order], evidence))


def two_digit_year(values):
    """The first cell written with a two-digit year, or None.

    InvestEngine writes `23/12/24 15:18:12` (`docs/real-exports-survey.md`).
    Three readings, nothing to settle them, and one of them is not even in the
    same year -- so it is refused rather than asked about: a submitter can be
    asked which way round two numbers are, but asking which of three readings
    of their own file is right is asking them to do our job.
    """
    for value in values:
        found = SLASHED.match(str(value or ""))
        if found and len(found.group(4)) == 2:
            return str(value).strip()
    return None


def no_year(cell) -> str:
    return ("A date in this file is written {!r}, with a two-digit year. Three "
            "numbers of two digits each can be a day, a month and a year in "
            "more than one order, and one of those readings is not even in the "
            "same year -- nothing in the file settles which, so it is not read. "
            "Export the file again with four-digit years (2026-03-02, or "
            "03/02/2026).".format(cell))


def offset_in(values):
    """The first cell carrying a UTC offset, or None."""
    for value in values:
        text = str(value or "").strip()
        if text and OFFSET.search(text.replace("T", " ")):
            return text
    return None


def about_the_offset(cell) -> str:
    """What was done with an offset, and why it is not a loss.

    `engine/sessions.py` has said since `p0b` that a file's clock is read as
    the file's own -- "00:00 UTC" means 00:00 in whatever zone the file is
    written in, and the three-boundary clause stands in for the zone the file
    does not state. So an offset is dropped and the wall clock kept, which is
    the trader's own day, and nothing the engine measures uses the mapping to
    absolute time.
    """
    return ("Some times in this file carry a UTC offset ({!r}). The offset was "
            "not applied: this report reads a file's clock as the file's own, "
            "and groups trades by the day in that clock -- which is the day the "
            "trading happened in, and is why the day boundary is tested at "
            "three different hours rather than trusted."
            .format(cell))


AMBIGUOUS = (
    "The dates in this file are written as two numbers and a year, like "
    "03/02/2026 -- or 03-02-2026, or 03.02.2026, which carry the same two "
    "readings. That is 2 March in one convention and 3 February in the other, "
    "and nothing in this "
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


__all__ = ["SLASHED", "SEPARATORS", "OFFSET", "DAY_FIRST", "MONTH_FIRST",
           "EITHER", "BOTH", "READ_AS", "FORMATS", "PLAIN",
           "slashed", "order_in", "why", "AMBIGUOUS", "contradictory",
           "two_digit_year", "no_year", "offset_in", "about_the_offset",
           "without_offset"]
