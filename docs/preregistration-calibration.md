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

---

# Amendment 1: the venue, the cut and how records are sampled

**2026-10-16, still before a single record was downloaded.** Nothing in the
study above has been run. This amendment exists because writing
`engine/markets/prediction.py` turned up two things the original document left
open, and leaving them open until after the data arrived would have put the
choice exactly where it must not be.

## The cut is 1 October 2025, and the reason is that the cost is then exactly zero

Polymarket charged **no trading fee at all** until 5 January 2026, and none on
the categories this study will use until 30 March 2026
(`docs/cost-model-prediction-markets.md`). A record's executed prices already
contain whatever spread the trader crossed, because they are the prices that
actually filled. **So in that era the total cost of a Polymarket trade is the
fill price and nothing else — not an estimate, not a model, zero.**

- **Before the cut:** everything up to 2025-10-01.
- **After the cut:** 2025-10-01 to 2026-03-29, the last day before fees reached
  the remaining categories.

Both windows sit inside the fee-free era, so **the cost model cannot be the
thing that is wrong with this study.** That is worth more here than a longer
window would be: the whole point is to test the verdict, and a verdict resting
on a cost estimate would be testing two things at once.

The window this gives up is the rest of 2026, which the fee model refuses
because the published rates changed twice in it and we can date those changes
from one source only. That refusal is the engine's, not this study's, and it is
the right one.

**What this costs the study, said plainly:** the verdict being tested is the one
our sheet issues when the cost is zero. It is not the verdict today's sheet
issues on today's trades, where a 0.04 taker rate applies. A calibration
measured in a fee-free era transfers to a fee-charging one only as far as the
cost model is right, and that limit belongs in `pbd` rather than being waved at
here.

## Records are sampled from who was trading BEFORE the cut, never from a leaderboard

The original document said records come from Polymarket first and did not say
which ones. **Taking them from today's leaderboard would be a study of today's
winners**, selected on exactly the outcome the study claims to predict. It would
produce a flattering number and the number would mean nothing.

So the sampling rule, fixed now:

1. Read the **public trades feed** over a fixed window ending at the cut —
   2025-09-01 to 2025-09-30 — and collect every distinct wallet that appears.
2. Keep those with at least **200 settled positions before the cut** and at
   least **100 after** it, the inclusion rule already registered.
3. **Every wallet that passes is in the study.** None is dropped for any
   reason discovered later, and the count of wallets collected, the count that
   passed and the count that failed each criterion are all reported.

A wallet is therefore selected on **having been active before the cut**, which
is known at the cut, and on nothing that happened afterwards.

## What is still a known bias, and is reported rather than solved

Everyone in this sample is a Polymarket trader who traded in September 2025.
They are not the people who would pay for a sheet, and a wallet that traded then
and vanished is in the sample only if it kept trading afterwards — the
inclusion rule needs 100 positions after the cut, which quietly selects for
survival. **That is a real bias in the generous direction and it cannot be
removed without abandoning the out-of-sample measurement.** It is reported with
the result, in a sentence, every time the result is quoted.
