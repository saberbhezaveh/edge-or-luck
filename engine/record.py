"""What a submitted trading record is, and what makes one unusable.

The engine takes one thing: a list of closed positions. Everything the sheet
says is computed from it. So this module is where a stranger's file meets the
project, and two things matter more than correctness of parsing.

FIRST, IT COLLECTS PROBLEMS RATHER THAN STOPPING AT THE FIRST. Someone who
uploads a 900-row export and is told "row 4: bad date" will fix row 4, upload
again, and be told about row 7. Every problem found is reported at once.

SECOND, A PROBLEM IS A SENTENCE, NOT AN EXCEPTION TYPE. The reader is not a
programmer. "row 12: the exit time is before the entry time" is a problem
statement; `ValueError: time data '13/40/2025' does not match format` is not.

The stop is the hard column. It is almost never on a broker statement, and
without it there is no R -- the whole of the research was measured in multiples
of what was risked. Rather than refuse the file, the record carries HOW the
stop was obtained, so the sheet can say plainly which checks it could not run:

    PER_TRADE  the file had a stop for each row -- everything works
    RULE       the submitter gave one rule and it was applied to every row
    ABSENT     no stop anywhere -- the R-based checks are not run and the
               sheet says so, rather than quietly substituting notional
"""
import datetime as dt
from dataclasses import dataclass, field
from typing import List, Mapping, Optional, Sequence

from engine.dates import (AMBIGUOUS, BOTH, EITHER, FORMATS,
                          about_the_offset, contradictory, no_year, offset_in,
                          order_in, slashed, two_digit_year, why,
                          without_offset)
from engine.numbers import (AMBIGUOUS as COMMA_AMBIGUOUS, COMMA, DOT,
                            EITHER as EITHER_SEPARATOR, NONE as NO_SEPARATOR,
                            as_number)
from engine.numbers import contradictory as comma_contradictory
from engine.numbers import separator_in, why as comma_why, written

LONG, SHORT = "long", "short"
DIRECTIONS = (LONG, SHORT)

LIVE, BACKTEST = "live", "backtest"
#: Trades nobody made. The page offers a file of them so that somebody who has
#: no record of their own can still walk the whole path -- choose a file,
#: confirm the columns, press the button -- and see what comes out. What comes
#: out is VOID, for the reason `engine/gates.py` gives about backtests and
#: which is stronger here: numbers printed beside a disclaimer get quoted
#: without it. An invented record has nothing to measure, so nothing is
#: measured and there is nothing to screenshot.
EXAMPLE = "example"
PROVENANCE = (LIVE, BACKTEST, EXAMPLE)
#: The provenances that are not a record of anything that happened. A sheet
#: made from one is VOID, carries one finding and no measurements at all.
#: Named here, once, because `engine.sheet` decides the verdict from it and
#: `engine.checks` stops before the measurements on it.
NOT_A_RECORD = (BACKTEST, EXAMPLE)

PER_TRADE, RULE, ABSENT = "per_trade", "rule", "absent"

# Where the commission came from. A broker's own figure, in the file, beats any
# rate we could be told about -- it is what was actually charged.
FROM_FILE = "from_file"

COLUMNS = ("symbol", "entry_at", "exit_at", "direction",
           "entry_price", "exit_price", "size")
#: Offered on every file and required on none. `funding` is here for the
#: perpetuals (`p7c`): it is a cost the position paid for being held, it is in
#: no venue's trade export -- it lives in a separate ledger -- and no rate of
#: ours can reconstruct it, so the only way it reaches a sheet is a column the
#: submitter joined on and mapped.
OPTIONAL = ("stop_price", "commission", "funding")

#: Optional columns that are money and are read as money. A column mapped
#: here and holding text is a sentence, not a crash.
NUMERIC_OPTIONAL = ("funding",)

#: Columns read as numbers, which is also the set the decimal point is
#: settled from. `engine.browser.NUMBERS` is the same list for the mapped
#: path; this one is the reader's own.
NUMBERS = ("entry_price", "exit_price", "size", "stop_price", "commission")

#: The cells a trade cannot be without. A row with none of them is not a
#: trade at all -- no threshold, no counting of empty columns: a real trade
#: row always has at least one time or one price in it, and a statement's
#: total line has neither.
NOT_A_TRADE = ("entry_at", "exit_at", "entry_price", "exit_price")

_DIRECTION_WORDS = {
    "long": LONG, "buy": LONG, "b": LONG, "bought": LONG, "1": LONG,
    "short": SHORT, "sell": SHORT, "s": SHORT, "sold": SHORT, "-1": SHORT,
}

#: Which formats are tried is `engine.dates`' business now, because a slashed
#: date has two readings and this list used to hold both of them, day first,
#: and take whichever parsed. See that module: it is the whole of the argument.
_TIME_FORMATS = FORMATS[EITHER]


class Unusable(Exception):
    """The file cannot be read at all. Carries the sentences, not a trace."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("\n".join(str(p) for p in self.problems))


@dataclass(frozen=True)
class Problem:
    row: Optional[int]
    says: str

    def __str__(self):
        where = "row {}: ".format(self.row) if self.row is not None else ""
        return where + self.says


@dataclass(frozen=True)
class Trade:
    symbol: str
    entry_at: dt.datetime
    exit_at: dt.datetime
    direction: str
    entry_price: float
    exit_price: float
    size: float
    stop_price: Optional[float] = None
    commission: Optional[float] = None    # the whole round trip, as charged
    # Columns this instrument's cost model needs and the reader does not
    # understand: the odds on a bet, the quoted spread on a fill, a funding
    # payment. Carried verbatim, validated by the model that asked for them.
    extras: Mapping[str, object] = field(default_factory=dict)

    @property
    def stop_distance(self) -> Optional[float]:
        """How far the stop was from entry. None when there was no stop."""
        if self.stop_price is None:
            return None
        return abs(self.entry_price - self.stop_price)


@dataclass(frozen=True)
class Record:
    """A submission the engine is willing to work on."""
    trades: List[Trade]
    provenance: str
    variants_tried: int
    stops: str
    notes: List[Problem] = field(default_factory=list)
    commissions: str = ABSENT             # FROM_FILE when every trade carried one

    @property
    def usable_in_r(self) -> bool:
        return self.stops in (PER_TRADE, RULE)


def _number(value, what, row, problems, allow_blank=False, decimal=DOT):
    """One cell as a number. `decimal` says which character is the point.

    This used to read a cell by deleting every comma in it, which turned
    `40,5` out of a European export into 405 without a word. `engine/numbers`
    is the argument; the reading is settled from the whole file by
    `settled_separator` before this is called, exactly as the date order is.
    """
    if value is None or str(value).strip() == "":
        if allow_blank:
            return None
        problems.append(Problem(row, "{} is empty".format(what)))
        return None
    try:
        return as_number(value, decimal)
    except ValueError:
        problems.append(Problem(row, "{} is {!r}, which is not a number".format(what, value)))
        return None


def _moment(value, what, row, problems, order=EITHER):
    """One cell as a moment. `order` says how a slashed date is to be read.

    The default is the old behaviour -- both orders, day first -- and it is
    reachable only by a caller with no file to look at. `read()` and
    `read_fills()` settle the order from every date in the file before they
    call this, or refuse the file.
    """
    if value is None or str(value).strip() == "":
        problems.append(Problem(row, "{} is empty".format(what)))
        return None
    if isinstance(value, dt.datetime):
        return value
    if isinstance(value, dt.date):
        return dt.datetime.combine(value, dt.time())
    text = str(value).strip().replace("T", " ")
    # The offset comes off here, by us, before anything parses it. Two
    # reasons: `fromisoformat` learned to read a trailing `Z` only in Python
    # 3.11, so leaving it to the standard library means this engine reading a
    # file one way in the Linux check, another on the Mac and another in the
    # browser; and an aware datetime among naive ones cannot even be compared
    # with them. `engine/dates.about_the_offset` says what is kept and why.
    text = without_offset(text).strip()
    try:
        made = dt.datetime.fromisoformat(text)
        return made.replace(tzinfo=None) if made.tzinfo else made
    except ValueError:
        pass
    for shape in FORMATS.get(order, _TIME_FORMATS):
        try:
            return dt.datetime.strptime(text, shape)
        except ValueError:
            continue
    problems.append(Problem(
        row,
        "{} is {!r}, and we could not read it as a date. "
        "A form we understand is 2025-03-12 10:30".format(what, value),
    ))
    return None


def _direction(value, row, problems):
    word = str(value).strip().lower()
    if word in _DIRECTION_WORDS:
        return _DIRECTION_WORDS[word]
    problems.append(Problem(
        row,
        "direction is {!r}, and we could not tell whether that is a buy or a "
        "sell. Write long or short".format(value),
    ))
    return None


def settled_order(values, told=None):
    """The order to read this file's slashed dates in, or a refusal.

    Returns `(order, note_or_None, refusal_or_None)`. The note is the
    disclosure that goes on the sheet when there were slashed dates to decide
    about; a file with none gets neither a note nor a refusal, because there
    was no choice to make. `told` is the submitter answering the question the
    file could not.
    """
    if not slashed(values):
        return EITHER, None, None
    order, evidence = order_in(values)
    if order == BOTH:
        return order, None, contradictory(evidence)
    if order == EITHER:
        if told is None:
            return order, None, AMBIGUOUS
        return told, why(told, None), None
    if told is not None and told != order:
        # The file wins over the answer, and says so. A submitter who picks the
        # order that one of their own dates rules out has mis-clicked, and
        # reading the file the way they clicked would be reading it wrong on
        # purpose.
        return order, why(order, evidence), None
    return order, why(order, evidence), None


def settled_separator(values, told=None):
    """Which character is the decimal point in this file, or a refusal.

    The same shape as `settled_order`, for the same reason: a comma is the
    thousands separator in one convention and the decimal point in the other,
    one cell usually cannot say which, and the file usually can.
    """
    if not any(written(value) for value in values):
        return DOT, None, None
    which, evidence = separator_in(values)
    if which == NO_SEPARATOR:
        return DOT, None, comma_contradictory(evidence)
    if which == EITHER_SEPARATOR:
        if told is None:
            return DOT, None, COMMA_AMBIGUOUS
        return told, comma_why(told, None), None
    # Only a comma needs explaining. A file of plain dotted numbers made no
    # choice worth a line on the sheet, and a sheet that reports every
    # non-decision teaches people to skip the ones that matter.
    if which == COMMA or any("," in str(value) for value in values):
        return which, comma_why(which, evidence), None
    return which, None, None


def read(rows: Sequence[Mapping], provenance: str, variants_tried: int,
         stop_rule=None, extras_columns=(), date_order=None,
         number_format=None) -> Record:
    """Turn a broker export into a record, or refuse it with sentences.

    `rows` are already column-mapped: each is a mapping with the names in
    COLUMNS. `stop_rule` is a callable taking a trade's entry price and
    direction and returning a stop price, used only when the rows carry none.

    `extras_columns` names columns to carry into `Trade.extras` untouched --
    the odds on a bet, a quoted spread. This reader does not know what they
    mean and does not check them; the cost model that asked for them does. They
    are kept because they are facts about the trade out of the submitter's own
    file, and a fact in the file beats one supplied by whoever is calling.
    """
    problems: List[Problem] = []

    if provenance not in PROVENANCE:
        problems.append(Problem(None, (
            "we need to know whether these are real fills from a broker or the "
            "output of a backtest, and {!r} is neither".format(provenance)
        )))
    if not isinstance(variants_tried, int) or isinstance(variants_tried, bool):
        problems.append(Problem(None, (
            "the number of versions tried must be a whole number, and {!r} is "
            "not".format(variants_tried)
        )))
    elif variants_tried < 1:
        problems.append(Problem(None, (
            "the number of versions tried is {}. It is at least 1 -- the one "
            "you are showing us".format(variants_tried)
        )))

    if not rows:
        problems.append(Problem(None, "the file has no trades in it"))
        raise Unusable(problems)

    missing = [c for c in COLUMNS if c not in rows[0]]
    if missing:
        problems.append(Problem(None, (
            "these columns are not in the file: {}".format(", ".join(missing))
        )))
        raise Unusable(problems)

    # Which way round the dates are, decided from every date in the file at
    # once and never row by row: the evidence that settles it is not in the row.
    stamps = [row.get(name) for row in rows
              for name in ("entry_at", "exit_at")]
    order, dated, refused = settled_order(stamps, date_order)
    # A two-digit year is a third reading nobody can settle, and an offset is
    # dropped with a word about it. `docs/real-exports-survey.md` found both
    # in real files.
    short_year = two_digit_year(stamps)
    if short_year:
        problems.append(Problem(None, no_year(short_year)))
    zoned = offset_in(stamps)
    # And which character is the decimal point, from every numeric cell at
    # once, for the reason `engine/numbers.py` gives.
    decimal, pointed, no_point = settled_separator(
        [row.get(name) for row in rows
         for name in NUMBERS + tuple(NUMERIC_OPTIONAL)],
        number_format)
    if no_point:
        problems.append(Problem(None, no_point))
        pointed = None
    if refused:
        # Collected, NOT raised here. A submitter with a nine-hundred-row
        # file is entitled to every problem in it at once, which is the
        # promise `test_every_problem_is_reported_at_once` keeps; an early
        # raise handed them one sentence at a time. Falling back to what
        # the reader always did cannot mislead anybody here, because a
        # record with any problem in it is refused at the end of this
        # function and never measured.
        problems.append(Problem(None, refused))
        order, dated = EITHER, None

    trades: List[Trade] = []
    with_stop = 0
    with_commission = 0
    for number, row in enumerate(rows, start=1):
        before = len(problems)
        # A row with no times and no prices in it is not a trade, and the
        # commonest one is the total line at the foot of a statement. It used
        # to reach the number reader and come back as `could not convert
        # string to float`. It is named here instead, with the thing to do
        # about it -- and it is NOT dropped quietly: the trade count sets the
        # bar this record is measured against, so a row this report decided
        # to ignore is a row its submitter has to know about.
        if not any(str(row.get(name) or "").strip() for name in NOT_A_TRADE):
            problems.append(Problem(number, (
                "this row has no times and no prices in it, so it is not a "
                "trade. If it is a total or subtotal line at the foot of a "
                "statement, delete that line and send the file again -- a row "
                "that is not a trade cannot be read as one, and leaving it out "
                "without saying so is not something this report does"
            )))
            continue
        symbol = str(row.get("symbol", "")).strip()
        if not symbol:
            problems.append(Problem(number, "the symbol is empty"))
        entry_at = _moment(row.get("entry_at"), "the entry time", number,
                           problems, order)
        exit_at = _moment(row.get("exit_at"), "the exit time", number,
                          problems, order)
        direction = _direction(row.get("direction"), number, problems)
        entry_price = _number(row.get("entry_price"), "the entry price", number, problems,
                           decimal=decimal)
        exit_price = _number(row.get("exit_price"), "the exit price", number, problems,
                           decimal=decimal)
        size = _number(row.get("size"), "the size", number, problems,
                           decimal=decimal)
        stop_price = _number(row.get("stop_price"), "the stop price", number,
                             problems, allow_blank=True, decimal=decimal)
        # Brokers disagree on the sign: NinjaTrader writes a commission
        # positive, an Interactive Brokers flex query writes it negative. The
        # magnitude is taken, so a genuine rebate -- which no retail futures
        # export reports -- would be read as a charge. That error can only make
        # a record look worse, which is the direction a cost may be wrong in.
        commission = _number(row.get("commission"), "the commission", number,
                             problems, allow_blank=True, decimal=decimal)
        if commission is not None:
            commission = abs(commission)

        if entry_at and exit_at and exit_at < entry_at:
            problems.append(Problem(number, (
                "the exit time is before the entry time, which cannot have "
                "happened"
            )))
        if entry_price is not None and entry_price <= 0:
            problems.append(Problem(number, "the entry price is {}, which is not a "
                                            "price".format(entry_price)))
        # An exit of exactly zero is not a bad price: a losing bet, an option
        # that expired worthless and a defaulted bond all settle at nothing. A
        # NEGATIVE exit is still refused.
        if exit_price is not None and exit_price < 0:
            problems.append(Problem(number, "the exit price is {}, which is not a "
                                            "price".format(exit_price)))
        if size is not None and size <= 0:
            problems.append(Problem(number, "the size is {}, which is not a size".format(size)))
        if stop_price is not None and stop_price <= 0:
            problems.append(Problem(number, "the stop price is {}, which is not a price".format(stop_price)))

        if len(problems) != before:
            continue
        if stop_price is not None:
            with_stop += 1
        if commission is not None:
            with_commission += 1
        extras = {name: row[name] for name in extras_columns if name in row}
        # The optional money columns are read as money here rather than by
        # whichever market model happens to want them: a model that did its
        # own float() would turn a mis-mapped column into a crash instead of
        # the sentence `read` writes for every other column in the file.
        for name in NUMERIC_OPTIONAL:
            if name not in extras_columns:
                continue
            value = _number(row.get(name), "the {}".format(name), number,
                            problems, allow_blank=True, decimal=decimal)
            if value is None:
                extras.pop(name, None)
            else:
                extras[name] = value
        trades.append(Trade(symbol, entry_at, exit_at, direction,
                            entry_price, exit_price, size, stop_price, commission,
                            extras))

    if problems:
        raise Unusable(problems)

    notes: List[Problem] = []
    # The disclosure, first: how the dates were read was a choice, so it is on
    # the sheet rather than in a comment.
    if dated:
        notes.append(Problem(None, dated))
    if zoned:
        notes.append(Problem(None, about_the_offset(zoned)))
    if pointed:
        notes.append(Problem(None, pointed))
    if with_stop == len(trades):
        stops = PER_TRADE
    elif stop_rule is not None:
        trades = [Trade(t.symbol, t.entry_at, t.exit_at, t.direction,
                        t.entry_price, t.exit_price, t.size,
                        t.stop_price if t.stop_price is not None
                        else stop_rule(t.entry_price, t.direction),
                        t.commission, t.extras)
                  for t in trades]
        stops = RULE
        notes.append(Problem(None, (
            "{} of {} trades had no stop in the file, so the rule you gave was "
            "applied to them".format(len(trades) - with_stop, len(trades))
        )))
    else:
        stops = ABSENT
        notes.append(Problem(None, (
            "{} of {} trades have no stop price. Without it we cannot measure "
            "against what you risked, so every line below is measured against "
            "the size of the position instead, and says so where it matters. "
            "No check is skipped for want of a stop.".format(
                len(trades) - with_stop, len(trades))
        )))

    # All or nothing: a commission on some trades and not others would be
    # charged inconsistently across the record, and a figure that covers part of
    # a record is worse than none at all.
    commissions = FROM_FILE if (trades and with_commission == len(trades)) else ABSENT
    if trades and 0 < with_commission < len(trades):
        notes.append(Problem(None, (
            "{} of {} trades carry a commission and the rest do not, so none of "
            "them is used: a cost charged to some trades and not others is not a "
            "cost model. The published rates are used for every trade instead"
            .format(with_commission, len(trades))
        )))
        trades = [Trade(t.symbol, t.entry_at, t.exit_at, t.direction, t.entry_price,
                        t.exit_price, t.size, t.stop_price, None, t.extras)
                  for t in trades]

    return Record(trades=trades, provenance=provenance,
                  variants_tried=variants_tried, stops=stops, notes=notes,
                  commissions=commissions)
