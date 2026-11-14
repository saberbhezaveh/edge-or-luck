"""Fills into closed positions, by the rule `docs/preregistration-fill-pairing.md` fixed.

Three of the four common futures exports give one row per fill rather than one
per closed position. A fill is not a trade: bought 2 at 5312.25, sold 1 at
5317.00, sold 1 at 5315.00 is either two trades of +4.75 and +2.75 points or one
of +3.75, and which it is changes the number of trades, the spread between them,
the clustered standard error and therefore the verdict. The total profit is the
same under every rule, which is why this looks harmless and is not.

THE RULE IS FIRST IN, FIRST OUT, AND IT WAS CHOSEN BEFORE ANY RESULT WAS SEEN.
Interactive Brokers' own documentation says FIFO is always used for futures,
options on futures and cryptocurrencies -- in these markets it is not
electable, so it is not our convention, and it is what the submitter's broker
already used to compute the profit they have seen.

LIFO is implemented beside it for one purpose: to be disagreed with. The sheet
is produced both ways and a record whose verdict depends on the choice is
reported `pairing-sensitive` and issued no grade, because a verdict that rests
on a bookkeeping convention is our artefact and not a property of the record.

WHAT IS DROPPED, AND WHY IT IS THE DANGEROUS PART. A position still open at the
end of the file has no exit, cannot be measured, and is dropped. That is not
neutral: a trader who closes winners and holds losers -- the disposition effect
-- has their losses sitting in exactly those rows, so dropping them flatters the
behaviour the sheet exists to catch. So `open_share` is always computed and
always reported, and above `MOST_LEFT_OPEN` the record is not gradeable.

A roll cannot be paired by accident: lots are kept per symbol AS WRITTEN,
expiry code included, so September and December are two instruments. A record
that is mostly rolls will show a large open share and be refused a grade, which
is the right outcome and a poor experience.
"""
import datetime as dt
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, replace
from typing import List, Mapping, Optional, Sequence, Tuple

from engine.record import (ABSENT, LIVE, LONG, SHORT, Problem, Record, Unusable,
                           _moment, _number, read, settled_order,
                           settled_separator)
from engine.dates import (EITHER, about_the_offset, no_year, offset_in,
                          two_digit_year)

FIFO, LIFO = "fifo", "lifo"
RULES = (FIFO, LIFO)

#: How a file with a date and no time of day is ordered inside each date.
#: `docs/preregistration-row-order.md` is the argument and was written before
#: a single record was read this way: the file's own order is used, the
#: reverse is measured, and a verdict that moves between them is ours rather
#: than the record's.
FORWARD = "as the file lists them"
BACKWARD = "reversed inside each date"
ROW_ORDER = "row order"

NO_CLOCK = (
    "This file carried no time of day, only a date. Fills have to be put in "
    "an order before they can be paired into trades, and a date cannot order "
    "two fills on the same day -- so the order of the rows in the file was "
    "used. That is an assumption about the file, not about the market, and it "
    "is ours: no submitter knows whether their broker lists same-day fills in "
    "the order they happened, so nobody was asked."
)

def about_the_reversal(moved: bool, first, other) -> str:
    """What reversing each date's run of fills did -- the flag AND the number.

    The flag alone hides something the measurement found: on the twenty-five
    real records in `docs/row-order-result.md` the verdict never moved, and the
    clustered t moved by an order of magnitude. A record whose t is near its
    bar would therefore be row-order-sensitive, which is exactly what the
    verdict comparison catches -- so the flag is load-bearing rather than
    decorative, and saying how far the number moved is the difference between
    a reader who can see that and one who cannot. `engine.checks` has said the
    same thing about its own two-ways clause since `p7b`: the interesting
    number is usually not the flag but how far the record moved.
    """
    how = ("The clustered t as a share of its bar was {:.3f} in the order of "
           "the rows and {:.3f} with them reversed.".format(first, other)
           if first is not None and other is not None
           else "The clustered t could not be measured either way.")
    if moved:
        return ("The verdict is NOT the same with the rows reversed inside each "
                "date, so no grade is issued: a verdict that moves when an "
                "order the file never stated is reversed is our artefact, not "
                "a property of the record. " + how)
    return ("The verdict is the same with the rows reversed inside each date. "
            + how)


BUY, SELL = "buy", "sell"

# PROVISIONAL, and the pre-registration says so in those words: the share of
# opened volume that may be left open before the measured part is not the
# record. It has not been measured. The measurement owed is written down in
# docs/preregistration-fill-pairing.md.
MOST_LEFT_OPEN = 0.10

# The reason a grade is withheld when that threshold is crossed. It travels in
# `Sheet.sensitive`, which is the list of reasons no grade is issued -- not all
# of them are sensitivities to an assumption of ours, and the sheet says which
# kind each one is. Added 1 November 2026: the share had been computed, printed
# and handed to the page since the day pairing was written, and NOTHING read it
# back, so a record with 28% of its volume still open came out PROVEN and
# gradeable while its own note promised it no grade. The first real record ever
# to reach PROVEN is what showed this.
LEFT_OPEN = "volume left open"

FILL_COLUMNS = ("symbol", "at", "side", "size", "price")
FILL_OPTIONAL = ("commission", "status")
# An Interactive Brokers execution report splits the stamp in two: Trade Date
# and Trade Time. Either one `at` column or both halves is acceptable, and
# nothing is assumed when only half of it is there.
SPLIT_STAMP = ("date", "time")

_SIDE_WORDS = {
    "buy": BUY, "b": BUY, "bought": BUY, "bot": BUY, "long": BUY, "1": BUY,
    "sell": SELL, "s": SELL, "sold": SELL, "sld": SELL, "short": SELL, "-1": SELL,
}

# Bid and Ask are NOT read. On one platform's export "Bid" means the order sat
# on the bid and therefore bought; on another it means it was filled against the
# bid and therefore sold. Reading it the wrong way inverts every trade in the
# file, so the submitter is asked instead of guessed at.
_AMBIGUOUS = ("bid", "ask", "offer")

FILLED = ("filled", "fill", "complete", "completed", "executed", "done", "closed")


@dataclass(frozen=True)
class Fill:
    """One execution. `size` is positive; `side` carries the direction."""
    symbol: str
    at: dt.datetime
    side: str
    size: float
    price: float
    commission: Optional[float] = None


@dataclass
class _Lot:
    """An open position, or what is left of one."""
    at: dt.datetime
    price: float
    side: str
    left: float
    opened: float                  # the fill's whole size, for apportioning cost
    commission: Optional[float]    # the fill's whole commission


def _rows(many: int) -> str:
    """`1 row` or `4 rows`. A count a person reads should read like one."""
    return "1 row" if many == 1 else "{} rows".format(many)


def no_clock_in(values) -> bool:
    """Whether none of these cells carries a time of day.

    A column called `Date` that holds `2026-03-02 10:05` is a stamp, and
    reading it as a date would throw the time away -- which the first version
    of this task did, so a file whose time sat in its date column silently
    lost it. The question "is there a date column" and the question "do its
    cells have a clock in them" are different, and only the second one decides
    whether the order of the rows had to be used.
    """
    return not any(":" in str(value or "") for value in values)


def dates_instead(rows) -> bool:
    """Whether this file stamps its fills with a date column rather than `at`.

    Structural: it decides which columns are REQUIRED. Whether those dates
    carry a clock is `only_a_date`'s question, and it decides what is
    disclosed.
    """
    if not rows:
        return False
    first = rows[0]
    return "date" in first and not str(first.get("at") or "").strip()


def only_a_date(rows) -> bool:
    """Whether this file dates its fills and never times them.

    Four of the four real exports that `p5n` got as far as naming are like
    this. What follows from it is `docs/preregistration-row-order.md`: the
    order of the rows is used, said so, and tested against the reverse.
    """
    if not rows or "time" in rows[0] or not dates_instead(rows):
        return False
    return no_clock_in(row.get("date") for row in rows)


def reversed_within_dates(fills):
    """The same fills, each date's own run of them reversed.

    The strongest disagreement available from a file that states no order:
    any other permutation of a date lies between this and the file's own.
    """
    out = list(fills)
    places = defaultdict(list)
    for where, fill in enumerate(out):
        places[fill.at.date()].append(where)
    for run in places.values():
        for where, fill in zip(run, [out[one] for one in reversed(run)]):
            out[where] = fill
    return out


def _side(value, row, problems, counted=None):
    """One cell as a direction.

    `counted` collects the words we do not know, so the file can be refused
    ONCE for each word with the number of rows it covers, rather than once
    per row. A submitter whose export has forty `Reinvest Shares` rows in it
    was getting forty identical sentences.
    """
    word = str(value).strip().lower()
    if word in _SIDE_WORDS:
        return _SIDE_WORDS[word]
    if word in _AMBIGUOUS:
        problems.append(Problem(row, (
            "the side says {!r}. On one platform that means the order bought and "
            "on another that it sold, and reading it the wrong way would reverse "
            "every trade in your file, so we will not guess. Tell us which it is, "
            "or export a report that says buy and sell".format(value)
        )))
        return None
    if counted is not None:
        counted[str(value).strip()] += 1
        return None
    problems.append(Problem(row, (
        "the side is {!r}, and we could not tell whether that is a buy or a "
        "sell. Write buy or sell".format(value)
    )))
    return None


def read_fills(rows: Sequence[Mapping],
               rebates_are_real: bool = False,
               date_order=None,
               number_format=None) -> Tuple[List[Fill], List[Problem]]:
    """Each row as one execution, with every problem collected rather than the first.

    Rows the broker's own status column calls anything other than filled --
    cancelled, rejected, working -- are dropped and counted, because an order
    that never happened is not a fill.
    """
    problems: List[Problem] = []
    notes: List[Problem] = []
    if not rows:
        raise Unusable([Problem(None, "the file has no fills in it")])

    split = all(half in rows[0] for half in SPLIT_STAMP)
    # NOT named `dated`: that name is taken below by the date-order
    # disclosure, and the first version of this reused it -- so a file of
    # ISO dates with no clock lost this flag and was refused for an empty
    # time, while a file of slashed dates worked by accident.
    only_dates = dates_instead(rows)
    needed = [c for c in FILL_COLUMNS
              if not (c == "at" and (split or only_dates))]
    missing = [c for c in needed if c not in rows[0]]
    if missing:
        raise Unusable([Problem(None, "these columns are not in the file: {}"
                                .format(", ".join(missing)))])

    # Which way round the slashed dates are, from every stamp in the file at
    # once. `engine/dates.py` is the argument; a fill file is read the same way
    # a closed-position file is, because a date read the wrong way round is as
    # wrong here as it is there -- and here it also decides the ORDER fills are
    # paired in.
    stamps = [row.get("at") for row in rows] + [row.get("date") for row in rows]
    order, dated, refused = settled_order(stamps, date_order)
    short_year = two_digit_year(stamps)
    if short_year:
        problems.append(Problem(None, no_year(short_year)))
    zoned = offset_in(stamps)
    if zoned:
        notes.append(Problem(None, about_the_offset(zoned)))
    if refused:
        # Collected rather than raised, for the reason `engine.record.read`
        # gives where it does the same: every problem in the file at once.
        problems.append(Problem(None, refused))
        order, dated = EITHER, None
    if dated:
        notes.append(Problem(None, dated))
    # And which character is the decimal point, for the reason
    # `engine/numbers.py` gives. A fill file is read the same way a
    # closed-position file is.
    decimal, pointed, no_point = settled_separator(
        [row.get(name) for row in rows for name in ("price", "size", "commission")],
        number_format)
    if no_point:
        problems.append(Problem(None, no_point))
    elif pointed:
        notes.append(Problem(None, pointed))

    fills: List[Fill] = []
    skipped = 0
    not_a_fill = 0
    unknown_sides = Counter()
    for number, row in enumerate(rows, start=1):
        if "status" in row and str(row.get("status", "")).strip():
            if str(row["status"]).strip().lower() not in FILLED:
                skipped += 1
                continue
        # A row with neither a price nor a size is not an execution. A real
        # transactions export has them in it -- a dividend, a transfer, an
        # interest line, a fee -- and until this rule existed ONE of them
        # refused the whole file, with three sentences per row telling its
        # owner to write buy or sell on a dividend. No word list is needed
        # and none is wanted: an execution has a price and a size, and these
        # rows have neither. They are counted and the count is disclosed,
        # because a row this report left out is a row its submitter has to
        # know about -- the trade count sets the bar. Task `p5m`.
        if not str(row.get("price") or "").strip() \
                and not str(row.get("size") or "").strip():
            not_a_fill += 1
            continue
        before = len(problems)
        symbol = str(row.get("symbol", "")).strip()
        if not symbol:
            problems.append(Problem(number, "the symbol is empty"))
        if split and not str(row.get("at", "")).strip():
            stamp = "{} {}".format(str(row.get("date", "")).strip(),
                                   str(row.get("time", "")).strip()).strip()
        elif only_dates and not str(row.get("at", "")).strip():
            # A date and no clock. Midnight, and the order of the rows.
            stamp = str(row.get("date", "")).strip()
        else:
            stamp = row.get("at")
        at = _moment(stamp, "the time", number, problems, order)
        side = _side(row.get("side"), number, problems, unknown_sides)
        price = _number(row.get("price"), "the price", number, problems,
                        decimal=decimal)
        # Some exports write the quantity signed AND carry a side column. The
        # magnitude is taken and the side column decides the direction.
        size = _number(row.get("size"), "the size", number, problems,
                       decimal=decimal)
        commission = _number(row.get("commission"), "the commission", number,
                             problems, allow_blank=True, decimal=decimal)
        if price is not None and price <= 0:
            problems.append(Problem(number, "the price is {}, which is not a price"
                                    .format(price)))
        if size is not None and abs(size) == 0:
            problems.append(Problem(number, "the size is zero, so nothing was filled"))
        if len(problems) != before:
            continue
        fills.append(Fill(symbol, at, side, abs(size), price,
                          None if commission is None else
                          (commission if rebates_are_real else abs(commission))))

    for word, many in sorted(unknown_sides.items()):
        problems.append(Problem(None, (
            "{} in this file {} the side is {!r}, and we cannot tell whether "
            "that is a buy or a sell. Those rows have a price and a size, so "
            "they are not obviously something other than a trade either, and "
            "guessing the direction would reverse every one of them if we "
            "guessed wrong. Leave only the rows that bought or sold, or "
            "export a report that says buy and sell"
            .format(_rows(many), "says" if many == 1 else "say", word)
        )))
    if problems:
        raise Unusable(problems)
    if not_a_fill:
        notes.append(Problem(None, (
            "{} in this file had neither a price nor a size. A dividend, a "
            "transfer, an interest line or a fee in among the fills is not an "
            "execution, so {} left out: nothing was measured from {}, and {} "
            "not count toward the trades on this sheet."
            .format(_rows(not_a_fill),
                    "it was" if not_a_fill == 1 else "they were",
                    "it" if not_a_fill == 1 else "them",
                    "it does" if not_a_fill == 1 else "they do")
        )))
    if skipped:
        notes.append(Problem(None, (
            "{} rows were not fills -- cancelled, rejected or still working -- and "
            "were left out".format(skipped)
        )))
    if not fills:
        raise Unusable([Problem(None, "none of the rows in this file is a fill")])
    return fills, notes


def _share(lot_commission, lot_opened, quantity):
    """The part of a fill's commission that belongs to `quantity` of it."""
    if lot_commission is None or not lot_opened:
        return None
    return lot_commission * (quantity / lot_opened)


def pair(fills: Sequence[Fill], rule: str = FIFO):
    """Closed positions, in the shape `engine.record.read` reads, and what is left.

    Returns `(rows, left_open, opened)`: the closed positions, the volume still
    open at the end, and the volume ever opened. The two numbers are the honest
    part -- see `open_share`.
    """
    if rule not in RULES:
        raise ValueError("the pairing rule is {!r}, expected one of {}".format(rule, RULES))

    books = defaultdict(deque)
    rows: List[Mapping] = []
    opened = 0.0
    # Stable on time, so fills stamped the same second keep the file's own order,
    # which is the only further information there is.
    for fill in sorted(fills, key=lambda f: f.at):
        book = books[fill.symbol]
        left = fill.size
        while left > 0 and book and book[0].side != fill.side:
            lot = book[0] if rule == FIFO else book[-1]
            matched = min(lot.left, left)
            entry_cost = _share(lot.commission, lot.opened, matched)
            exit_cost = _share(fill.commission, fill.size, matched)
            commission = (None if entry_cost is None or exit_cost is None
                          else entry_cost + exit_cost)
            rows.append({
                "symbol": fill.symbol,
                "entry_at": lot.at,
                "exit_at": fill.at,
                "direction": LONG if lot.side == BUY else SHORT,
                "entry_price": lot.price,
                "exit_price": fill.price,
                "size": matched,
                "stop_price": "",
                "commission": "" if commission is None else commission,
            })
            lot.left -= matched
            left -= matched
            if lot.left <= 0:
                book.popleft() if rule == FIFO else book.pop()
        if left > 0:
            # Whatever is not closing something is opening something -- including
            # the remainder of a fill that closed a position and flipped it.
            book.append(_Lot(fill.at, fill.price, fill.side, left, fill.size,
                             fill.commission))
            opened += left

    still_open = sum(lot.left for book in books.values() for lot in book)
    return rows, still_open, opened


def open_share(left_open: float, opened: float) -> float:
    """The share of opened volume with no exit. Always reported, never hidden."""
    if not opened:
        return 0.0
    return left_open / opened


def as_record(rows: Sequence[Mapping], provenance: str, variants_tried: int,
              rule: str = FIFO, stop_rule=None,
              rebates_are_real: bool = False, date_order=None,
              number_format=None, row_order=FORWARD) -> Record:
    """Fill rows to a Record, through the same reader every other file goes through.

    The closed positions are handed to `engine.record.read`, so the stop ladder,
    the all-or-nothing commission rule and every problem sentence are the same
    ones a closed-position export gets. Nothing is special-cased for fills.
    """
    fills, notes = read_fills(rows, rebates_are_real, date_order,
                              number_format)
    if only_a_date(rows):
        notes.append(Problem(None, NO_CLOCK))
        if row_order == BACKWARD:
            fills = reversed_within_dates(fills)
    paired, left_open, opened = pair(fills, rule)
    if not paired:
        raise Unusable(notes + [Problem(None, (
            "nothing in this file closed a position: every fill opened one and "
            "none of them was closed, so there is no completed trade to measure"
        ))])
    record = read(paired, provenance=provenance, variants_tried=variants_tried,
                  stop_rule=stop_rule)
    share = open_share(left_open, opened)
    told = list(notes) + list(record.notes)
    told.append(Problem(None, (
        "{:.0f}% of what you opened was still open at the end of the file and "
        "could not be measured. That is not neutral: a trade held because it is "
        "losing has no exit here, so leaving it out flatters a record rather than "
        "harming it. The threshold above which we issue no grade is 10%, and it "
        "is PROVISIONAL -- it has not been measured".format(share * 100)
    )))
    return Record(trades=record.trades, provenance=record.provenance,
                  variants_tried=record.variants_tried, stops=record.stops,
                  notes=told, commissions=record.commissions)


def too_much_left_open(left_open: float, opened: float) -> bool:
    return open_share(left_open, opened) > MOST_LEFT_OPEN


def inspected_both_ways(rows, model, provenance, variants_tried, extras_for=None,
                        stop_rule=None, date_order=None,
                        number_format=None):
    """The sheet under FIFO, and the LIFO sheet it has to agree with.

    The falsification clause of the pre-registration, in code: if the two
    verdicts differ, the record is `pairing-sensitive` and the returned sheet is
    not gradeable. LIFO is implemented in order to be disagreed with.
    """
    from engine.checks import inspect

    made = {}
    real = getattr(model, "rebates_are_real", False)
    for rule in RULES:
        made[rule] = inspect(
            as_record(rows, provenance, variants_tried, rule, stop_rule, real,
                      date_order, number_format),
            model, extras_for)
    under_fifo, under_lifo = made[FIFO], made[LIFO]
    if under_fifo.verdict != under_lifo.verdict:
        under_fifo = replace(under_fifo,
                             sensitive=under_fifo.sensitive + ("pairing",))
    # The pre-registered falsification for a file that states no order:
    # `docs/preregistration-row-order.md`. Read it again with each date's run
    # of fills reversed, and say on the sheet what that did -- whether it
    # moved the verdict or not, because a disclosure only made when the news
    # is bad is not a disclosure.
    if only_a_date(rows):
        backward = inspect(
            as_record(rows, provenance, variants_tried, FIFO, stop_rule, real,
                      date_order, number_format, BACKWARD),
            model, extras_for)
        moved = under_fifo.verdict != backward.verdict
        under_fifo = replace(
            under_fifo,
            notes=tuple(under_fifo.notes) + (about_the_reversal(
                moved, under_fifo.share_of_bar, backward.share_of_bar),),
            sensitive=under_fifo.sensitive + ((ROW_ORDER,) if moved else ()))
    return under_fifo, under_lifo


__all__ = ["FIFO", "LIFO", "RULES", "BUY", "SELL", "MOST_LEFT_OPEN", "LEFT_OPEN",
           "FORWARD", "BACKWARD", "ROW_ORDER", "NO_CLOCK",
           "about_the_reversal", "only_a_date", "dates_instead",
           "no_clock_in", "reversed_within_dates",
           "inspected_both_ways",
           "FILL_COLUMNS", "FILL_OPTIONAL", "FILLED", "Fill",
           "read_fills", "pair", "open_share", "as_record", "too_much_left_open"]


# --- funding, across the positions pairing invented ----------------------
#
# Pre-registered in `docs/preregistration-real-record.md` before any record was
# fetched, and implemented here rather than in a study because a perpetual
# submitted as fills is a thing the product takes (`p7c` recorded the gap).
#
# The problem: a funding payment belongs to a coin and a MOMENT, and carries
# the position size at that moment. A paired position occupies an INTERVAL.
# Nothing in the file says which of our positions a payment belongs to --
# because our positions are ours, invented by the pairing rule.

UNATTRIBUTED = "unattributed"


def with_funding(rows, payments, into: str = "funding"):
    """Closed positions, each carrying the funding it was open for.

    `payments` is `(symbol, at, paid)`, where `paid` is POSITIVE for funding
    the position paid out and negative for funding it received.

    The rule, fixed in advance: each payment is split across the lots open in
    that coin at that moment, in proportion to their size. A payment that
    finds no open lot at its moment is REPORTED, not dropped -- it is funding
    somebody really paid, on a position our rule did not reconstruct, and
    quietly discarding it would make a record look better than it was.

    Returns `(rows, notes)`. The rows are the ones handed in, each with the
    funding added under `into`; the notes say what could not be placed.
    """
    out = [dict(row) for row in rows]
    by_symbol = {}
    for row in out:
        row[into] = 0.0
        by_symbol.setdefault(row["symbol"], []).append(row)
    loose, loose_total = 0, 0.0

    for symbol, at, paid in payments:
        open_then = [row for row in by_symbol.get(symbol, ())
                     if row["entry_at"] <= at <= row["exit_at"]]
        total = sum(float(row["size"]) for row in open_then)
        if not open_then or total <= 0:
            # Not dropped. A position that was open at that moment and never
            # closed inside this file is not a position we have, and the
            # funding it paid is still funding that was paid.
            loose += 1
            loose_total += float(paid)
            continue
        for row in open_then:
            row[into] += float(paid) * float(row["size"]) / total

    notes = []
    if loose:
        # WHICH WAY it moves the record depends on the sign, and the first
        # version of this sentence asserted one direction. On the real
        # records the orphaned totals were NEGATIVE -- funding received, not
        # paid -- so leaving them out made those records look WORSE, and the
        # sentence was confidently wrong about its own arithmetic. It is
        # computed now instead of assumed.
        direction = ("worse" if loose_total < 0 else
                     "better" if loose_total > 0 else "neither better nor worse")
        notes.append(Problem(None, (
            "{:,} funding payment{} totalling {:,.2f} could not be placed on "
            "any closed position: {} while nothing this file closes was open "
            "in that market. {} left out of the cost, which makes this record "
            "look {} than it was, and this sentence is the whole of what we "
            "can do about it"
            .format(loose, "" if loose == 1 else "s", loose_total,
                    "it fell" if loose == 1 else "they fell",
                    "It is" if loose == 1 else "They are", direction))))
    return out, notes


__all__ = __all__ + ["with_funding", "UNATTRIBUTED"]
