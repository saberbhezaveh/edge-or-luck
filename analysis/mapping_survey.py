"""What the column lookup does with real exports, measured before anything is changed.

Task `p5j`, the half of `p5i` that must not wait for a stranger. The example
record on the page (`p5h`) proves the PATH works; it cannot prove the mapping
works, because we wrote the example's headers ourselves and of course we
recognise them. The hardest step in the product is the one nobody has tested: a
file we have never seen, with a broker's own column names.

EVERY HEADER SET HERE IS SOURCED. The source is on the set, as a URL, and a set
with no source does not go in -- a plausible-looking header we invented would
make this survey say the opposite of what it is for. Where the source is a
broker's own documentation that is said; where it is somebody else's parser of
that broker's file, that is said too, because the two are not the same level of
evidence.

Nothing here is a fix. It is the measurement that a fix has to be argued from.

    python analysis/mapping_survey.py
"""
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple, Tuple

# Run as a script from anywhere, the way every other script in `analysis/`
# does. It was not, at first, and the command handed over did not work.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from engine.mapping import (COLUMNS, FILL_NEEDED, _flat, fills_missing,   # noqa: E402
                            obvious, obvious_fills, shape)

DOCUMENTED = "the broker's own documentation"
PARSER = "an open-source importer of that broker's file"


class Export(NamedTuple):
    who: str
    what: str
    headers: Tuple[str, ...]
    source: str
    kind: str
    #: What the source says each of our columns is, where it says anything at
    #: all. Written down so the lookup can be WRONG and not merely incomplete:
    #: a mapping that finds a header for every column and points one of them at
    #: the wrong column is worse than a refusal.
    truth: dict


#: Interactive Brokers, Activity Flex Query, Trades section. The field list is
#: long because a flex query is configurable; a submitter's file holds the
#: fields they ticked. This is the full documented set.
IBKR_FLEX = Export(
    who="Interactive Brokers",
    what="Activity Flex Query, Trades section",
    source="https://www.ibkrguides.com/reportingreference/reportguide/tradesfq.htm",
    kind=DOCUMENTED,
    headers=("Account ID", "Account Alias", "Model", "Currency", "Asset Class",
             "FX Rate to Base", "Symbol", "Description", "Conid",
             "ListingExchange", "UnderlyingConID", "Security ID",
             "Security ID Type", "CUSIP", "ISIN", "FIGI",
             "UnderlyingListingExchange", "Underlying Conid",
             "Underlying Symbol", "Issuer", "Trade ID", "Report Date",
             "Trade Date", "Trade Time", "Settle Date Target",
             "Transaction Type", "Exchange", "Quantity", "Trade Price",
             "Multiplier", "Trade Money", "Proceeds", "Taxes", "IB Commission",
             "IB Commission Currency", "Close Price", "Open/Close Indicator",
             "Notes/Codes", "Cost Basis", "Realized PNL", "MTM PNL", "Strike",
             "Expiry", "Put/Call", "Principal Adjustment Factor", "Buy/Sell",
             "IB Order ID", "IB Execution ID", "Brokerage Order ID",
             "Order Reference", "Volatility Order Link",
             "Order Placement Time", "Clearing Firm ID", "Exchange Order ID",
             "External Execution ID", "Order Time", "Open Date Time",
             "Original Trade Price", "Original Trade Date", "Original Trade ID",
             "Original Order ID", "Level of Detail", "Change in Price",
             "Change in Quantity", "Net Cash", "Order Type", "Trader ID",
             "Is API Order", "Commodity", "Delivery", "Weight", "Fineness",
             "Serial Number"),
    truth={"symbol": "Symbol", "date": "Trade Date", "time": "Trade Time",
           "side": "Buy/Sell", "size": "Quantity", "price": "Trade Price",
           "commission": "IB Commission"},
)

#: The same broker's trade confirmations, which is the file a retail account
#: downloads. One combined stamp, and the direction is in a column called Type.
IBKR_CONFIRM = Export(
    who="Interactive Brokers",
    what="Trades Confirmation Report",
    source="https://www.ibkrguides.com/reportingreference/reportguide/tradestradeconfirm.htm",
    kind=DOCUMENTED,
    headers=("Acct ID", "Symbol", "Trade Date/Time", "Settle Date", "Exchange",
             "Type", "Quantity", "Price", "Proceeds", "Comm", "Fee",
             "Order Type", "Code"),
    truth={"symbol": "Symbol", "at": "Trade Date/Time", "side": "Type",
           "size": "Quantity", "price": "Price", "commission": "Comm"},
)

#: MetaTrader 4's own closed-trades report. TWO columns called Price and the
#: stop written as S/L. MetaTrader is the platform most retail traders outside
#: the United States have ever used, so this is not an edge case.
MT4_REPORT = Export(
    who="MetaTrader 4",
    what="statement, closed trades",
    source="https://www.metatrader4.com/en/trading-platform/help/overview/terminal/terminal_account_history",
    kind=DOCUMENTED,
    headers=("Ticket", "Open Time", "Type", "Size", "Item", "Price", "S/L",
             "T/P", "Close Time", "Price", "Commission", "Taxes", "Swap",
             "Profit"),
    truth={"symbol": "Item", "entry_at": "Open Time", "exit_at": "Close Time",
           "direction": "Type", "size": "Size", "entry_price": "Price",
           "exit_price": "Price", "stop_price": "S/L",
           "commission": "Commission"},
)

#: The same platform's Account History tab, copied out. Three repeated names.
MT4_TAB = Export(
    who="MetaTrader 4",
    what="Account History tab",
    source="https://www.metatrader4.com/en/trading-platform/help/overview/terminal/terminal_account_history",
    kind=DOCUMENTED,
    headers=("Order", "Time", "Type", "Size", "Symbol", "Price", "S/L", "T/P",
             "Time", "Price", "Commission", "Taxes", "Swap", "Profit",
             "Comments"),
    truth={"symbol": "Symbol", "entry_at": "Time", "exit_at": "Time",
           "direction": "Type", "size": "Size", "entry_price": "Price",
           "exit_price": "Price", "stop_price": "S/L",
           "commission": "Commission"},
)

#: Charles Schwab's Transactions export -- the US stock file, which is the
#: market the page now offers first. Sourced from a parser rather than from
#: Schwab, who do not publish the column names; the header line is a literal
#: string in that parser.
SCHWAB = Export(
    who="Charles Schwab",
    what="Transactions export",
    source=("https://github.com/redstreet/beancount_reds_importers/blob/main/"
            "beancount_reds_importers/importers/schwab/schwab_csv_brokerage.py"),
    kind=PARSER,
    headers=("Date", "Action", "Symbol", "Description", "Quantity", "Price",
             "Fees & Comm", "Amount"),
    truth={"symbol": "Symbol", "date": "Date", "side": "Action",
           "size": "Quantity", "price": "Price", "commission": "Fees & Comm"},
)

def renamed_once(headers, name, becomes):
    """The LAST column of a repeated name renamed -- found, never numbered.

    Which occurrence is the exit is the one thing we refuse to guess inside the
    product; here the source documents it (MetaTrader writes the opening price
    first), and this says so by position without writing a position down.
    """
    out, last = list(headers), None
    for where, header in enumerate(out):
        if header == name:
            last = where
    if last is not None:
        out[last] = becomes
    return tuple(out)


#: NOT a sixth export: the MetaTrader statement above with the one rename the
#: refusal asks its submitter for. It is here to answer the question a refusal
#: has to answer -- is doing what we ask actually enough? -- and it is marked
#: as derived so that nobody counts it as a file somebody has.
MT4_RENAMED = MT4_REPORT._replace(
    what="statement, closed trades, with the second Price renamed as the "
         "refusal asks",
    kind="the documented set above, with one column renamed",
    headers=renamed_once(MT4_REPORT.headers, "Price", "Close Price"),
    truth=dict(MT4_REPORT.truth, exit_price="Close Price"),
)

SURVEYED = (IBKR_FLEX, IBKR_CONFIRM, MT4_REPORT, MT4_TAB, SCHWAB)
AFTER_A_RENAME = (MT4_RENAMED,)


def repeated(export: Export) -> Tuple[str, ...]:
    """Header names the file uses more than once, after normalisation.

    Not a curiosity. `csv.DictReader` keeps the LAST column of a repeated name,
    so a file with two columns called Price hands every row the closing price
    under that name -- and a mapping that pointed our entry price at it would
    be reading the exit and calling it the entry.
    """
    counted = Counter(_flat(header) for header in export.headers)
    return tuple(sorted(name for name, many in counted.items() if many > 1))


def looked_at(export: Export) -> dict:
    """What the committed lookup makes of this file, with no model involved."""
    kind = shape(export.headers)
    if kind == "fills":
        guess = obvious_fills(export.headers)
        missing = fills_missing(guess)
        wanted = FILL_NEEDED
    else:
        guess = obvious(export.headers)
        missing = guess.missing
        wanted = COLUMNS
    wrong = {ours: (guess.columns[ours], export.truth[ours])
             for ours in guess.columns
             if ours in export.truth and guess.columns[ours] != export.truth[ours]}
    return {"shape": kind, "columns": dict(guess.columns), "missing": missing,
            "wanted": wanted, "wrong": wrong, "repeated": repeated(export)}


def report() -> int:
    readable = 0
    for export in SURVEYED:
        answer = looked_at(export)
        print("\n{} -- {}".format(export.who, export.what))
        print("  source: {} ({})".format(export.source, export.kind))
        print("  shape read as: {}".format(answer["shape"]))
        if answer["repeated"]:
            print("  REFUSED BEFORE THE LOOKUP: one name used twice ({}) -- the "
                  "product asks for a rename rather than guessing which is which"
                  .format(", ".join(answer["repeated"])))
        for ours in answer["wanted"]:
            got = answer["columns"].get(ours)
            says = export.truth.get(ours)
            mark = "  " if got else "X "
            if got and says and got != says:
                mark = "! "
            print("    {}{:<12} -> {}".format(mark, ours, got if got else "(nothing)"))
        if answer["missing"]:
            print("  REFUSED, missing: {}".format(", ".join(answer["missing"])))
        else:
            readable += 1
            print("  READ without help")
        if answer["wrong"]:
            for ours, (got, says) in sorted(answer["wrong"].items()):
                print("  WRONG COLUMN: {} -> {!r}, and the source says {!r}"
                      .format(ours, got, says))
    print("\n{} of {} surveyed exports are read with no help and no model."
          .format(readable, len(SURVEYED)))
    print("\nAnd what the refusal asks for, done:")
    for export in AFTER_A_RENAME:
        answer = looked_at(export)
        print("\n{} -- {}".format(export.who, export.what))
        print("  ({})".format(export.kind))
        print("  shape read as: {}".format(answer["shape"]))
        for ours in answer["wanted"]:
            got = answer["columns"].get(ours)
            print("    {}{:<12} -> {}".format("  " if got else "X ", ours,
                                              got if got else "(nothing)"))
        print("  {}".format("REFUSED, missing: " + ", ".join(answer["missing"])
                            if answer["missing"] else "READ without help"))
    return 0


if __name__ == "__main__":
    raise SystemExit(report())
