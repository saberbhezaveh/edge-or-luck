# Wider-universe feasibility: stage 1

**Decision date:** 2026-10-08  
**Purpose:** decide whether it is honest to investigate the one recorded reopening
condition: the market-neutral form of gap fade with many more names.

This is a sizing and data-availability note, not a return measurement. It does
not read sealed dates or held-out symbols, does not add a trial to the ledger,
does not alter the trading universe, and does not reopen G2.

## The smallest possible study

The existing market-neutral gap-fade result is not evidence. Its correlation is
only `-0.0148`, with a two-way t-statistic of `-0.79`, below the score expected
from an empty search. It is used here only to size the amount of data that
would be needed to settle an effect of that size.

| item | value | source |
|---|---:|---|
| current market-neutral correlation | 0.0148 | `docs/candidate-2-gap-fade.md` |
| correlation needed at the current bar | 0.0711 | same |
| current usable sessions | 1,063 | same |
| current measured symbols | 31 | `analysis/power.py` |
| most usable in-sample sessions | 2,608 | `config.toml` `[stopping]` |

Under the deliberately optimistic assumption that the standard error shrinks
with the square root of the number of symbol-sessions, and that the correlation
structure does not become worse in a larger universe:

```
total sample multiplier = (0.0711 / 0.0148)^2 = 23.079
time multiplier         = 2,608 / 1,063       =  2.453
name multiplier         = 23.079 / 2.453      =  9.407
minimum total series    = ceil(31 * 9.407)    =    292
```

So the smallest study would need **292 usable symbol histories through
2025-12-31**: the 31 already measured plus **261 more**. That is about 761,536
symbol-sessions at the maximum history. In practice the target should be at
least 300 eligible common stocks, because exclusions and incomplete histories
will occur.

This is a *lower bound*, not a promise. It assumes the old weak estimate is
real, the larger universe has the same clustering behaviour, costs do not rise,
and the future test adds no material extra claims. If any assumption fails,
the required universe is larger.

## What is feasible locally

Disk space is not the problem. The current 5-minute cache is 232 MiB for 47
files, while the machine has 334 GiB free. A 300-name cache with a longer
history is expected to fit comfortably. Download time and vendor rate limits
still need to be planned, but local storage does not block the work.

## The three gates before a return test

The project must pass all three gates below before downloading bars for an
expanded return measurement. Passing one does not excuse failing another.

### 1. A historically valid universe — currently blocked

The study needs a dated universe of at least 300 ordinary US stocks, including
names that later delisted, were acquired, or disappeared. Selecting today's
survivors and reading their old returns would make the test look cleaner than
the market really was.

The current vendor cannot provide this. `analysis/survivorship.py` and
`docs/survivorship.md` record that Alpaca does not provide a historical asset
list or bars addressable by the old ticker for delisted names. Therefore the
current data setup cannot support this study honestly.

**Gate:** obtain a data source with point-in-time US-stock membership and
five-minute bars for delisted as well as surviving names, ending no later than
2025-12-31. Do not substitute a present-day survivor list without explicitly
changing the question and documenting its bias.

### 2. Real trading cost — unmeasured for the proposed universe

The original gap-fade calculation paid 3.33 basis points for an order entered
at the open and exited later in the session. The existing thin-universe sample
already shows that even liquid single stocks often cost more than that. A wider
stock universe may therefore need more than 292 names even before any question
of whether an effect exists.

**Gate:** before reading returns, measure opening-entry and later-exit quotes
on a fixed, non-return-selected sample from the proposed universe. If its cost
is above 3.33 basis points, redo this sizing calculation with that measured
cost before allowing a return test. The old 292-name lower bound may not then
be used.

### 3. Safe operation at this size — currently blocked

`data/sectors.csv` is a checked-in map for the current small universe.
Unmapped symbols are deliberately refused by the risk engine. The repository
states that it must be replaced by an automatic, auditable mapping before the
universe reaches hundreds of names.

**Gate:** build a dated, automatic sector-classification source; preserve the
current rule that a missing classification refuses a trade. Do not solve this
by assigning an "unknown" sector.

## Stage-1 verdict

**No-go with the current data setup.** The arithmetic says what would be needed,
but the present vendor and sector map cannot deliver a valid 292+ name study.
The stopping decision remains in force.

The next action is not a new backtest. It is a short procurement check: find
whether a data source can meet Gate 1, then compare its coverage and cost with
the three gates above. No purchase, data download, change to the live universe,
or opening of the seal is authorised by this note.

## Procurement check, 2026-10-08

The required data exists. The question is whether buying it makes sense for a
project whose proposed effect is currently indistinguishable from noise.

| option | what it can provide | decision |
|---|---|---|
| QuantConnect + AlgoSeek | survivor-bias-free US SIP trades and quotes from 1998, minute resolution, historical delistings and symbol changes | technically suitable; too expensive to buy for this one unresolved idea |
| CRSP + NYSE Daily TAQ, commonly accessed through WRDS | permanent identifiers and delisting history from CRSP, plus consolidated trades and quotes; WRDS links the two from 2003 onward | strongest option if an existing university or employer subscription is available |
| Databento | a point-in-time security master includes listed and delisted securities; US-equities historical feeds are available | do not select yet: written confirmation is needed that its consolidated intraday coverage and identifiers meet the 2016--2025 requirement |
| Polygon | documentation exposes inactive tickers and a delisting date | not sufficient evidence of a dated, survivor-free universe with complete inactive-symbol intraday history |

### Cost check

QuantConnect publishes the following local-download price for its Quant
Researcher tier:

- US Equity Security Master: **$600** for the initial subscription.
- Full US-equity minute archive: **$11,760**.
- Total initial cost: **$12,360**. The full minute archive is listed as 500 GB,
  which also exceeds the currently free local disk space.

Buying only the required 300 names is not a cheap workaround. QuantConnect
lists minute data at $0.05 per ticker-day per data format. Ten years of both
trades and quotes for 300 names is roughly 300 x 2,608 x 2 x $0.05 = **$78,240**,
before the security master. The bulk archive is cheaper, but still a large
purchase for an experiment whose starting estimate is not evidence.

### Decision after the check

**Do not purchase data for this project now.** A $12,360+ experiment is not a
reasonable bet when the only motivating result has a t-statistic of 0.79 and
the larger universe might still fail its cost gate.

The one exception is existing access to **WRDS with both CRSP and Daily TAQ**.
If such access already exists, the next task is a small read-only coverage test:
confirm that 300 eligible common stocks can be linked to complete 2016--2025
intraday history. If it does not already exist, stop the wider-universe route
here and retain the project as research and paper-execution infrastructure.

### Official sources checked

- [QuantConnect US Equities / AlgoSeek](https://www.quantconnect.com/docs/v2/writing-algorithms/datasets/algoseek/us-equities)
- [QuantConnect US Equity Security Master](https://www.quantconnect.com/docs/v2/writing-algorithms/datasets/quantconnect/us-equity-security-master)
- [QuantConnect local-download price and sizes](https://www.quantconnect.com/docs/v2/lean-cli/datasets/quantconnect/us-equity)
- [CRSP US Stock Databases](https://www.crsp.org/research__trashed/crsp-us-stock-databases/)
- [NYSE Daily TAQ](https://www.nyse.com/publicdocs/nyse/data/Daily_TAQ_Fact_Sheet.pdf)
- [WRDS link between TAQ and CRSP](https://wrds-www.wharton.upenn.edu/pages/wrds-research/database-linking-matrix/linking-taq-with-crsp/)
- [Databento Security Master](https://databento.com/docs/schemas-and-data-formats/security-master)
