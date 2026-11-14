"""The one entry point a browser page calls to turn a file into a sheet.

The engine was already free of numpy and pandas (`p4c`), so a page can carry
the Pyodide core and these twenty-odd source files and nothing else. This
module is the seam: text in, sheet HTML out, no file system, no network, no
clock beyond the issue date it is handed.

It is deliberately narrow. Deciding which column of a broker's export is the
entry price is `engine.mapping`'s job and the upload flow's (`p5b`); this takes
rows that already carry the names in `record.COLUMNS` and nothing more clever
than that. One market, futures, because that is the first market.
"""
import csv
import datetime as dt
import io
import json
from typing import Callable, Mapping, NamedTuple, Optional, Tuple

from dataclasses import replace

from engine.checks import inspect, inspected_every_boundary
from engine.mapping import (FILL_NEEDED, FILL_WANTED, FILLS,
                            ROUND_TRIP, WANTED, NotConfirmed, Unmappable, apply,
                            fills_missing, headers_of, obvious, obvious_fills,
                            nothing_we_know, repeated, shape, told,
                            two_of_a_name,
                            why_not_readable)
from engine.pairing import (FIFO, LEFT_OPEN, LIFO, MOST_LEFT_OPEN, NO_CLOCK,
                            as_record, no_clock_in,
                            inspected_both_ways, open_share, pair, read_fills,
                            too_much_left_open)
from engine.markets.crypto import (FEES_PAID, FUNDING_PAID, SPREAD_BPS,
                                  CryptoPerpetualCost, CryptoSpotCost)
from engine.markets.forex import FINANCING
from engine.markets.forex import SPREAD as FX_SPREAD
from engine.markets.forex import ForexCost
from engine.markets.listed_equity import SPREAD as LISTED_SPREAD
from engine.markets.listed_equity import ListedEquityCost
from engine.markets.listed_equity import markets as listed_markets
from engine.markets.futures import CMEFuturesCost, ONE_TICK
from engine.markets.us_equity import USEquityCost
from engine.record import (BACKTEST, EXAMPLE, LIVE, Problem, Unusable, read,
                           settled_order, settled_separator)
from engine.dates import BOTH
from engine.numbers import AMBIGUOUS as COMMA_AMBIGUOUS
from engine.numbers import DOT, WRITTEN_AS, as_number
from engine.render import sheet_html
from engine.sheet import VOID

#: The sentence the free tier is sold on, and the way to check it. One copy,
#: because a promise written twice is a promise that will disagree with itself.
#: The pages ask for it rather than carrying their own.
PRIVACY = (
    "What you put into this page is read here, in this tab. It is not uploaded, "
    "not stored and not sent anywhere -- and you do not have to take our word "
    "for that. Open your browser's network tab, leave it open, and use the "
    "page: once it has finished loading you will see no requests at all. The "
    "page itself came from our server, the way any page does. Nothing you put "
    "in goes back."
)

#: What the thing is for, in the words it is sold in. One copy, for the same
#: reason PRIVACY is one copy: the positioning is a promise too, and a promise
#: written on two pages is a promise that will disagree with itself.
#:
#: The distinction it has to carry (task `p5d`): this inspects a record, it
#: does not rule on a person's trading, and NOT PASSED is far more often "not
#: enough record yet" than "wrong idea". Somebody who reads it as a verdict
#: either walks away from something that was fine or argues with a sheet that
#: never made the claim they are arguing with.
WHAT_THIS_IS = (
    "This measures one thing: how much of what a trading record shows could be "
    "told apart from luck. It is not a judgement of your trading and it cannot "
    "tell you whether to keep going. A record that does not pass is far more "
    "often one that is not big enough yet than one with a bad idea behind it -- "
    "and which of the two you have is worth knowing before three more years of "
    "trading rather than after."
)

#: Columns a reader must turn into numbers before the record sees them. A CSV
#: hands everything over as text, and `read` is entitled to refuse text.
NUMBERS = ("entry_price", "exit_price", "size", "stop_price", "commission")


def _market_futures(commission: Optional[float]) -> Tuple[object, Callable]:
    """The futures model, and the two things it will not invent.

    One tick of spread, declared on the sheet rather than assumed quietly
    (p2e); the caller does not get to turn that declaration off. And the
    broker's commission, which the model refuses to guess -- so if the file
    does not carry a commission column and the submitter does not say what
    they paid, nothing is priced and C1 says exactly that. A sheet that
    reports a cost nobody supplied would be worse.
    """
    extras = {"spread_ticks": ONE_TICK}
    if commission is not None:
        extras["commission"] = float(commission)
    return CMEFuturesCost(), (lambda trade: dict(extras))


def _market_us_equity(spread_cents: Optional[float]) -> Tuple[object, Callable]:
    """US listed equities -- for a record that is not one of ours.

    The model was the first implementation of the cost interface and is already
    general: it invents no spread, takes the commission out of the file, and
    refuses a date its published rates were never checked for. What it did not
    have was a DOOR, so until now the page could not read the commonest kind of
    record there is. Three things are decided here.

    THE SPREAD IS IN CENTS AND IN ITS OWN FIELD. The crypto door asks for basis
    points; this one asks for cents, because that is the unit a US equity
    trader observes and the unit our own measurement came back in -- a median
    of one cent (docs/cost-model.md). They are not the same number and they do
    not share a parameter: one cent on a $300 share is 0.33 bps, so a unit read
    wrong here would understate the cost threefold, which is the one direction
    a cost error is never allowed to take. `p1h` was a week ago and it was a
    unit mistaken for a question.

    NO DEFAULT. Without a spread the trade is unpriced and C1 reports how many,
    which is what `p3e` settled for everything we do not know. Zero would be
    the most flattering number on offer.

    AND THE ORDER STYLE IS NOT OFFERED. The model will charge no spread at all
    for a resting order, which is true of a patient trader and is also a
    one-click way to make any record look better. It stays `aggressive`, both
    legs crossing, and the sheet carries the model's own sentence saying so.
    """
    extras = {}
    if spread_cents is not None:
        extras["spread"] = float(spread_cents) / 100.0
    return USEquityCost(), (lambda trade: dict(extras))


def _market_forex(spread_price: Optional[float]) -> Tuple[object, Callable]:
    """Retail forex, where the dealer is the market.

    The spread arrives in the UNITS OF THE PRICE and not in pips. A pip is the
    last decimal place the submitter's own platform shows for a pair, which is
    their platform's convention and not a fact this engine may assert: the
    regulator pages `engine/markets/forex.py` is built from do not define one,
    and assuming 0.0001 would be out by a hundred on a yen pair. The page says
    what the unit means in the submitter's own terms and passes the number
    through untouched.

    The financing comes off each trade, like a perpetual's funding and for the
    same reason: it is per position and could never be one number for a whole
    record.
    """
    def extras_for(trade):
        extras = {}
        if spread_price is not None:
            extras[FX_SPREAD] = float(spread_price)
        financing = trade.extras.get(FINANCING) if trade.extras else None
        if financing not in (None, ""):
            extras[FINANCING] = float(financing)
        return extras

    return ForexCost(), extras_for


def _market_listed_equity(where: str,
                          spread_price: Optional[float]) -> Tuple[object, Callable]:
    """Shares on a market outside the United States.

    The spread arrives in the units of the price, not in cents: there is no
    minor unit that is true of pence, yen, rupees and reais at once. A market
    whose statutory charges nobody has read is refused by name by the model
    itself, which is where that refusal belongs.
    """
    extras = {}
    if spread_price is not None:
        extras[LISTED_SPREAD] = float(spread_price)
    return ListedEquityCost(where), (lambda trade: dict(extras))


def _market_crypto(spread_bps: Optional[float],
                   perpetual: bool) -> Tuple[object, Callable]:
    """Crypto, where every figure in the cost is the submitter's own.

    There is no table of rates in `engine/markets/crypto.py` and no default
    here either: the venue is the broker, so the fee is whatever their export
    says it was, and the spread has no exchange minimum to fall back on. What
    this does is carry the page's spread figure and lift the funding off each
    trade -- funding is per position and cannot be one number for a record.
    """
    model = CryptoPerpetualCost() if perpetual else CryptoSpotCost()

    def extras_for(trade):
        # The fee is NOT taken from the page here, the way the futures
        # commission is. On a futures export the commission is one rate a
        # trader knows off by heart; a crypto fee is per fill, it differs
        # between the two legs when one was a maker and the other a taker,
        # and every crypto export carries it. So it comes out of the file --
        # `engine.checks.to_frame` puts the mapped commission column in ahead
        # of anything we supply -- and a file without one is unpriced, which
        # is what `p3e` decided happens when we do not know something.
        #
        # Funding is per position and could never have been one number for a
        # whole record, so it comes off the trade too.
        extras = {}
        if spread_bps is not None:
            extras[SPREAD_BPS] = float(spread_bps)
        funding = trade.extras.get(FUNDING_PAID) if trade.extras else None
        if funding not in (None, ""):
            extras[FUNDING_PAID] = float(funding)
        return extras

    return model, extras_for


#: Every market takes the same three keyword figures and reads the ones that
#: mean something to it. They are passed BY NAME at the one call site, so a
#: spread in cents can never arrive where a spread in basis points was meant.
MARKETS: dict = {
    "cme_futures": lambda commission=None, spread_bps=None, spread_cents=None,
                    spread_price=None:
        _market_futures(commission),
    "crypto_perpetual": lambda commission=None, spread_bps=None, spread_cents=None,
                    spread_price=None:
        _market_crypto(spread_bps, True),
    "crypto_spot": lambda commission=None, spread_bps=None, spread_cents=None,
                    spread_price=None:
        _market_crypto(spread_bps, False),
    "us_equity": lambda commission=None, spread_bps=None, spread_cents=None,
                    spread_price=None:
        _market_us_equity(spread_cents),
    # The spread arrives in the units of the price, which is neither cents nor
    # basis points, so it travels in its own parameter for the reason the cents
    # field exists at all: a unit read wrong is a cost read wrong.
    "forex": lambda commission=None, spread_bps=None, spread_cents=None,
                    spread_price=None: _market_forex(spread_price),
}

#: One door per market whose statutory charges have been read. The key the page
#: sends is `listed_equity.uk`, so adding a market is adding a sourced table to
#: `config.toml` and nothing else -- and a market that is not there is refused
#: by `ListedEquityCost` by name rather than quietly priced at nothing.
for _where in listed_markets():
    MARKETS["listed_equity." + _where] = (
        lambda commission=None, spread_bps=None, spread_cents=None,
               spread_price=None, where=_where:
        _market_listed_equity(where, spread_price))


#: The characters a trading export is separated by. Comma first, because it
#: is what this reader always assumed and it wins a tie.
DELIMITERS = (",", ";", "\t", "|")


def delimiter(text: str) -> str:
    """Which character separates this file's columns.

    A fact about the file rather than a choice about how to read it: the one
    that splits the header line into more than one column, with the comma
    winning a tie. Semicolons are what a spreadsheet exports in every place
    that writes `40,5` for forty and a half -- the same places that write
    03/02/2026 for the third of February -- so a reader that assumed commas
    saw a one-column file and said something untrue about it. Task `p5l`.
    """
    lines = text.splitlines()
    first = lines[0] if lines else ""
    wide = {}
    for one in DELIMITERS:
        wide[one] = len(next(csv.reader([first], delimiter=one), []))
    most = max(wide.values(), default=0)
    if most <= 1:
        return ","
    for one in DELIMITERS:
        if wide[one] == most:
            return one
    return ","


def cells_from_csv(text: str):
    """CSV text to rows of trimmed strings, under the file's own headers.

    A blank cell becomes an absent one rather than empty text, because a record
    with no stop column and a record with an empty stop column are the same
    record, and `read` says so much better than a float conversion would.
    """
    out = []
    for row in csv.DictReader(io.StringIO(text), delimiter=delimiter(text)):
        out.append({name.strip(): str(value).strip()
                    for name, value in row.items()
                    if name is not None and value is not None
                    and str(value).strip() != ""})
    return out


def header_row(text: str):
    """The file's first line as names, before a reader can collapse them.

    `cells_from_csv` puts each row under its column names, and a reader doing
    that keeps the LAST column of a repeated name -- so by the time rows exist,
    a file with two columns called Price has lost one of them silently. This
    reads the header line itself, which is the only place the duplication is
    still visible. Task `p5j`.
    """
    for row in csv.reader(io.StringIO(text), delimiter=delimiter(text)):
        return tuple(cell.strip() for cell in row)
    return ()


def _above_the_header(text: str):
    """A line above the row of column names, which some statements have.

    A reader takes the first line as the header. If a later line is WIDER
    than the first, the first was not the header -- and the extra cells of
    every row were being dropped in silence, which left the file looking
    like it had one column and no fills in it. Task `p5l`.
    """
    lines = list(csv.reader(io.StringIO(text), delimiter=delimiter(text)))
    if not lines:
        return None
    width = len(lines[0])
    wider = max((len(line) for line in lines[1:]), default=width)
    if wider <= width:
        return None
    return ("The first line of this file has {} and a later line has "
            "{}. The first line is read as the row of column names, so there is "
            "something above that row -- an account number or a title, which "
            "some brokers put at the top of a statement. Delete whatever is "
            "above the row of column names and send the file again."
            .format("1 column" if width == 1 else "{} columns".format(width),
                    wider))


def _refused_for_two_of_a_name(text: str):
    """The refusal, as the answer the seam hands back, or None."""
    above = _above_the_header(text)
    if above is not None:
        return json.dumps({"ok": False, "refused": [above]})
    headers = header_row(text)
    if not repeated(headers):
        return None
    return json.dumps({"ok": False, "refused": [two_of_a_name(headers)]})


def as_numbers(rows, decimal=DOT):
    """The columns `read` is entitled to refuse as text, turned into floats.

    By OUR names, so this runs after a mapping and never before one.

    `decimal` says which character is the decimal point, settled from the
    whole file by the caller. It used to be a bare `float()` here, which
    refused `$40.51` with a Python exception for a sentence; and `read`,
    reached by every other path, used to delete commas, which turned `40,5`
    into 405. `engine/numbers.py` is the argument.
    """
    def one(name, value):
        # An absent cell stays absent. `apply` fills a column the file does
        # not have with None, and turning that into a number produced
        # `could not convert string to float: 'None'` -- a Python exception
        # shown to a submitter whose only crime was a total line at the foot
        # of a statement. `read` has a sentence for an empty cell.
        if name not in NUMBERS or value is None or str(value).strip() == "":
            return value
        return as_number(value, decimal)

    return [{name: one(name, value) for name, value in row.items()}
            for row in rows]


def rows_from_csv(text: str):
    """A file whose headers are already our own names.

    The repeated-name guard is here too, and not only on the mapped path: a
    file carrying two columns called `entry_price` loses one of them in exactly
    the same silent way.
    """
    above = _above_the_header(text)
    if above is not None:
        raise Unusable([Problem(None, above)])
    headers = header_row(text)
    if repeated(headers):
        raise Unusable([Problem(None, two_of_a_name(headers))])
    rows = cells_from_csv(text)
    decimal, _, refused = settled_separator(
        [row.get(name) for row in rows for name in NUMBERS])
    if refused:
        raise Unusable([Problem(None, refused)])
    return as_numbers(rows, decimal)


class Measured(NamedTuple):
    """What measuring a record produces.

    `under_lifo` only for a fill file. `record` is the trades the sheet was
    computed from -- the browser has no use for it, and the server fingerprints
    them so that a later report can be shown to be the same record grown
    (`server/continuity.py`, task `p6d`). It is carried here rather than
    rebuilt there, so that the trades fingerprinted are the trades measured.
    """
    sheet: object
    under_lifo: Optional[object] = None
    record: Optional[object] = None


def measure_rows(rows, provenance: str, variants_tried: int,
                 market: str = "cme_futures", commission: Optional[float] = None,
                 kind: str = ROUND_TRIP,
                 spread_bps: Optional[float] = None,
                 open_volume=None,
                 spread_cents: Optional[float] = None,
                 spread_price: Optional[float] = None,
                 date_order=None, number_format=None,
                 also_say=()) -> Measured:
    """Mapped rows in, the sheet out. THE path every sheet is made by.

    The page in the reader's tab and the server that signs a report both come
    through here. Two implementations of one measurement would have to be kept
    identical for ever, which is the arrangement `docs/brand-two-sites.md`
    turned down, and a test that catches the divergence afterwards is worse
    than not having the divergence.
    """
    # Sentences the caller settled before the rows got here. The mapped path
    # turns cells into numbers before `read` sees them, so a disclosure about
    # HOW they were read -- which character was the decimal point -- cannot
    # be worked out by the reader any more and travels with them instead. It
    # goes on the sheet rather than only on the page, because the sheet is
    # what gets screenshotted.
    if market not in MARKETS:
        raise ValueError("no cost model for {!r}; this page knows {}".format(
            market, ", ".join(sorted(MARKETS))))
    model, extras_for = MARKETS[market](commission=commission,
                                        spread_bps=spread_bps,
                                        spread_cents=spread_cents,
                                        spread_price=spread_price)
    if kind == FILLS:
        under_fifo, under_lifo = inspected_both_ways(
            rows, model, provenance, int(variants_tried), extras_for,
            date_order=date_order, number_format=number_format)
        paired = as_record(rows, provenance, int(variants_tried), FIFO,
                           None, getattr(model, "rebates_are_real", False),
                           date_order, number_format)
        sheet = _with_boundary(under_fifo, paired, model, extras_for)
        fills, _ = read_fills(rows, getattr(model, "rebates_are_real", False),
                              date_order, number_format)
        _, left_open, opened = pair(fills, FIFO)
        sheet = _withheld_for_open_volume(sheet, (left_open, opened))
        return Measured(_also_said(sheet, also_say), under_lifo, paired)
    record = read(rows, provenance=provenance, variants_tried=int(variants_tried),
                  extras_columns=model.carries, date_order=date_order,
                  number_format=number_format)
    sheet = inspect(record, model, extras_for)
    sheet = _withheld_for_open_volume(_with_boundary(sheet, record, model, extras_for),
                                      open_volume)
    return Measured(_also_said(sheet, also_say), None, record)


def _also_said(sheet, lines):
    """Notes the caller settled, on the sheet. Never on a voided one."""
    lines = tuple(line for line in lines if line)
    if not lines or not sheet.notes and sheet.verdict == VOID:
        return sheet
    return replace(sheet, notes=tuple(sheet.notes) + lines)


def _withheld_for_open_volume(sheet, open_volume):
    """The sheet's own promise about open volume, kept.

    `open_volume` is `(left_open, opened)` or None. The fill path works it out
    from the file. A caller that paired the fills itself -- the real-record
    study pairs them so it can attach a funding ledger the fill path has no
    place for -- hands it in, so that the rule lives here once instead of being
    re-stated wherever somebody happens to know the share.

    Every fill-built record carries the sentence "The threshold above which we
    issue no grade is 10%". Until 1 November 2026 nothing enforced it. The share
    was computed, printed in a note and handed to the page -- and `Sheet.gradeable`
    never saw it, so a record with 28% of what it opened still open could come
    out PROVEN and gradeable while its own note promised it no grade. A promise
    on the sheet that the code does not keep is worse than no promise.

    Found by the first real record that ever reached PROVEN; section 7 of
    docs/economic-bar-without-r.md.
    """
    if not open_volume:
        return sheet
    left_open, opened = open_volume
    if not too_much_left_open(left_open, opened):
        return sheet
    return replace(sheet, sensitive=sheet.sensitive + (LEFT_OPEN,))


def _with_boundary(sheet, record, model, extras_for):
    """The session-boundary clause, for a market that has no session.

    `docs/preregistration-day-boundary.md` applies to a market that does not
    hand us a day. Where one does -- a stock market opens and closes, a
    futures contract settles -- the day is not our choice and there is nothing
    to falsify, so nothing is added and nothing is said.
    """
    if model.supplies_its_own_day:
        return sheet
    checked, _ = inspected_every_boundary(record, model, extras_for)
    return replace(
        sheet,
        notes=tuple(sheet.notes) + tuple(n for n in checked.notes
                                         if n not in sheet.notes),
        sensitive=sheet.sensitive + tuple(n for n in checked.sensitive
                                          if n not in sheet.sensitive))


def sheet_from_csv(text: str, variants_tried: int, provenance: str = LIVE,
                   market: str = "cme_futures", commission: Optional[float] = None,
                   report_number: str = "PREVIEW",
                   issued: Optional[dt.date] = None) -> str:
    """A file somebody uploaded, inspected, as the page shows it.

    `variants_tried` is the submitter's own count. It sets the bar the result
    is measured against, so it is required rather than defaulted: a missing
    count silently becomes a bar for one trial, which is the most generous bar
    there is.

    `commission` is what the broker charges a side, and it is optional in the
    only sense that matters -- a file that carries its own commission column
    does not need it, and without either the sheet comes back with its cost
    lines unmeasured rather than with a cost somebody made up.
    """
    measured = measure_rows(rows_from_csv(text), provenance, variants_tried,
                            market, commission)
    return sheet_html(measured.sheet, report_number, issued)


def sheet_or_refusal(text: str, variants_tried: int, **how) -> str:
    """The same thing, as one JSON object, for a caller that is not Python.

    A file somebody uploads can be unreadable, and a record can carry an
    instrument this report has no rates for. Both of those are answers --
    sentences we wrote, naming the row and what we do know -- and both reach
    the page as an exception, which a browser would otherwise show as a stack
    trace with our source in it.

    So the seam returns `{"ok": true, "sheet": ...}` or
    `{"ok": false, "refused": [...sentences...]}`. Anything else raises, which
    is correct: a bug of ours is not a message to a stranger.
    """
    try:
        return json.dumps({"ok": True,
                           "sheet": sheet_from_csv(text, variants_tried, **how)})
    except Unusable as refused:
        return json.dumps({"ok": False,
                           "refused": [str(problem) for problem in refused.problems]})


def look_at_csv(text: str) -> str:
    """What this file is, and which column we think is which. JSON out.

    Nothing is measured here and nothing is read as a number. The file's own
    headers go out with the guess beside them, so the submitter can see what we
    think before anything is computed -- and the first row's values go with
    them, because a header called `Px` means nothing until you see 5312.25
    underneath it.
    """
    two = _refused_for_two_of_a_name(text)
    if two is not None:
        return two
    rows = cells_from_csv(text)
    if not rows:
        return json.dumps({"ok": False, "refused": ["There are no rows in this file."]})
    headers = list(headers_of(rows))
    kind = shape(headers)
    if kind == ROUND_TRIP:
        guess, wanted, missing, says = obvious(headers), WANTED, None, []
        dated_columns = ("entry_at", "exit_at")
        numeric_columns = NUMBERS
    elif kind == FILLS:
        # A fill is not a trade, and pairing them is a decision rather than a
        # reading -- which is why the page is told `kind` and says so out loud
        # before it shows a number. docs/preregistration-fill-pairing.md.
        guess, wanted = obvious_fills(headers), FILL_WANTED
        missing = list(fills_missing(guess))
        # A file with a date and no clock IS read, in the order its rows are
        # in, and the sentence saying so is the engine's own -- one copy, the
        # same words here and on the sheet. `docs/preregistration-row-order.md`.
        dated = ("date" in guess.columns and "at" not in guess.columns
                 and "time" not in guess.columns
                 and no_clock_in(row.get(guess.columns["date"])
                                 for row in rows))
        says = [NO_CLOCK] if dated else []
        dated_columns = ("at", "date")
        numeric_columns = ("price", "size", "commission")
    else:
        # Naming what was wanted and what was recognised. The old sentence
        # said neither, and 20 of the 29 real exports measured in `p5n` got it.
        return json.dumps({"ok": False, "kind": kind,
                           "refused": [nothing_we_know(
                               headers, header_row(text))]})
    # Which way round this file writes its dates, from the columns we think
    # hold them. Asked here rather than at the end, because a submitter who
    # has to be asked should be asked in the same breath as the mapping --
    # both are guesses of ours that they are the ones who can settle.
    cells = [row.get(guess.columns[name])
             for name in dated_columns if name in guess.columns
             for row in rows]
    order, dated, refused = settled_order(cells)
    if refused and order == BOTH:
        return json.dumps({"ok": False, "refused": [refused]})
    if dated:
        says = list(says) + [dated]
    if refused:
        # The page is about to ask the question; the sentence is why it is
        # asking. A control with no explanation beside it gets a shrug and a
        # click, and this one decides which month a trade happened in.
        says = list(says) + [refused]
    # And the same for the decimal point, which decides whether a cell is a
    # thousand or one.
    numbers = [row.get(guess.columns[name])
               for name in numeric_columns if name in guess.columns
               for row in rows]
    which, pointed, no_point = settled_separator(numbers)
    if no_point and no_point != COMMA_AMBIGUOUS:
        # Not the question but the other refusal: a file that contradicts
        # itself about its own numbers cannot be read at all, so a mapping
        # screen for it would be a dead end.
        return json.dumps({"ok": False, "refused": [no_point]})
    if pointed:
        says = list(says) + [pointed]
    if no_point:
        says = list(says) + [no_point]
    return json.dumps({
        "ok": True, "kind": kind, "rows": len(rows), "headers": headers,
        "ask_date_order": bool(refused),
        "ask_number_format": bool(no_point),
        "columns": dict(guess.columns),
        "missing": list(guess.missing) if missing is None else missing,
        "unused": list(guess.unused(headers)),
        "first_row": {header: rows[0].get(header, "") for header in headers},
        "wanted": list(wanted),
        "pairing_decides": kind == FILLS,
        "says": says,
    })


def sheet_from_mapping(text: str, columns: Mapping[str, str], variants_tried: int,
                       provenance: str = LIVE, market: str = "cme_futures",
                       commission: Optional[float] = None,
                       report_number: str = "PREVIEW",
                       issued: Optional[dt.date] = None,
                       spread_bps: Optional[float] = None,
                       spread_cents: Optional[float] = None,
                       spread_price: Optional[float] = None,
                       date_order=None, number_format=None) -> str:
    """The file, under the names the submitter confirmed. JSON out.

    `columns` is our name -> the file's header, as the page showed it and the
    submitter accepted it, in full. It goes through `mapping.told`, which is
    the same gate the model's answer went through: a header that is not a
    column of this file is refused rather than trusted, and a required column
    nobody pointed at is named rather than quietly filled in from our guess.
    """
    two = _refused_for_two_of_a_name(text)
    if two is not None:
        return two
    rows = cells_from_csv(text)
    if not rows:
        return json.dumps({"ok": False, "refused": ["There are no rows in this file."]})
    headers = list(headers_of(rows))
    try:
        # The page showed every column we need and what we thought each one
        # was, and the submitter sent the whole mapping back. So this is the
        # submitter naming them, not us guessing and them nodding -- including
        # the ones they took away, which is why the mapping is rebuilt from
        # what came back rather than patched over our own guess.
        agreed = told(dict(columns), headers)
        placed = apply(rows, agreed)
        # Which character is the decimal point, from the whole file, before a
        # single cell is turned into a number. `engine/numbers.py`.
        decimal, pointed, no_point = settled_separator(
            [one.get(name) for one in placed for name in NUMBERS],
            number_format)
        if no_point:
            return json.dumps({"ok": False, "refused": [no_point]})
        mapped = as_numbers(placed, decimal)
    except (Unmappable, NotConfirmed) as refused:
        return json.dumps({"ok": False, "refused": [str(refused)]})
    except (TypeError, ValueError) as refused:
        return json.dumps({"ok": False, "refused": [
            "A column we were told to read as a number does not hold one: "
            "{}".format(refused)]})
    try:
        measured = measure_rows(mapped, provenance, variants_tried, market,
                                commission, ROUND_TRIP, spread_bps,
                                spread_cents=spread_cents,
                                spread_price=spread_price,
                                date_order=date_order,
                                number_format=number_format,
                                also_say=(pointed,))
        return json.dumps({"ok": True,
                           "sheet": sheet_html(measured.sheet, report_number, issued)})
    except Unusable as refused:
        return json.dumps({"ok": False,
                           "refused": [str(problem) for problem in refused.problems]})


def sheet_from_fills(text: str, columns: Mapping[str, str], variants_tried: int,
                     provenance: str = LIVE, market: str = "cme_futures",
                     commission: Optional[float] = None,
                     report_number: str = "PREVIEW",
                     issued: Optional[dt.date] = None,
                     spread_bps: Optional[float] = None,
                     spread_cents: Optional[float] = None,
                     spread_price: Optional[float] = None,
                     date_order=None, number_format=None) -> str:
    """An export of single executions, paired into closed positions. JSON out.

    Three things go out beside the sheet, and none of them is optional:

    * that pairing was a DECISION and which rule was used,
    * whether the verdict changes under the other rule, which makes the record
      `pairing-sensitive` and not gradeable,
    * the share of opened volume that never closed, against the 10% the
      pre-registration set.

    A sheet from a fill export that did not say these would be a sheet with a
    choice of ours buried inside its numbers.
    """
    two = _refused_for_two_of_a_name(text)
    if two is not None:
        return two
    rows = cells_from_csv(text)
    if not rows:
        return json.dumps({"ok": False, "refused": ["There are no rows in this file."]})
    headers = list(headers_of(rows))
    try:
        agreed = told(dict(columns), headers, FILL_WANTED)
        placed = apply(rows, agreed)
        decimal, pointed, no_point = settled_separator(
            [one.get(name) for one in placed
             for name in ("price", "size", "commission")],
            number_format)
        if no_point:
            return json.dumps({"ok": False, "refused": [no_point]})
        mapped = as_numbers(placed, decimal)
    except (Unmappable, NotConfirmed) as refused:
        return json.dumps({"ok": False, "refused": [str(refused)]})
    except (TypeError, ValueError) as refused:
        return json.dumps({"ok": False, "refused": [
            "A column we were told to read as a number does not hold one: "
            "{}".format(refused)]})

    try:
        # `read_fills` RAISES what is wrong with a file and RETURNS what the
        # submitter should be told about one it could read. This line used to
        # treat the second as the first, so a file whose broker marked some
        # rows cancelled was refused -- with the note about them as the
        # refusal. Those notes reach the sheet through `as_record` below,
        # which reads the same fills again. Found in `p5k`, when the
        # date-order disclosure became the second thing to travel that way.
        fills, _ = read_fills(mapped, date_order=date_order,
                              number_format=number_format)
        _, left_open, opened = pair(fills, FIFO)
        measured = measure_rows(mapped, provenance, variants_tried,
                                market, commission, FILLS, spread_bps,
                                spread_cents=spread_cents,
                                spread_price=spread_price,
                                date_order=date_order,
                                number_format=number_format,
                                also_say=(pointed,))
        under_fifo, under_lifo = measured.sheet, measured.under_lifo
    except Unusable as refused:
        return json.dumps({"ok": False,
                           "refused": [str(problem) for problem in refused.problems]})

    share = open_share(left_open, opened)
    too_much = too_much_left_open(left_open, opened)
    return json.dumps({
        "ok": True,
        "sheet": sheet_html(under_fifo, report_number, issued),
        "rule": FIFO,
        "verdict": under_fifo.verdict,
        "verdict_under_lifo": under_lifo.verdict,
        "pairing_sensitive": "pairing" in under_fifo.sensitive,
        "left_open_share": share,
        "too_much_left_open": too_much,
        "most_left_open": MOST_LEFT_OPEN,
        "says": _about_pairing(share, too_much, under_fifo, under_lifo),
    })


def _about_pairing(share, too_much, under_fifo, under_lifo):
    """What the page has to say before it shows the sheet."""
    said = [("This file listed single fills, not closed positions. Pairing them "
             "up is a decision and not a reading of the file: first in, first "
             "out was used, and last in, first out would give different numbers "
             "for the same trades.")]
    if under_fifo.verdict != under_lifo.verdict:
        said.append("Under the other rule the verdict is different, so this "
                    "record is pairing-sensitive and the sheet is not gradeable.")
    else:
        said.append("The verdict is the same under both rules.")
    said.append("{:.1%} of the volume that was opened never closed in this file."
                .format(share)
                + (" That is more than the {:.0%} this report will grade, so the "
                   "sheet is provisional.".format(MOST_LEFT_OPEN)
                   if too_much else ""))
    return said


__all__ = ["PRIVACY", "WHAT_THIS_IS", "measure_rows", "Measured", "sheet_from_fills",
           "sheet_from_csv", "sheet_or_refusal", "sheet_from_mapping", "look_at_csv",
           "rows_from_csv", "cells_from_csv", "as_numbers", "MARKETS",
           "LIVE", "BACKTEST", "EXAMPLE"]
