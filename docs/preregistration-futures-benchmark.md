# Pre-registration: what "better than doing nothing" means for futures

**Written before the code that uses it. Task `p2c`.** 2026-10-13.

## The problem

For US equities the bar is already fixed in `config.toml`: SPY held at this
account's own 3.9% exposure with the rest in T-bills, **+4.29% a year**. That
number cannot be carried over to a submitted futures record, for two reasons
and both of them matter.

**It is the S&P's return.** An ES trader's passive alternative is the S&P 500; an
NQ trader's is the Nasdaq-100, which is a different and historically higher
number. Scoring a Nasdaq record against an S&P bar sets the easy bar, in the
direction that passes records.

**It is scaled by OUR exposure cap.** One MES contract at 5,300 is about $26,500
of notional. Whether that is 3.9% of the submitter's account or 300% of it
depends on their equity, **and the file does not carry their equity.** Any
percentage-of-equity bar for a stranger's record is our invention dressed as
their situation. C3 already says "under our own position caps" on an equity
sheet; on a futures sheet, where notional routinely exceeds equity many times
over, that sentence would be a fiction rather than a caveat.

## The quantity

One number, the difference of two returns on the same notional:

- **`record`** — the record's net profit, after the measured cost model, divided
  by the notional it held, annualised over the record's own calendar window.
  Where size varies between trades, the notional is size-weighted.
- **`nothing`** — the total return of **one contract of the same instrument**,
  bought at the record's first entry and sold at its last exit, rolled at each
  expiry, divided by that same notional.

The quantity is **`record − nothing`**.

## The threshold

**Greater than zero.** The record must beat holding the same contract over the
same window. Not "beat it by a margin": the statistical bar is a separate
question and is G2's and C4's, not this one's.

## Why this rule and not an annual figure

- **The instrument chooses itself.** No index has to be picked, so an ES record
  is scored against the S&P and an NQ record against the Nasdaq-100 without
  anyone deciding which.
- **It needs no account equity**, which the file does not have.
- **It is "doing nothing" in the literal sense.** The submitter could have
  bought that contract on the first day and left it. The alternative is not a
  hypothetical portfolio; it is one order.

## The minimum window — PROVISIONAL

Over a short window the hold's own return is noise, and the comparison says
nothing about the record. A minimum is needed and **it has not been measured,
so it is not chosen here.** Until it is, the comparison runs at **60 sessions**
and the sheet says PROVISIONAL in those words.

The measurement owed, stated now so it cannot be redefined later: for each
contract in the model's table, the distribution of one-contract hold returns
over windows of length N; the minimum N is the smallest where the spread of
that distribution is below the typical record's own standard error. Below the
minimum the check is **NOT_RUN**, which is a named gap and not a pass.

## The falsification clause

The clause is about this decision, not about any one record.

**When C3 is implemented for futures, both bars are computed on the research's
own equity panel — the `config.toml` figure and this hold-the-instrument rule —
and the verdicts are compared across the seven measured forms of phase 8. If
this rule passes a form the existing bar failed, it is the easier bar and the
decision is withdrawn.**

The rule is market-agnostic, so testing it where there is five years of data is
legitimate and costs nothing. A bar that is easier than the one it replaces is
how an economic gate quietly stops being a gate.

## What this does not do

- **It ignores that the record carried less risk than the hold.** A day trader
  who is flat overnight is not running the same exposure as someone long one
  contract for a year, and being beaten by the hold does not make the method
  worthless. The sheet's question is the narrow one — "better than doing
  nothing" — and this answers only that.
- **It needs a price series for the contract over the record's window.** That is
  a data dependency the product must satisfy, and it is recorded here because
  it is the first place the engine will need market data it was not given by
  the submitter.
- **It says nothing about tax, margin interest, or the cash earned on unused
  margin.** All three favour the hold, so leaving them out can only make the
  bar easier, which is the direction that passes records — and is therefore a
  known weakness of this rule rather than a safe simplification.
