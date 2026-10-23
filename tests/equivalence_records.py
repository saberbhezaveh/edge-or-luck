"""Twenty-odd records whose sheets have to come out the same in both places.

`p4b` asks whether the browser's Python and this machine's Python agree digit
for digit. One record agreeing proves almost nothing: the question is about
float formatting and library edges, and those live in the awkward cases. So
these are chosen to land on different parts of the sheet -- a verdict that is
void, a line that cannot run, an error that does not exist, a number small
enough to round and large enough to lose a digit -- rather than to be twenty
plausible books.

Each entry is (csv text, variants tried, provenance). The test that uses them
asserts they really do produce different sheets, because twenty copies of one
record would pass quietly and mean nothing.
"""
from engine.record import BACKTEST, LIVE

HEAD = "symbol,entry_at,exit_at,direction,entry_price,exit_price,size,stop_price"
HEAD_PLAIN = "symbol,entry_at,exit_at,direction,entry_price,exit_price,size"
HEAD_PAID = HEAD + ",commission"


def _row(symbol, day, direction, entry, exit_price, size=1, stop=None,
         commission=None, hour=9, minute=35):
    cells = [symbol,
             "2025-06-{:02d} {:02d}:{:02d}".format(day, hour, minute),
             "2025-06-{:02d} {:02d}:{:02d}".format(day, hour + 1, minute),
             direction, "{!r}".format(entry), "{!r}".format(exit_price), str(size)]
    if stop is not None:
        cells.append("{!r}".format(stop))
    if commission is not None:
        cells.append("{!r}".format(commission))
    return ",".join(cells)


def _sheet(head, rows):
    return "\n".join([head] + rows) + "\n"


def _mixed(count, symbols=("ESZ5", "ESH6", "MESZ5"), stop=5307.25):
    rows = []
    for i in range(count):
        day = 2 + (i % 20)
        move = 6.0 if i % 3 else -5.0
        rows.append(_row(symbols[i % len(symbols)], day,
                         "long" if i % 3 else "short",
                         5312.25, 5312.25 + move + (i % 5) * 0.25, stop=stop))
    return _sheet(HEAD, rows)


def shapes():
    """name -> (csv, variants_tried, provenance, commission a side).

    The commission is the submitter's own number and the futures model will
    not invent one, so most of these carry a plausible 0.35 and two do not:
    one where the file supplies its own column, which must win, and one where
    nobody says anything, which has to come back with its cost lines
    unmeasured rather than with a cost somebody made up.
    """
    out = {}

    out["a book with stops and three names"] = (_mixed(24), 12, LIVE)
    out["the same book, one variant tried"] = (_mixed(24), 1, LIVE)
    out["the same book, a hundred variants tried"] = (_mixed(24), 100, LIVE)
    out["the same book, declared a backtest"] = (_mixed(24), 12, BACKTEST)

    out["no stop column at all"] = (_sheet(HEAD_PLAIN, [
        _row("ESZ5", 2 + i % 20, "long" if i % 3 else "short",
             5312.25, 5312.25 + (6.0 if i % 3 else -5.0) + (i % 5) * 0.25)
        for i in range(24)]), 12, LIVE)

    out["one name only"] = (_mixed(24, symbols=("ESZ5",)), 12, LIVE)

    out["one trade"] = (_sheet(HEAD, [_row("ESZ5", 2, "long", 5312.25, 5318.25,
                                           stop=5307.25)]), 1, LIVE)
    out["two trades"] = (_sheet(HEAD, [
        _row("ESZ5", 2, "long", 5312.25, 5318.25, stop=5307.25),
        _row("ESH6", 3, "short", 5312.25, 5306.25, stop=5317.25)]), 1, LIVE)

    # Each name on a day of its own is what makes the two-way error undefined:
    # the two groupings say the same thing and the subtraction leaves nothing.
    out["every name on its own day"] = (_sheet(HEAD, [
        _row(("ESZ5", "ESH6", "MESZ5", "NQZ5", "MNQZ5")[i % 5], 2 + i, "long",
             5312.25, 5312.25 + 6.0 + i * 0.25, stop=5307.25) for i in range(5)]), 4, LIVE)

    out["everything on one day"] = (_sheet(HEAD, [
        _row("ESZ5" if i % 2 else "ESH6", 5, "long" if i % 3 else "short",
             5312.25, 5312.25 + (6.0 if i % 3 else -5.0), hour=9 + (i % 6))
        for i in range(18)]), 6, LIVE)

    out["all of them winners"] = (_mixed(0) if False else _sheet(HEAD, [
        _row("ESZ5" if i % 2 else "ESH6", 2 + i % 20, "long", 5312.25,
             5312.25 + 4.0 + (i % 7) * 0.25, stop=5307.25) for i in range(20)]), 8, LIVE)
    out["all of them losers"] = (_sheet(HEAD, [
        _row("ESZ5" if i % 2 else "ESH6", 2 + i % 20, "long", 5312.25,
             5312.25 - 4.0 - (i % 7) * 0.25, stop=5307.25) for i in range(20)]), 8, LIVE)

    out["nothing moved at all"] = (_sheet(HEAD, [
        _row("ESZ5" if i % 2 else "ESH6", 2 + i % 20, "long", 5312.25, 5312.25,
             stop=5307.25) for i in range(16)]), 3, LIVE)

    out["long side only"] = (_sheet(HEAD, [
        _row("ESZ5" if i % 2 else "ESH6", 2 + i % 20, "long", 5312.25,
             5312.25 + (6.0 if i % 3 else -5.0), stop=5307.25) for i in range(20)]), 5, LIVE)
    # Deliberately not the mirror of the long book: a short book built by
    # negating a long one has the same gross on every trade and produces the
    # same sheet, which would make the pair one test wearing two names.
    out["short side only"] = (_sheet(HEAD, [
        _row("ESZ5" if i % 2 else "ESH6", 2 + i % 20, "short", 5312.25,
             5312.25 - (3.25 if i % 4 else -7.5), stop=5317.25) for i in range(20)]), 5, LIVE)

    # One name carrying the result is what C5 exists to catch, and the sheet
    # it produces is a different sheet.
    out["one name carrying almost all of it"] = (_sheet(HEAD, [
        _row("ESZ5" if i else "ESH6", 2 + i % 20, "long", 5312.25,
             5312.25 + (120.0 if i == 0 else 0.5), stop=5307.25)
        for i in range(20)]), 6, LIVE)

    # A stop at the entry price: the distance is zero, so R does not exist for
    # that trade and the sheet has to say so rather than divide by it.
    out["a stop sitting on the entry"] = (_sheet(HEAD, [
        _row("ESZ5" if i % 2 else "ESH6", 2 + i % 20, "long" if i % 3 else "short",
             5312.25, 5312.25 + (6.0 if i % 3 else -5.0), stop=5312.25)
        for i in range(20)]), 6, LIVE)

    # Outside the window the cost model has rates for: the gross is known and
    # the cost is not, which is what `priced` is for. Half the book, then all
    # of it. These are the records that used to raise instead (p3e).
    out["half of it older than the rates"] = (_sheet(HEAD, [
        _row("ESZ5" if i % 2 else "ESH6", 2 + i % 20, "long" if i % 3 else "short",
             5312.25, 5312.25 + (6.0 if i % 3 else -5.0), stop=5307.25)
        .replace("2025-06", "2023-06" if i % 2 else "2025-06")
        for i in range(20)]), 6, LIVE)
    out["nothing the model can price"] = (_sheet(HEAD, [
        _row("ESZ5", 2 + i % 20, "long" if i % 3 else "short", 5312.25,
             5312.25 + (6.0 if i % 3 else -5.0), stop=5307.25)
        .replace("2025-06", "2023-06") for i in range(20)]), 6, LIVE)

    out["commission out of the file"] = (_sheet(HEAD_PAID, [
        _row("ESZ5" if i % 2 else "ESH6", 2 + i % 20, "long" if i % 3 else "short",
             5312.25, 5312.25 + (6.0 if i % 3 else -5.0), stop=5307.25,
             commission=2.5 + i * 0.01) for i in range(20)]), 7, LIVE)

    out["sizes that are not one"] = (_sheet(HEAD, [
        _row("ESZ5" if i % 2 else "ESH6", 2 + i % 20, "long" if i % 3 else "short",
             5312.25, 5312.25 + (6.0 if i % 3 else -5.0), size=1 + i % 9,
             stop=5307.25) for i in range(20)]), 5, LIVE)

    # Float formatting, which is the whole reason this task exists. A price
    # that needs every digit, a stop a hair away, and a move of one tick.
    out["prices that need every digit"] = (_sheet(HEAD, [
        _row("MESZ5" if i % 2 else "MNQZ5", 2 + i % 20,
             "long" if i % 3 else "short",
             5312.333333333333 + i * 0.0000001,
             5312.333333333333 + i * 0.0000001 + (0.25 if i % 3 else -0.25),
             stop=5312.083333333333) for i in range(20)]), 9, LIVE)
    out["a stop one tick away"] = (_sheet(HEAD, [
        _row("ESZ5" if i % 2 else "ESH6", 2 + i % 20, "long" if i % 3 else "short",
             5312.25, 5312.25 + (6.0 if i % 3 else -5.0), stop=5312.0)
        for i in range(20)]), 5, LIVE)
    out["a very large book"] = (_mixed(200), 25, LIVE)

    paid = {name: (csv, variants, provenance, 0.35)
            for name, (csv, variants, provenance) in out.items()}
    paid["nobody said what they paid"] = (_mixed(24), 12, LIVE, None)
    return paid


#: Records that are not sheets: the report has no rates for what is in them, so
#: it refuses and says which row and which instrument. Kept beside the shapes
#: because the refusal has to be the same in the browser as it is here, and
#: because these are the records that found p3e.
REFUSED = {
    "an instrument the report has no rates for": _sheet(HEAD, [
        _row("CLZ5" if i % 4 == 0 else "ESZ5", 2 + i % 20, "long", 5312.25,
             5312.25 + 6.0, stop=5307.25) for i in range(8)]),
    "nothing in it that the report knows": _sheet(HEAD, [
        _row("CLZ5", 2 + i, "long", 70.25, 70.85, stop=69.75) for i in range(8)]),
    "two instruments it has never heard of": _sheet(HEAD, [
        _row("CLZ5" if i % 2 else "GCZ5", 2 + i, "long", 70.25, 70.85, stop=69.75)
        for i in range(8)]),
}


__all__ = ["shapes", "REFUSED"]
