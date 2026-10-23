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
from typing import Callable, Mapping, Optional, Tuple

from engine.checks import inspect
from engine.markets.futures import CMEFuturesCost, ONE_TICK
from engine.record import BACKTEST, LIVE, Unusable, read
from engine.render import sheet_html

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


MARKETS: Mapping[str, Callable[..., Tuple[object, Callable]]] = {
    "cme_futures": _market_futures,
}


def rows_from_csv(text: str):
    """CSV text to the mappings `engine.record.read` expects.

    A blank cell becomes an absent one rather than empty text, because a record
    with no stop column and a record with an empty stop column are the same
    record, and `read` says so much better than a float conversion would.
    """
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        kept = {}
        for name, value in row.items():
            if name is None or value is None or str(value).strip() == "":
                continue
            name, value = name.strip(), str(value).strip()
            kept[name] = float(value) if name in NUMBERS else value
        out.append(kept)
    return out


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
    if market not in MARKETS:
        raise ValueError("no cost model for {!r}; this page knows {}".format(
            market, ", ".join(sorted(MARKETS))))
    record = read(rows_from_csv(text), provenance=provenance,
                  variants_tried=int(variants_tried))
    model, extras_for = MARKETS[market](commission)
    return sheet_html(inspect(record, model, extras_for), report_number, issued)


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


__all__ = ["sheet_from_csv", "sheet_or_refusal", "rows_from_csv", "MARKETS",
           "LIVE", "BACKTEST"]
