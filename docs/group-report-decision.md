# The group report: why there is no top of the list

Task `ppc`, 2 November 2026. `docs/batch-decision.md` section 5 wrote
the problem down before `ppa` was built so this task could not skip it.

## 1. The problem, stated before the design

A firm screens 500 applicants and keeps the best three. **Every bar on those
500 sheets was built for the applicant's own search** — the Šidák bar comes
from the variant count *that applicant* reported, which answers "did this
person find something by looking many times?".

The firm's search is a second multiplicity that none of those sheets knows
about. Looking at 500 records and keeping the top of the list is 500 looks.
A table sorted by anything at all, with PASSes at the top, invites the reader
to treat the top as proven — which is the exact error this whole product
exists to prevent, committed by the product itself.

The per-record verdicts are not wrong. A record either proved something or did
not, whoever else applied. **It is the selection that needs its own bar.**

## 2. So the report is not a sorted list

There is no total order, because we cannot justify one. There are four groups,
and only the first is ordered:

1. **Cleared** — PROVEN with nothing withheld. Ordered by `measured_t / bar`,
   which is two measured numbers divided, and nothing else.
2. **No grade** — PROVEN but a grade is withheld: the verdict moved when we
   changed an assumption of ours, or too much of the record never closed.
   **Not ranked against the first group**, and each one carries the name of the
   reason.
3. **Stopped** — NOT PROVEN, grouped by *where* it stopped (`Sheet.stage`,
   read off the findings). **Deliberately not ranked.** An order over failures
   would be a ladder of goodness we have no basis for: "failed the luck floor"
   is not two places better than "failed the mirror".
4. **Void** — a backtest, or a record nobody could read.

A buyer who wants one number will not find one here. That is the product.

## 3. The selection bar, from machinery we already had

For the firm's own search, over `n` records looked at:

* `sidak_threshold(n)` — what one record has to clear so that `n` looks
  together keep the error rate. This is **the bar the top of the list has to
  beat**, and it is not the bar on any individual sheet.
* `expected_best_t(n)` — what the luckiest of `n` records would score **if
  nothing were there at all.** This is the number that kills naive reading of a
  top row.

Both are `analysis/robustness.py`, the research's own functions, called and not
reimplemented. So a record in group 1 gets two answers: *as one record* it
clears its own bar, and *as the best of n* it does or does not clear the
selection bar. Those can disagree, and when they do the report says so in both
directions rather than picking the kinder one.

**`n` counts every record in the call, including the ones nobody could read.**
A record the firm looked at and could not use was still a look. Counting it
makes `n` bigger and the bar higher, which is the only direction an error of
ours is allowed to move.

## 4. Ranked by verdict, which really is a different order

The criterion for this task was that the ranking differ from a ranking by
profit, and that the difference be explained. It was run on the 25 real records
and **the two orderings are not the same.**

**And that is as much as is published about them.** The correction of
2 November — `docs/real-record-result.md` — is exactly about this: saying
which real record sits where in an ordering is a verdict attached to a wallet
address, because anybody who replays the public window can work out which
address each position is. The pre-registration forbade that before the first
byte was fetched and it still does, so the demonstration below is on a batch
built for the purpose, and the real one is reported at the only resolution the
rule allows.

What is safe to publish from the real run, because it is a function of the
group's size and of nothing about any record:

* 25 records looked at, so the **selection bar is 3.08** and the **luckiest of
  25 with no edge at all would score 2.00.**
* The groups came out 0 cleared, 2 no-grade, 23 stopped — the counts already
  published.
* Of the two records a grade is withheld from, **one clears the selection bar
  and one does not**, which is the two-answers case firing on real data: a
  record can be worth reading on its own and still not have been shown to be
  the best of a group.

The synthetic demonstration, in `tests/test_engine_group.py`: a batch in which
the record with the largest net money fails lines that a smaller, quieter
record passes, so the money order puts first what the verdict groups put in
"stopped". That is the whole product in one row — the applicant with the
largest profit is not the applicant with the best evidence — and a report that
could not say so to a paying customer who would rather hear otherwise would be
worth nothing.

Each record's money comes off `C1`'s own measured numbers on its sheet
(`gross_total`, `cost_total`). Nothing new is computed to produce it — a second
arithmetic for money would be a second thing to keep right.

## 5. What the report refuses to do

* **No score and no band.** There are no grades: the bands have to be measured
  before they are declared and they have not been. `measured_t / bar` is a
  multiple, printed as a multiple.
* **No prediction.** `pbc` asked whether records we pass go on to do better
  than records we fail, on public records from a venue that settles in weeks,
  and came back UNDERPOWERED with a point estimate against us. A group report
  that implied the top of group 1 will perform would be claiming the one thing
  our only external check could not find.
* **No ordering of failures**, as above.
* **No identity it was not given.** The report carries the caller's own record
  ids and nothing else; it does not keep them, exactly as `ppb` keeps nothing.

## 6. And the disclosures travel, again

Same rule as `ppb` and for the same reason: everything that cannot be taken off
a rendered sheet is read from the sheet's own constants and carried in the
answer. A group report is the document a buyer actually reads, so it is the
worst possible place for the honest half to go missing.
