# Pre-registration: does our verdict predict anything?

**Written before a single record was downloaded. Task `pbc`.**
2026-10-16.

This is the most important measurement in the project. Everything else checks
that the engine computes what it says it computes. **This one asks whether the
answer is any good** — and betting is the only arena where it can be asked,
because a bet settles in hours and a futures claim settles in years.

It is also the measurement most likely to flatter us if it is specified
afterwards, so it is specified here, in full, first.

## The question

A record is cut at a date. The sheet issues a verdict on the part before the
cut. Then the part after the cut is measured. **Does the verdict say anything
about what came after?**

## The quantity — and why the obvious one is wrong

The obvious headline is *"of the records we said NOT PASSED, how many went on to
lose?"* **That number is worthless on its own and it is not the quantity.** Most
bettors lose afterwards whatever we say, so a sheet that printed NOT PASSED on
every record would score beautifully on it. A statistic that rewards a machine
for always saying no is not a test of the machine.

The quantity is a **difference of differences**:

    ours    = mean out-of-sample return per bet of the records we PASSED
              minus the same for the records we did NOT PASS

    naive   = mean out-of-sample return per bet of the records in the top half
              by IN-SAMPLE return per bet
              minus the same for the bottom half

    LIFT    = ours - naive

`naive` is what anybody can do for nothing: rank by past results and take the
better half. It is also what every tipster platform in
`docs/betting-arena-survey.md` already publishes.

**One number: LIFT.**

## The threshold

**LIFT > 0.** Our verdict has to separate future results better than sorting on
past results does.

Not "better than zero", not "better than chance". Better than the free
alternative — because if it is not, then the luck floor, the variant count and
the two-way clustering add nothing a reader could not get from the ROI column,
and the honest thing to do is say so.

## The falsification clause

**If LIFT is not greater than zero, we publish that.** On the site, in the
critique report, and in this repository. The sentence that gets published is
written now, before the result, so it cannot be softened later:

> Measured against public betting records, our verdict did not separate future
> results better than ranking those records by their past results. The
> statistical content of the sheet did not earn its place on this evidence.

That is the clause. It is not "we would revisit the design" — it is a sentence
with a number in it that goes in front of customers.

## What makes the study inconclusive rather than negative

**The study reports its own confidence interval, clustered by date.** Tipsters
bet the same games on the same Sundays, so their out-of-sample results are
correlated and an unclustered error would be too small — the same mistake, in
the same direction, that this project's own `cluster_test` exists to prevent.

**If the interval for LIFT contains zero, the study is reported as
underpowered, not as a refutation and not as a confirmation.** A shortage of
data is a property of the sample, never evidence about the thing being
measured. That is this project's most expensive lesson and it applies to the
project's own machine as readily as to anybody's trading idea.

## The design, fixed now

**Inclusion.** A record is in the study if, at the cut date, it has at least
**200 settled bets before** and at least **100 settled bets after**. The 200 is
not ours: it is the rule of thumb Pikkit publishes to its own users for when a
bettor's record is worth reading. **The 100 is PROVISIONAL** — it was not
measured, and the measurement owed is the smallest after-count at which the
out-of-sample mean's own clustered error falls below the size of LIFT we would
care about.

**The cut.** One calendar date for every record, fixed before any record is
read, and far enough back that the after-period is already complete. No
per-record choice of cut: choosing the cut per record is how a study gets the
answer it wanted.

**The verdict.** Produced by `engine.checks.inspect` through
`engine/markets/betting.py` with the pre-registered proportional de-vig, from
the before-the-cut bets only. The variant count a record claims is taken as
given where the platform states it and otherwise set to 1 — the most generous
possible assumption, which makes our own bar as easy as it can be and therefore
makes a positive LIFT harder to obtain rather than easier.

**The measure after the cut.** Mean net return per bet, after our own cost
model, on the after-the-cut bets. Not the platform's reported ROI — that is
their arithmetic and usually before cost.

**The data is frozen before any verdict is issued.** The downloaded records are
written to a file, the file is hashed, and the hash is committed before
`inspect` is run on any of them. The commit order is the evidence that no record
was dropped after its verdict was seen.

**Sources of records, in the order they will be tried:** Polymarket, whose Data
API is public and needs no key, so neither the trader's permission nor their
cooperation is required and nothing can be quietly excluded; then the tipster
platforms that publish a timestamped pick list. A record is never obtained by
asking its owner, because a record obtained by asking is a record that was
offered.

## This study is a look, and it is counted

**One specification, run once.** If a second specification is run — a different
cut, a different inclusion rule, a different measure — it is a second claim
about our own machine and the bar rises accordingly, in a ledger of its own.

That ledger is kept separate from the 353 trials of the trading research, and
the reason is worth stating because it is exactly the accounting a hopeful
person would get wrong: those 353 were looks for a trading edge in one arena,
on market data. This is one look at a different question — whether our verdict
predicts — on different data. Charging it against the 353 would be theatre;
not counting it at all would be worse. It gets its own count, starting at one.

## What this study will not tell us

- **Nothing about the futures thresholds.** The noise structure and the size of
  a plausible edge are different in betting, so a calibrated verdict here does
  not transfer to a futures record. That limit is task `pbd` and it is
  written separately rather than hinted at here.
- **Nothing about causation.** If our verdict does separate future results, this
  says the verdict carries information, not that the checks inside it are each
  doing work. Which line is load-bearing is a different study and is not
  claimed by this one.
- **Nothing about the records we could not get.** Every public-record study is a
  study of the records somebody chose to make public. If Polymarket's public
  traders differ from the people who would pay for a sheet — and they almost
  certainly do — then LIFT measured there is about them.
