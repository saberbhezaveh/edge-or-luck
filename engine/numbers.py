"""Which character is the decimal point, settled from the whole file.

Task `p5l`, and it is the third bug of one family. `engine/dates.py` has the
argument; this is the same argument about a different character.

`engine.record._number` read a cell by deleting every comma in it:

    float(str(value).replace(",", "").replace("$", ""))

So `1,000` became a thousand, which is what a US file means -- and `40,5` out
of any file written the European way became **405**, and `40,51` became
**4051**. A hundredfold error in a price, silently, with nothing on the sheet.
A comma is a thousands separator in one convention and the decimal point in the
other, exactly as 03/02/2026 is two different days.

As with the dates, one cell cannot settle it and the file usually can:

  * `40.51` -- a dot with two digits after it is a decimal point; no grouping
    puts two digits in a group.
  * `1,234,567` -- two commas in one number are grouping.
  * `1.000,50` -- both characters, so the LAST one is the decimal point.
  * `0,100` -- grouping never follows a lone leading zero, so that comma is a
    decimal point.
  * `1,000` -- genuinely either. One thousand, or one. Nothing in the cell
    says.

So every numeric cell is asked which decimal points it ALLOWS, and the answers
are intersected. One survivor settles the file. Both surviving means the file
does not settle it and the submitter is asked. None surviving means the file
contradicts itself and is refused.

Reading a number is also where a currency symbol and an accounting negative are
dealt with, because they are the same question -- what does this cell say --
and because `(40.51)` used to come back as "not a number" from a reader that
had already thrown away the dollar sign next to it.
"""
import re

DOT = "dot"
COMMA = "comma"
#: Both readings survive: the file does not settle it.
EITHER = "either"
#: Neither reading survives: the file contradicts itself.
NONE = "none"

#: How each reading writes a thousand and a half. These are the words the page
#: offers, so there is one vocabulary for the two conventions.
WRITTEN_AS = {DOT: "1,000.50", COMMA: "1.000,50"}

OTHER = {DOT: ",", COMMA: "."}
MINE = {DOT: ".", COMMA: ","}

#: Stripped, not interpreted. Nothing this report measures is in a currency --
#: every number on the sheet is a ratio, a count or a share -- so the symbol
#: carries nothing we could use and nothing we could lose. A file in two
#: currencies is a real problem and NOT one this catches; no part of this
#: product knows what currency a record is in.
MONEY = "$€£¥₺₹"

#: `%s` is the separator. Grouping never starts with a zero -- `0,100` is
#: not a grouped number in any convention, so that comma is a decimal
#: point -- and never puts anything but three digits in a group.
_GROUPED = r"^[1-9]\d{0,2}(?:%s\d{3})+$"
_DIGITS = re.compile(r"\d")


def _bare(text: str) -> str:
    """The cell with its money, spaces and accounting brackets taken off."""
    out = str(text).strip()
    for symbol in MONEY:
        out = out.replace(symbol, "")
    out = out.replace(" ", "").replace(" ", "").replace(" ", "")
    out = out.strip()
    if out.startswith("(") and out.endswith(")"):
        # The accounting negative. A convention, not a guess: nothing else is
        # written in brackets in a column of money.
        out = "-" + out[1:-1].strip()
    return out


def _grouped_by(text: str, separator: str) -> bool:
    """Whether this cell could be grouping by `separator` and nothing else."""
    digits = text.lstrip("+-")
    return re.match(_GROUPED % re.escape(separator), digits) is not None


def possible(cell) -> frozenset:
    """Which characters could be the decimal point, for this cell alone.

    A cell with no separator in it allows both and is no evidence. Everything
    else narrows it, and the narrowing is what the file is read by.
    """
    text = _bare(cell)
    if not _DIGITS.search(text):
        return frozenset((DOT, COMMA))
    dots, commas = text.count("."), text.count(",")
    if dots and commas:
        # Both appear, so the last one is the decimal point and the other is
        # grouping. `1.000,50` and `1,000.50` are both unambiguous.
        return frozenset((COMMA,)) if text.rfind(",") > text.rfind(".") \
            else frozenset((DOT,))
    for which, separator in ((DOT, "."), (COMMA, ",")):
        if not text.count(separator):
            continue
        many = text.count(separator) > 1
        grouped = _grouped_by(text, separator)
        if many:
            # Two of them cannot both be a decimal point.
            return frozenset((COMMA,)) if which == DOT else frozenset((DOT,))
        if grouped:
            # `1,000`: a thousand under one reading, one under the other.
            return frozenset((DOT, COMMA))
        # A single separator that cannot be grouping is the decimal point.
        return frozenset((which,))
    return frozenset((DOT, COMMA))


def separator_in(values):
    """The decimal point every numeric cell in these values allows.

    Returns `(which, evidence)`. `evidence` is the cell that narrowed it, kept
    so the sheet can say why it was read that way rather than asking to be
    believed.
    """
    left, evidence = frozenset((DOT, COMMA)), None
    for value in values:
        if value is None or str(value).strip() == "":
            continue
        allows = possible(value)
        if allows == left or not (left - allows):
            continue
        narrowed = left & allows
        if not narrowed:
            # Both cells are named: one of them ruled out a reading and the
            # other rules out the one that was left, and a submitter looking
            # for the inconsistency needs both. Saxo Bank's own export does
            # this inside ONE column -- `-2379,35` on a trade and `1.83` on a
            # dividend (`p5n`).
            return NONE, (evidence, str(value).strip())
        left, evidence = narrowed, str(value).strip()
    if len(left) == 1:
        return next(iter(left)), evidence
    return EITHER, None


def written(cell) -> bool:
    """Whether this cell has a separator in it to decide about at all."""
    text = _bare(cell)
    return bool(_DIGITS.search(text)) and ("." in text or "," in text)


def as_number(cell, decimal: str = DOT) -> float:
    """One cell as a float, under one reading. Raises ValueError like float().

    The other character is removed only where it could really be grouping, so
    a reader told `dot` cannot quietly turn `40,5` into 405: that cell is not a
    number under that reading, and saying so is the whole point of being told.
    """
    text = _bare(cell)
    mine, other = MINE[decimal], OTHER[decimal]
    sign = ""
    if text[:1] in ("-", "+"):
        sign, text = text[0], text[1:]
    whole, point, fraction = text.rpartition(mine)
    if not point:
        whole, fraction = text, ""
    if other in whole and not _grouped_by(whole, other):
        raise ValueError("{!r} is not a number written with {} as the decimal "
                         "point".format(str(cell).strip(), decimal))
    if other in fraction:
        raise ValueError("{!r} has a separator after its decimal point"
                         .format(str(cell).strip()))
    whole = whole.replace(other, "")
    return float(sign + whole + ("." + fraction if point else ""))


def why(which: str, evidence) -> str:
    """The disclosure. The reading was a choice, so it goes on the sheet."""
    if evidence is None:
        return ("The numbers in this file use a comma, and a comma is the "
                "thousands separator in one convention and the decimal point "
                "in the other. Nothing in the file settles which, so they were "
                "read as {} because that is what the submitter said."
                .format(WRITTEN_AS[which]))
    return ("The numbers in this file use both a comma and a dot, or a comma "
            "that could be either. They were read as {}, because {} is in the "
            "file and can only be read that way."
            .format(WRITTEN_AS[which], evidence))


AMBIGUOUS = (
    "The numbers in this file are written with a comma, like 1,000, and a comma "
    "is the thousands separator in one convention and the decimal point in the "
    "other -- so that cell is either a thousand or it is one. Nothing in this "
    "file settles which. Read the wrong way round, every size and price in it is "
    "out by a factor of a thousand, so it is not read until somebody says which: "
    "tell us on the page, or export the file again with no thousands separators "
    "at all."
)


def contradictory(evidence) -> str:
    first, second = (evidence if isinstance(evidence, tuple)
                     else (evidence, evidence))
    return ("The numbers in this file cannot all be written the same way: {} "
            "and {} rule out both readings between them -- one of them is only "
            "a number if the comma is the decimal point, the other only if the "
            "dot is. Nothing here can tell which cells are in which "
            "convention, so the file is refused rather than half read. If it "
            "was put together from two exports, send them separately."
            .format(first, second))


__all__ = ["DOT", "COMMA", "EITHER", "NONE", "WRITTEN_AS", "MONEY", "possible",
           "separator_in", "written", "as_number", "why", "AMBIGUOUS",
           "contradictory"]
