# What the futures brokers actually export

Read 2026-10-13. Task `p2d`.

## The finding, which changed the task

**Of the common futures exports, only one gives closed positions. The rest give
single fills.** The task was written as "map three brokers' columns"; the
columns were the easy part. A fill is not a trade, and turning fills into closed
positions is a decision — first in first out, or last in — that changes the
per-trade numbers, which changes the clustered standard error, which changes the
verdict. So it is not a parsing detail; it needs its own pre-registration.

`engine/mapping.shape()` therefore names which kind of file arrived, and
`why_not_readable()` tells the submitter which report to export instead. Reading
a fill export is task **p2f** and is not done here.

## The header sets, verbatim

**NinjaTrader — Trade Performance export.** One row per closed position. The
only one of the four that the engine can read today.

    Trade number · Instrument · Account · Strategy · Market pos. · Qty ·
    Entry price · Exit price · Entry time · Exit time · Entry name · Exit name ·
    Profit · Cum. net profit · Commission · MAE · MFE · ETD · Bars

**Tradovate — Orders export.** One row per fill.

    Contract · B/S · Fill Time · Filled Qty · Avg Fill Price · Status

**Interactive Brokers — flex query, Trades section at the Executions level.**
One row per fill. The same section also offers a **Closed Lots** level, which
does carry an open and a close on one row, and that is the level to ask a
submitter for.

    ClientAccountID · Symbol · Trade Date · Trade Time · Quantity ·
    Trade Price · Buy/Sell · IB Commission · Open/Close Indicator

**TopstepX.** One row per fill.

    ContractName · Side · Size · ExecutePrice · FilledAt · PositionDisposition

## What this cost in code, and what it bought

Two changes, both small and both measured against the real headers rather than
invented ones:

**Header normalisation now splits camelCase.** `ContractName` and `ExecutePrice`
carry no space, hyphen or underscore at all; without the split they normalise to
a single word and match nothing. The futures and flex-query formats are full of
them.

**Fill-only header names are deliberately NOT in the lookup table.** `Fill Time`,
`Trade Price`, `ExecutePrice`, `FilledAt` and the rest live in `FILL_SIGNS`
instead. Mapping `Fill Time` to `entry_at` would be the worst available
outcome: a record of positions that were opened and never closed, measured as
though they had been. A test asserts that none of the four fill-level exports
places an entry or an exit column.

## The thing worth more than the task

**NinjaTrader's closed-position export has a `Commission` column** — the broker's
own charge, per trade, in the file. The futures cost model requires that figure
and today has to be told it (`extras["commission"]`), because no one can know a
stranger's broker rate.

So for an export of this kind, **the file is partly the statement**: the number
`p2b` wants to check against is sitting in the submitted data. That does not
replace a real daily statement — the export shows what the platform recorded,
not what cleared — but it is a far cheaper check than acquiring somebody's
statement, and it is the better route for `p2b`. Recorded as task **p2f**.

Sources: [Edgewonk's NinjaTrader 7 and 8 import
guide](https://edgewonk.zendesk.com/hc/en-us/articles/360018544140-NinjaTrader-7-and-8)
(NinjaTrader header list), [LuxAlgo trade-journal importer
documentation](https://github.com/LuxAlgo/trade-journal/blob/main/docs/importers.md)
(Tradovate, NinjaTrader executions, IBKR, TopstepX detection headers and row
granularity), [IBKR flex query Trades section
reference](https://ibkrguides.com/reportingreference/reportguide/tradesfq.htm)
(field names and the Executions / Closed Lots levels of detail),
[Journalit's Tradovate export guide](https://journalit.co/docs/broker-guides-tradovate)
(that the Performance export is not the one to import, and that its Orders
export may carry no commission).
