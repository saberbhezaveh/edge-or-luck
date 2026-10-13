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
)

# Headers seen on real exports, normalised. Not a guess the model makes and not
# a tunable: a committed list, in this file, changed by a commit. Order inside
# each tuple is the order they are tried, and the FIRST of our names to claim a
# header keeps it, which is why entry comes before exit everywhere.
KNOWN = {
    "symbol": ("symbol", "ticker", "instrument", "market", "pair", "asset",
               "contract", "security", "symbol ticker", "stock"),
    "entry_at": ("entry at", "entry time", "entry date", "open time", "open date",
                 "opened", "opened at", "time opened", "date time", "entry",
                 "open date time", "date"),
    "exit_at": ("exit at", "exit time", "exit date", "close time", "close date",
                "closed", "closed at", "time closed", "exit",
                "close date time"),
    "direction": ("direction", "side", "type", "action", "buy sell", "b s",
                  "long short", "position", "order type", "trade type"),
    "entry_price": ("entry price", "open price", "entry", "open", "price",
                    "avg entry price", "average entry", "fill price", "price open"),
    "exit_price": ("exit price", "close price", "exit", "close",
                   "avg exit price", "average exit", "price close"),
    "size": ("size", "qty", "quantity", "shares", "volume", "lots", "units",
             "contracts", "amount", "position size", "lot size"),
    "stop_price": ("stop price", "stop", "sl", "stop loss", "stoploss", "s l",
                   "stop level"),
}


class NotConfirmed(Exception):
    """A mapping nobody checked. It is not applied."""


class Unmappable(Exception):
    """The answer did not name columns of this file. Carries a sentence."""


@dataclass(frozen=True)
class Guess:
    """Our name -> the file's own header, and where that came from."""
    columns: Mapping[str, str]
    source: str
    confirmed: bool = False

    @property
    def missing(self) -> Tuple[str, ...]:
        """Required columns still unmapped. `stop_price` is never in here."""
        return tuple(name for name in COLUMNS if name not in self.columns)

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


def _flat(text) -> str:
    """Lowercased, with every run of non-letters becoming one space."""
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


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


def read_answer(answer: str, headers: Sequence[str]) -> Guess:
    """The model's reply, reduced to a choice among `headers`.

    Every value returned is an element of `headers`, matched from the answer and
    taken from the list -- so the only thing a model can do to the mapping is
    choose badly, and the submitter is shown the choice. It cannot inject a
    value, because a value is not a header and is refused.
    """
    headers = list(headers)
    try:
        said = json.loads(answer)
    except (TypeError, ValueError):
        raise Unmappable("the answer was not JSON, so no column was named")
    if not isinstance(said, dict):
        raise Unmappable("the answer was not an object naming one column per quantity")

    strange = [str(key) for key in said if key not in WANTED]
    if strange:
        raise Unmappable(
            "the answer named {}, which is not a quantity this engine reads"
            .format(", ".join(sorted(strange))))

    by_flat = {}
    for header in headers:
        by_flat.setdefault(_flat(header), header)

    found, taken = {}, {}
    for name in WANTED:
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
    return Guess(columns=found, source=GUESSED)


def told(columns: Mapping[str, str], headers: Sequence[str]) -> Guess:
    """The submitter naming the columns themselves. Confirmed by definition."""
    guess = read_answer(json.dumps(dict(columns)), headers)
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


__all__ = ["WANTED", "ASKED", "LOOKED_UP", "GUESSED", "WHAT_WE_NEED", "KNOWN",
           "Guess", "NotConfirmed", "Unmappable",
           "headers_of", "obvious", "question", "read_answer", "told", "confirm",
           "apply"]
