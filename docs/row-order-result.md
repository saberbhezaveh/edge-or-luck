# Reversing the row order on twenty-five real records

Task `p5o`, 14 November 2026. The measurement
`docs/preregistration-row-order.md` fixed in advance, and its answer.

## What was run

The twenty-five real records frozen by `prb` — public Hyperliquid addresses,
real fills, real money — have millisecond stamps. Each one was handed to the
seam **with its clock taken off**: the stamps reduced to a date, which is what
a transactions export gives. The seam then did what it does to any such file:
paired the fills in the order of the rows, paired them again with each date's
run reversed, and compared the verdicts.

    python analysis/row_order_check.py

**The cost model is not the one these records are in.** A crypto perpetual
cannot be priced without its funding ledger and a fill file has no place for
one, so under their own market every line comes back NOT RUN and no clustered t
is computed at all — which would measure nothing about row order. The model
used is the one that can price from the file alone, with the spread set to
zero: the same input `analysis/real_record/study.py` used, and the same
direction of error, which flatters the record. **Nothing here is a verdict
about these records**, and none is reported. The quantity measured is how far
the pairing moves the clustered t.

## The answer

| | |
| --- | --- |
| records read | 25 |
| verdicts that moved under the reversal | **1 (4%)** |
| the pre-registered bar | no more than 20% |
| verdict | **the approach stands** |

The one that moved is the interesting one: it came out **PROVEN** in the order
of its rows and did not when they were reversed. The falsification clause
refused it a grade. That is the clause doing the job it was written for, on the
first set of records it was ever run against.

## And the number the verdict cannot show

| | share of bar |
| --- | --- |
| median move | **27.5%** |
| worst move | **1141%** |

On twenty-four records where it could be measured both ways, the clustered t as
a share of its bar moved by about a quarter in the middle record and by more than
tenfold at worst — 0.019 against 0.181 on one, 0.103 against 1.278 on another.

Both facts are true at once because most of these records are nowhere near
their bar: a statistic can swing by a factor of ten and still land on the same
side of a line it is far from. It also means the 4% above is a weak test on
this particular set, and the honest reading is not "row order barely matters"
but **"row order matters enormously, and on these records the verdict was too
far from its bar to show it"**.

Which is why Amendment 1 to the pre-registration puts both numbers on the
sheet, and why the flag is load-bearing rather than decorative: the record
whose t is near its bar is the one whose verdict moves, and that record is
refused a grade.

## What this does not establish

* These are crypto perpetual records with thousands of same-day fills. A
  submitter's stock export with four trades a week has far fewer same-day
  fills to reorder, so the drift measured here is an upper bound for the kind
  of record the product is for, not a typical figure.
* The clock was removed by us. A file that never had one may differ in ways
  this cannot see — above all in whether the broker's row order means anything
  at all, which is the assumption the whole arrangement discloses and cannot
  check.
* One in five was a judgement, not a measurement, and it stays PROVISIONAL.
  Had the answer been 19%, this document would have said the approach stands,
  and it would have been a worse product.
