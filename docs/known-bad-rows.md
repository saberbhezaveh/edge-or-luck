# Known bad rows in the live database

Task `p0c`. Decision: **document, do not delete.**

## decision #3 / prediction #3

- **Symbol:** AAPL. **Date:** 2026-09-26.
- **What is wrong:** recorded as a real, non-hypothetical LONG that the risk
  engine had in fact vetoed. The gate ran *after* the record was written. Fixed
  in `83a6a7d` (`refused_plan()` now turns a vetoed plan into a `NO_TRADE` that
  keeps its candidate direction and levels).
- **Why it stays:** `decisions` and `predictions` are append-only by design and
  enforced by a database trigger. Rewriting it would mean bypassing that
  trigger, which would damage a guarantee that is worth more than the row.
- **Rule:** exclude decision #3 from any analysis of what was actually traded.

## Why this is now low risk

The live trading research reached STOP at the end of phase 8 and the database is
retired. The bad row mattered only while future analyses of live results were
planned. None are. The row is kept as the record of the experiment, including
the mistake.
