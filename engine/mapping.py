"""Which column is which, with the one rule that keeps a model out of the numbers.

Every broker names its columns differently. MetaTrader writes "Volume" for the
size and "Price" for both the entry and the exit; Interactive Brokers writes
"Quantity"; a crypto exchange writes "Amount"; half of them write the direction
as "Buy"/"Sell" and half as "B"/"S". Asking a stranger to rename eight columns
by hand before they can use the product is how the product does not get used.

A language model is good at that guess. So the model is allowed to make it, and
is allowed to make it ONLY under this rule:

    THE MODEL SEES THE COLUMN NAMES AND NOTHING ELSE,
    THE SUBMITTER CONFIRMS THE ANSWER,
    AND NO NUMBER EVER PASSES THROUGH THE MODEL.

The rule is enforced by the shape of the code rather than by care:

  * `question()` takes a list of header names. It is not given the rows, so
    there is no path by which a price, a size or a date could reach the model.
  * `read_answer()` returns elements OF THE HEADER LIST IT WAS GIVEN. Whatever
    the model actually wrote, the value that comes out is the header object
    matched from the input, not text from the answer. A model that invents a
    column, renames one, or writes a number gets its answer refused.
  * `apply()` copies values out of the submitted rows by key. The answer
    supplies a key; it never supplies a value.

The price of the rule is a worse guess. Sample values would tell a model a date
column from a text one in an instant, and we do not send them. That is the
trade: a guess that sometimes has to be corrected by the submitter, against a
measurement no part of which a model could have altered.

Nothing here is applied unconfirmed. `apply()` on an unconfirmed guess raises,
because a mapping accepted silently is a mapping nobody checked.
"""
import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from typing import Mapping, Optional, Sequence, Tuple

from engine.record import COLUMNS, OPTIONAL

WANTED = COLUMNS + OPTIONAL

# Where a mapping came from. It is kept because "the model guessed and you said
# yes" and "you told us" are different levels of evidence about the same file.
ASKED = "the submitter"
LOOKED_UP = "a lookup of common broker headers"
GUESSED = "a language model, confirmed by the submitter"

WHAT_WE_NEED = (
    # No example ticker, pair or contract code here on purpose. The prompt must
    # contain nothing that could be mistaken for a value out of the file -- and
    # a test asserts exactly that, which a committed example would confound.
    ("symbol", "the instrument traded: a ticker, a currency pair or a contract code"),
    ("entry_at", "when the position was opened"),
    ("exit_at", "when the position was closed"),
    ("direction", "long or short -- which way the position was taken"),
    ("entry_price", "the price the position was opened at"),
    ("exit_price", "the price the position was closed at"),
    ("size", "how much was traded: shares, contracts, lots or units"),
    ("stop_price", "the stop-loss price, if the file has one at all (optional)"),
    ("commission", "what the broker charged for the trade, if the file has it "
                   "at all (optional)"),
    ("funding", "what the position paid in funding while it was held -- "
                "perpetuals only, and only if the file has it (optional)"),
)

# Headers seen on real exports, normalised. Not a guess the model makes and not
# a tunable: a committed list, in this file, changed by a commit. Order inside
# each tuple is the order they are tried, and the FIRST of our names to claim a
# header keeps it, which is why entry comes before exit everywhere.
KNOWN = {
    # "item" is MetaTrader 4's name for the instrument on its own closed-trades
    # statement, documented at metatrader4.com (the Reports section of
    # terminal_account_history). Added from that source in task `p5j`, where
    # the survey found the whole file refused for want of a symbol.
    "symbol": ("symbol", "ticker", "instrument", "market", "pair", "asset",
               "contract", "contract name", "security", "symbol ticker", "stock",
               "underlying symbol", "item"),
    "entry_at": ("entry at", "entry time", "entry date", "open time", "open date",
                 "opened", "opened at", "time opened", "date time", "entry",
                 "open date time", "date"),
    "exit_at": ("exit at", "exit time", "exit date", "close time", "close date",
                "closed", "closed at", "time closed", "exit",
                "close date time"),
    "direction": ("direction", "side", "type", "action", "buy sell", "b s",
                  "long short", "position", "market pos", "order type",
                  "trade type",
                  # A closed-position export of a perpetual names the leg that
                  # closed it. Nothing else in a trading file is called this,
                  # so it is safe where a bare "fee" is not.
                  "closing direction", "close direction"),
    "entry_price": ("entry price", "open price", "entry", "open", "price",
                    "avg entry price", "average entry", "price open"),
    "exit_price": ("exit price", "close price", "exit", "close",
                   "avg exit price", "average exit", "price close"),
    "size": ("size", "qty", "quantity", "filled qty", "shares", "volume", "lots",
             "units", "contracts", "amount", "position size", "lot size"),
    "stop_price": ("stop price", "stop", "sl", "stop loss", "stoploss", "s l",
                   "stop level"),
    # Narrow on purpose: "fees" alone could be the exchange's or the broker's,
    # and charging the wrong one twice is worse than asking.
    "commission": ("commission", "commissions", "comm", "ib commission",
                   "commission fees", "total commission", "brokerage"),
    # NOT "fee" or "fees". A crypto venue calls its charge a fee and it is the
    # whole of the cost there, so mapping it would be right -- but on a
    # futures export "Fees" is as likely to be the exchange's, which the model
    # charges separately, and charging it twice is worse than asking. The
    # lookup does not know which market a file is from. So a crypto submitter
    # points at their fee column by hand, which is one click in a step they
    # were already going to confirm, and nobody is double-charged by a guess.
    "funding": ("funding", "funding fee", "funding fees", "funding paid",
                "funding cost", "funding payment", "funding payments",
                "total funding"),
}

# --- the fill schema, for the exports that give one row per execution ----

FILL_WANTED = ("symbol", "at", "date", "time", "side", "size", "price",
               "commission", "status")

# Required for a fill export: a symbol, a side, a size, a price, and the time --
# either as one column or as a date and a time, which is how an Interactive
# Brokers execution report writes it.
FILL_NEEDED = ("symbol", "side", "size", "price")

FILL_KNOWN = {
    "symbol": ("symbol", "contract", "contract name", "instrument", "ticker",
               "underlying symbol", "market", "pair"),
    # "trade date time" is Interactive Brokers' combined stamp on the Trades
    # Confirmation Report -- the file a retail account downloads -- documented
    # at ibkrguides.com/reportingreference/reportguide/tradestradeconfirm.htm.
    # Without it `p5j` found that whole export refused.
    "at": ("fill time", "filled at", "execution time", "date time", "timestamp",
           "fill date time", "executed at", "transaction time",
           "trade date time"),
    "date": ("trade date", "date", "fill date", "execution date"),
    "time": ("trade time", "time", "execution time of day"),
    "side": ("side", "b s", "buy sell", "action", "direction", "type",
             "order action"),
    "size": ("filled qty", "qty", "quantity", "size", "contracts", "lots",
             "volume", "shares", "amount", "fill qty", "filled quantity"),
    "price": ("fill price", "avg fill price", "trade price", "execute price",
              "execution price", "average price", "avg price", "price",
              "fill avg price"),
    # "fees comm" is Charles Schwab's single combined charge on its
    # Transactions export (the header reads `Fees & Comm`), sourced in `p5j`
    # from the literal header line in redstreet/beancount_reds_importers. It is
    # here and NOT in KNOWN above: the reason bare "fees" is refused is that on
    # a futures export it may be the exchange's fee, which the model charges
    # separately -- and this name says commission in it, on a file that is one
    # row per execution, which is the only shape it was sourced for.
    "commission": ("commission", "ib commission", "commissions", "comm",
                   "total commission", "brokerage", "fees comm"),
    "status": ("status", "order status", "state"),
}


# --- what shape the export is, which matters more than the column names --

ROUND_TRIP, FILLS, UNREADABLE = "round trip", "fills", "unreadable"

# Headers that name ONE fill's time, price or quantity rather than an entry and
# an exit. They are deliberately NOT in KNOWN: mapping `Fill Time` to entry_at
# would make a fill-level export look like a half-read round trip, and the
# engine would then measure trades that were never closed.
FILL_SIGNS = (
    "fill time", "fill price", "avg fill price", "trade time", "trade date",
    "trade price", "execute price", "filled at", "execution time",
    "date time",      # IBKR's flex execution stamp
    "trade date time",  # and the combined one on its confirmation report
    "open close indicator", "position disposition", "e x",
)


def repeated(headers: Sequence[str]) -> Tuple[str, ...]:
    """Header names the file uses more than once, normalised.

    Not a curiosity, and the reason it is checked on the raw header line rather
    than after the file is read: a CSV reader keeping rows under their column
    names keeps the LAST column of a repeated name, so a file with two columns
    called Price hands every row the CLOSING price under that name. A mapping
    that then pointed our entry price at it would be reading the exit and
    calling it the entry -- a wrong number, silently, which is the one failure
    this product may not have.

    MetaTrader 4 writes exactly that file: its statement has two columns called
    Price and its history tab has two called Price and two called Time
    (metatrader4.com, terminal_account_history). Found by the survey in
    `analysis/mapping_survey.py`, task `p5j`.
    """
    # A blank header is not a name, so two of them are not the same name
    # twice. Real files have them -- a trailing separator on the header line,
    # a spacer column -- and refusing those files produced a sentence that
    # named nothing at all: "the same column name more than once: .". Found
    # in `p5n`, on DEGIRO's and Directa's own exports. A blank column is
    # instead one we will not read, which the page already lists.
    counted = Counter(_flat(header) for header in headers if _flat(header))
    return tuple(sorted(name for name, many in counted.items() if many > 1))


def two_of_a_name(headers: Sequence[str]) -> str:
    """The refusal, with the thing to do about it in it.

    A refusal a submitter cannot act on is a dead end, and this one has a
    thirty-second answer: rename one of the two columns. We do not rename them
    ourselves, and we do not take the file's order as the answer -- which of
    two columns called Price is the exit would be a guess at a price.
    """
    twice = repeated(headers)
    seen = [header for header in headers if _flat(header) in twice]
    return ("This file uses the same column name more than once: {}. Once the "
            "file is read, nothing can tell those columns apart, and guessing "
            "which of them is the exit would be guessing at a price -- so the "
            "file is refused rather than read wrong. Rename one of each pair "
            "(for a pair of prices, `Open Price` and `Close Price`) and send it "
            "again.".format(", ".join(sorted(set(seen)))))


class NotConfirmed(Exception):
    """A mapping nobody checked. It is not applied."""


class Unmappable(Exception):
    """The answer did not name columns of this file. Carries a sentence."""


@dataclass(frozen=True)
class Guess:
    """Our name -> the file's own header, and where that came from.

    `needed` is which schema this mapping is for: the closed-position columns by
    default, or `FILL_NEEDED` for an export of single executions. The two
    schemas disagree about what a price column means, so a mapping carries which
    one it belongs to rather than leaving the caller to remember.
    """
    columns: Mapping[str, str]
    source: str
    confirmed: bool = False
    needed: Tuple[str, ...] = COLUMNS

    @property
    def missing(self) -> Tuple[str, ...]:
        """Required columns still unmapped. The optional ones are never in here."""
        return tuple(name for name in self.needed if name not in self.columns)

    @property
    def complete(self) -> bool:
        return not self.missing

    def unused(self, headers) -> Tuple[str, ...]:
        """Columns of the file nothing was mapped to -- shown, never read."""
        taken = set(self.columns.values())
        return tuple(header for header in headers if header not in taken)


def headers_of(rows: Sequence[Mapping]) -> Tuple[str, ...]:
    """The file's column names, in first-seen order, and no values.

    This is the whole of what leaves the submitter's file on the way to a model.
    """
    seen = []
    for row in rows:
        for key in row:
            if key not in seen:
                seen.append(key)
    return tuple(seen)


_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_ACRONYM = re.compile(r"(?<=[A-Z])(?=[A-Z][a-z])")


def _flat(text) -> str:
    """Lowercased, with camelCase split and every run of non-letters one space.

    `ContractName` and `ExecutePrice` carry no separator at all -- the futures
    exports are full of them, and without the split they normalise to one word
    that matches nothing. `S / L` and `B/S` come out as `s l` and `b s`.
    """
    spaced = _ACRONYM.sub(" ", _CAMEL.sub(" ", str(text)))
    return re.sub(r"[^a-z0-9]+", " ", spaced.lower()).strip()


def obvious(headers: Sequence[str]) -> Guess:
    """What the committed list recognises, with no model involved at all.

    Most exports are matched outright here, and then the model is never called.
    A header already claimed by an earlier name is not claimed twice.
    """
    flat = {_flat(header): header for header in reversed(list(headers))}
    found, taken = {}, set()
    for name in WANTED:
        for candidate in KNOWN[name]:
            header = flat.get(candidate)
            if header is not None and header not in taken:
                found[name] = header
                taken.add(header)
                break
    return Guess(columns=found, source=LOOKED_UP)


def obvious_fills(headers: Sequence[str]) -> Guess:
    """The same lookup, against the fill schema rather than the round-trip one.

    Kept separate from `obvious()` on purpose: the two schemas disagree about
    what a price column means. In a closed-position export `Price` is the entry;
    in a fill export it is the only price there is. One table trying to serve
    both is how `Fill Time` ends up as an entry time.
    """
    flat = {_flat(header): header for header in reversed(list(headers))}
    found, taken = {}, set()
    for name in FILL_WANTED:
        for candidate in FILL_KNOWN[name]:
            header = flat.get(candidate)
            if header is not None and header not in taken:
                found[name] = header
                taken.add(header)
                break
    # One stamp or two halves, never half of one.
    if "at" not in found and not {"date", "time"} <= set(found):
        found.pop("date", None)
        found.pop("time", None)
    return Guess(columns=found, source=LOOKED_UP, needed=FILL_NEEDED)


def fills_missing(guess: Guess) -> Tuple[str, ...]:
    """What a fill export still needs. The time counts as found either way."""
    lacking = [name for name in FILL_NEEDED if name not in guess.columns]
    if "at" not in guess.columns and not {"date", "time"} <= set(guess.columns):
        lacking.append("at")
    return tuple(lacking)


def question(headers: Sequence[str], still_needed=None) -> str:
    """The prompt. It is handed header names, so it cannot contain a number.

    `still_needed` narrows it to what `obvious()` could not place, which is the
    usual case: a model is asked about two odd columns, not about eight.
    """
    headers = list(headers)
    names = [name for name in WANTED if still_needed is None or name in still_needed]
    lines = [
        "A trading record was uploaded. Say which of its columns holds each of "
        "the quantities below.",
        "",
        "The quantities:",
    ]
    lines += ["  {} -- {}".format(name, says)
              for name, says in WHAT_WE_NEED if name in names]
    lines += [
        "",
        "The file's columns, and these are the only strings you may answer with:",
    ]
    lines += ["  {}".format(header) for header in headers]
    lines += [
        "",
        "Reply with JSON only: an object whose keys are quantity names from the "
        "first list and whose values are column names copied exactly from the "
        "second. Leave out any quantity you cannot find a column for -- a wrong "
        "answer is worse than a missing one, because the submitter is shown your "
        "answer and may not notice a plausible mistake. Do not reply with a "
        "value from the file; you have not been shown any, and an answer that is "
        "not one of the column names above will be refused.",
    ]
    return "\n".join(lines)


def read_answer(answer: str, headers: Sequence[str], wanted=None) -> Guess:
    """The model's reply, reduced to a choice among `headers`.

    Every value returned is an element of `headers`, matched from the answer and
    taken from the list -- so the only thing a model can do to the mapping is
    choose badly, and the submitter is shown the choice. It cannot inject a
    value, because a value is not a header and is refused.

    `wanted` is which schema the answer is for: the closed-position quantities
    by default, `FILL_WANTED` for an export of single executions. A name from
    the other schema is refused rather than silently accepted, because the two
    disagree about what a price column means.
    """
    headers = list(headers)
    wanted = WANTED if wanted is None else tuple(wanted)
    needed = COLUMNS if wanted == WANTED else FILL_NEEDED
    try:
        said = json.loads(answer)
    except (TypeError, ValueError):
        raise Unmappable("the answer was not JSON, so no column was named")
    if not isinstance(said, dict):
        raise Unmappable("the answer was not an object naming one column per quantity")

    strange = [str(key) for key in said if key not in wanted]
    if strange:
        raise Unmappable(
            "the answer named {}, which is not a quantity this engine reads"
            .format(", ".join(sorted(strange))))

    by_flat = {}
    for header in headers:
        by_flat.setdefault(_flat(header), header)

    found, taken = {}, {}
    for name in wanted:
        if name not in said:
            continue
        value = said[name]
        if not isinstance(value, str):
            raise Unmappable(
                "for {} the answer gave {!r}, which is not the name of a column"
                .format(name, value))
        header = by_flat.get(_flat(value))
        if header is None:
            raise Unmappable(
                "for {} the answer gave {!r}, and this file has no such column"
                .format(name, value))
        if header in taken:
            raise Unmappable(
                "the answer put both {} and {} in the column {!r}, and one "
                "column cannot be two quantities"
                .format(taken[header], name, header))
        found[name] = header
        taken[header] = name
    return Guess(columns=found, source=GUESSED, needed=needed)


def told(columns: Mapping[str, str], headers: Sequence[str], wanted=None) -> Guess:
    """The submitter naming the columns themselves. Confirmed by definition."""
    guess = read_answer(json.dumps(dict(columns)), headers, wanted)
    return replace(guess, source=ASKED, confirmed=True)


def confirm(guess: Guess, corrections: Optional[Mapping[str, str]] = None,
            headers: Optional[Sequence[str]] = None) -> Guess:
    """The submitter has seen the mapping and says it is right.

    Corrections go through the same gate as the model's answer, so a correction
    naming a column the file does not have is refused rather than trusted.
    """
    columns = dict(guess.columns)
    if corrections:
        if headers is None:
            raise Unmappable("a correction cannot be checked without the file's columns")
        fixed = read_answer(json.dumps(dict(corrections)), headers)
        columns.update(fixed.columns)
        for name, header in list(columns.items()):
            if name not in fixed.columns and header in set(fixed.columns.values()):
                del columns[name]       # the correction took that column over
    return replace(guess, columns=columns, confirmed=True)


def apply(rows: Sequence[Mapping], guess: Guess) -> list:
    """The submitted rows under our own names, ready for `engine.record.read`.

    Values are copied out of the rows by key. The mapping supplies a key and
    never a value, which is the sentence the whole module exists to make true.
    """
    if not guess.confirmed:
        raise NotConfirmed(
            "this mapping has not been confirmed by the submitter, and a mapping "
            "nobody checked is not applied")
    if not guess.complete:
        raise Unmappable(
            "no column was found for {}, and the record cannot be read without "
            "{}".format(", ".join(guess.missing),
                        "it" if len(guess.missing) == 1 else "them"))
    out = []
    for row in rows:
        out.append({name: row.get(header) for name, header in guess.columns.items()})
    return out


def shape(headers: Sequence[str], guess: Optional[Guess] = None) -> str:
    """Whether this export holds closed positions or single fills.

    Measured, not assumed: of the futures exports surveyed in
    `docs/broker-exports-futures.md`, only NinjaTrader's Trade Performance
    export carries an entry and an exit on one row. Tradovate's Orders export,
    an Interactive Brokers flex query at the Executions level and TopstepX all
    give one row per fill, and a fill is not a trade -- turning fills into
    closed positions is a decision (first in, first out, or last in) that moves
    the per-trade numbers and therefore the verdict. That decision is
    pre-registered (`docs/preregistration-fill-pairing.md`) and implemented
    (`engine/pairing.py`, task `p5e`), and this function is what routes a file
    to it: the two shapes are read by two different paths, and a fill export is
    never half-read as closed positions with the exit missing.
    """
    # A file that uses one name twice has no knowable shape: the duplicate
    # columns cannot be told apart once it is read, so neither lookup below is
    # entitled to an answer about it. The product refuses such a file earlier
    # and with a sentence that says what to do (`two_of_a_name`); this is only
    # here so that nothing can ask this function for a shape it cannot know.
    if repeated(headers):
        return UNREADABLE
    guess = obvious(headers) if guess is None else guess
    paired = all(name in guess.columns
                 for name in ("entry_at", "exit_at", "entry_price", "exit_price"))
    if paired:
        return ROUND_TRIP
    flat = {_flat(header) for header in headers}
    if flat & set(FILL_SIGNS):
        return FILLS
    # And a file that answers every question the fill schema asks IS a fill
    # export, whether or not it happens to use one of the names above. Added in
    # `p5j` from the survey: Charles Schwab's Transactions file has a side
    # column (`Action`), one price, one size and one date, and not one header on
    # the list above -- so it was refused as unreadable while being a perfectly
    # ordinary export of single executions. The round-trip shape is tested
    # first and still wins, so a file that really does carry an entry and an
    # exit on one row is not dragged in here.
    # The shape question is whether a row is one execution, and the time of day
    # is not part of that question -- `FILL_NEEDED` is a symbol, a side, a size
    # and a price. A file that answers all four and carries no entry/exit pair
    # is a fill export whose time we then have to ask about, which is a far
    # better answer to its submitter than "nothing in it looks like a fill".
    if not obvious_fills(headers).missing:
        return FILLS
    return UNREADABLE


#: A fill export with a date and no time of day. Charles Schwab's Transactions
#: file is one (`analysis/mapping_survey.py`, task `p5j`). The reason this is a
#: sentence and not a shrug: two fills on the same day have to be put in an
#: order before they can be paired, and taking the file's own row order would
#: be a decision of ours that moves every per-trade number -- the same kind of
#: decision as first-in-first-out, which this product pre-registers and
#: discloses rather than making quietly. So the file is not read until a time
#: is pointed at, and the submitter is told why rather than being told the file
#: is unreadable, which it is not.
NO_TIME_OF_DAY = (
    "This file gives a date for each fill but no time of day. Fills have to be "
    "put in an order before they can be paired into trades, and two fills on "
    "the same date cannot be ordered from a date alone -- using the order the "
    "rows happen to be in would be a decision of ours that moves the numbers, "
    "and we do not make that kind of decision silently. If one of the columns "
    "below does hold a time, point at it. If your broker can include one, "
    "export the file again with it."
)


#: Words for the fill schema's names, which `WHAT_WE_NEED` does not cover --
#: it is written for the closed-position columns and goes to a model.
FILL_IN_WORDS = {
    "symbol": "the instrument",
    "side": "whether the row bought or sold",
    "size": "how much was filled",
    "price": "the price it filled at",
    "at": "when it filled",
}


def _in_words(names, words=None) -> str:
    """Our column names as the words a submitter was shown for them."""
    said = dict(WHAT_WE_NEED) if words is None else dict(words)
    out = []
    for name in names:
        says = said.get(name, name)
        says = says.split(" -- ")[0].split("(")[0]
        out.append(says.split(":")[0].strip() if ":" in says else says.strip())
    if len(out) < 2:
        return "".join(out)
    return ", ".join(out[:-1]) + " and " + out[-1]


def looks_like_prose(headers: Sequence[str]) -> bool:
    """Whether the row we read as column names reads like a line of text.

    Directa puts `Conto : CONTO COGNOME NOME` above the table and pads it
    with commas to the table's width, so the width check in
    `engine.browser` cannot see it. One filled cell and the rest blank is not
    a row of column names, and saying so is a suggestion inside a refusal
    rather than a guess that changes a number.
    """
    filled = [header for header in headers if str(header).strip()]
    return len(headers) > 2 and len(filled) < 2


def nothing_we_know(headers: Sequence[str], raw=None) -> str:
    """Why this file could not be read, naming what was looked for.

    The sentence this replaces said "we could not find an entry and an exit in
    this file's columns, and nothing in it looks like a fill either" -- which
    20 of the 29 real exports measured in `p5n` received, and which tells their
    submitter nothing: not which columns were wanted, not which of theirs were
    recognised, and not that their file may not be a record of trades at all.
    """
    said = []
    for guess, needed, shaped, words in (
            (obvious(headers), COLUMNS, "closed positions, one row a trade",
             None),
            (obvious_fills(headers), FILL_NEEDED + ("at",),
             "single fills, one row an execution", FILL_IN_WORDS)):
        found = [name for name in needed if name in guess.columns]
        lost = [name for name in needed if name not in guess.columns]
        if not lost:
            continue
        if not found:
            said.append("As {} we need {}, and none of those is in this file."
                        .format(shaped, _in_words(needed, words)))
        else:
            said.append("As {} we found {}, and could not find {}."
                        .format(shaped, _in_words(found, words),
                                _in_words(lost, words)))
    named = [str(header).strip() for header in headers if str(header).strip()]
    said.append("This file's columns are: {}. If one of them is a column we "
                "were looking for, it is not under a name we know -- point at "
                "it yourself on this page.".format(", ".join(named))
                if named else
                "This file's header row has no column names in it at all.")
    if looks_like_prose(headers if raw is None else raw):
        said.append("The first line of this file does not look like a row of "
                    "column names: one cell is filled and the rest are blank. "
                    "Some brokers put an account line or a title above the "
                    "table. If yours did, delete everything above the row of "
                    "column names and send it again.")
    said.append("And if this file is not a record of trades -- a list of "
                "deposits, dividends, interest or fees -- then this report has "
                "nothing to say about it, which is no fault of the file.")
    return "We could not read this file as a record of trades. " + " ".join(said)


def why_not_readable(kind: str) -> str:
    """One sentence for a submitter whose file is the wrong shape.

    The UNREADABLE case is better answered by `nothing_we_know`, which has
    the headers to say something useful about; this stays for a caller that
    has only the kind.
    """
    if kind == FILLS:
        return ("This file lists single fills, one row for each time something was "
                "bought or sold, rather than closed positions. A fill is not a "
                "trade: pairing them up is a decision that changes the numbers, so "
                "we will not make it silently. It is read, the rule is first in, "
                "first out, and the sheet says above itself what that decision did "
                "and what the other rule would have said.")
    if kind == UNREADABLE:
        return ("We could not find an entry and an exit in this file's columns, and "
                "nothing in it looks like a fill either.")
    return ""


__all__ = ["WANTED", "ASKED", "LOOKED_UP", "GUESSED", "WHAT_WE_NEED", "KNOWN",
           "FILL_WANTED", "FILL_NEEDED", "FILL_KNOWN", "obvious_fills", "fills_missing",
           "ROUND_TRIP", "FILLS", "UNREADABLE", "FILL_SIGNS", "shape",
           "NO_TIME_OF_DAY",
           "why_not_readable",
           "Guess", "NotConfirmed", "Unmappable",
           "nothing_we_know", "looks_like_prose",
           "headers_of", "obvious", "question", "read_answer", "told", "confirm",
           "apply", "repeated", "two_of_a_name"]
