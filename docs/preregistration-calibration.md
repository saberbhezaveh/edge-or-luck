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

---

# Amendment 2: the separator, the frame and the position — still before any data

**2026-10-16, still before a single record was downloaded.** Three things came
out of writing the downloader and running the sheet on a made-up record. Each one
would have been decided by the data if it had been left until the data arrived.

## As registered, the verdict cannot vary on this venue — so the separator is fixed here

**A Polymarket record can never be PROVEN.** Every position is a purchase of a
token, so the G3 mirror has no short half to hold up and returns `not_run`; and
there are no stops, so C3 — whose bar is in R — returns `not_run`. A sheet with
any line not run is NOT PROVEN by construction (`engine/sheet.py`). This was
checked rather than reasoned: a synthetic record of 400 positions with a
clustered t of **5.93 against a bar of 1.96** came out `not_proven`, stage "a
line could not be read".

So the study as written would have given every wallet the same verdict, `ours`
would have been undefined, and LIFT would have measured nothing. That is the
failure the original document warned about — a machine that always says no —
arriving by a different road.

**The separator, fixed now:**

> A record is **PASSED** if every gate and check that *can run on this venue*
> passed. G3 and C3 are set aside **only** when they return `not_run`, and only
> because of the venue: G3 because one half of the book has too few trades, C3
> because there are no stops. **Any other line not run, or any line failed,
> is NOT PASSED.**

This is the sheet's own verdict with the two lines the venue makes impossible
removed — not a new rule, and not the luck floor alone. The number of wallets
for which each of the two lines was set aside is reported; it is expected to be
all of them, and if it is not, that is reported too. The choice was Claude Opus 5.5's,
delegated by Saber on 2026-10-16. It is recorded here so that nobody — including
us — can later say the separator was chosen after seeing which one won.

`pbz` (redesigning the betting sheet) stays last. This amendment does not
redesign the sheet; it says which of the sheet's existing lines this study reads.

## The September 2025 feed cannot be read, so the frame is read through the markets

Amendment 1 said to read the public trades feed over September 2025. **The
venue's bare feed holds only the current and the previous month**, and
`start`/`end` are ignored on it (`/v2/trades`, documentation read 2026-10-16).
A feed reaching back a year is not available, and reading today's feed instead
would be sampling today's traders.

What is available is the feed **per market**, which reaches back three years.
So the frame becomes:

1. **Eligible markets:** every market whose scheduled start is on or before
   2025-09-30 and whose scheduled end is on or after 2025-09-01, open or
   closed, that is not excluded by category (below).
2. **Wallets:** every `proxy_wallet` on a trade in an eligible market stamped
   between 2025-09-01 00:00:00 and 2025-09-30 23:59:59 UTC, **maker rows
   included** (`taker_only=false`) — a wallet that only ever rested orders is a
   trader too.

A wallet is still selected on having traded before the cut and on nothing that
happened afterwards. A market that ran past its scheduled end and traded in
September is missed by rule 1; that is a hole in the frame and is stated, not
patched.

## Two categories are out, in both windows

Polymarket charged crypto from 5 January 2026 and sports from 18 February 2026,
inside the after-window. The fee model refuses those trades — correctly: they
fall where the rates moved and we hold the moves from one source. Leaving them
in would drop the after-window trades of exactly those categories and keep their
before-window trades, which is a study of two different things on either side
of the cut.

**So a market is out of the study, in both windows, if any of its tag slugs is
`crypto`, `sports` or `esports`, or its `feeType` names crypto or sports.** Every
other market's trades were free for the whole of both windows — a fact about the
venue — and are priced as the category `other`, whose rate is irrelevant because
its first fee is 30 March 2026, after the after-window ends.

This is the meaning of "the categories this study will use" in Amendment 1,
which had not said which they were.

`engine/markets/prediction.py` was refusing every date after 5 January 2026 for
every category, because `covers()` answers for a date alone. It now prices a
trade inside that stretch when the trade's own category had not yet started
charging, and still refuses one whose category had. Tested both ways.

## What a position is

- Fills are the wallet's own trades, maker and taker, read from the venue.
- They are paired **per token, first in first out**, by `engine.pairing.pair` —
  the same code every fill export goes through.
- A token still held when its market resolved is closed by a fill **at the
  resolved price** (0, 1, or whatever the venue paid on a split resolution),
  stamped at the market's `closedTime`, or `umaEndDate` when that is missing. A
  market with neither is unresolved and its open lots stay open.
- **A sale with nothing to close** — tokens that came from a split, a merge, a
  conversion or a transfer rather than a purchase — is dropped and counted.
- **Every position in a market where the wallet split, merged or converted** is
  left out and counted, because the price paid for those tokens is not on any
  trade.
- **Before the cut:** positions that **closed** before 2025-10-01 00:00 UTC.
  **After the cut:** positions **opened** on or after it and **closed** by
  2026-03-29 23:59:59 UTC. A position open across the cut is in neither and is
  counted. Only eligible-market positions count, anywhere.

Under FIFO a fill sold in five pieces is five positions. The inclusion counts —
200 before, 100 after — are counts of these.

**A necessary condition is applied early to save downloading.** A wallet that
bought fewer than 200 distinct tokens before the cut cannot have 200 settled
positions before it under any pairing, so its later history is not fetched. It
is excluded under the first criterion, counted as such, and the sample is
exactly the one the full rule would have given.

## The arithmetic, fixed

- **Return per bet** is the engine's own `net_bps` (`engine.checks.to_frame`),
  equal weight per position, averaged per wallet; wallets are then weighted
  equally inside each group.
- **The naive split:** wallets sorted by in-sample mean `net_bps`, highest
  first, ties broken by address. The top `floor(n/2)` are the top half; the
  middle wallet of an odd count goes to the bottom.
- **An empty group:** if every wallet is PASSED or every wallet is NOT PASSED,
  `ours` is **0** — a constant verdict separates nothing — and LIFT is
  `−naive`.
- **The interval:** a cluster bootstrap over the UTC days the after-cut
  positions opened on (`docs/preregistration-day-boundary.md`), 2,000
  replicates, seed 20251001, 95% percentile interval. Groups are fixed by the
  before-cut data and are not resampled. A replicate in which a group has no
  wallet left uses the empty-group rule.
- **Pairing:** the verdict is the FIFO verdict. The LIFO verdict is computed
  for every wallet and the number whose verdict differs is reported. Nobody is
  excluded for it.

## The freeze

The raw responses are written as compressed JSON lines. A manifest gives the
SHA-256 of every file. **The manifest is committed before the study script reads
a single record**, and the script refuses to run unless the manifest is
committed and every hash still matches. The commit order is the evidence.

## Still one look

Nothing in this amendment has been run on data, so this is still the one
specification, and the ledger of looks at our own machine still stands at
nothing run, one registered.

---

# Amendment 3: how the market list is walked, and what a hole in it means — still before any data

Nothing in this amendment changes who is in the study, what is measured, or the
threshold. It writes down a collection mechanic that turned out to matter, and
one disclosure the mechanic makes necessary. No record has been read.

## The venue cannot serve the whole list in one walk

The market list for the frame is fetched from Gamma. Two facts about it,
measured, not assumed:

1. `/markets` refuses an `offset` past about 2,000 — "offset too large, use
   /markets/keyset for deeper pagination" — and the frame has far more markets
   than that. So the list is walked with `/markets/keyset`, handing back
   `next_cursor` as `after_cursor` verbatim, as the venue's own documentation
   instructs.
2. Walked that way, the venue answered **500 internal server error** to one
   particular cursor, eight times running, at the same point of the same walk on
   two separate runs, after 40,100 rows. It is not a rate limit — we were inside
   the published 300 requests per 10 seconds for `/markets`, and slowing down did
   not change it — and it is not ours to fix.

## So the list is walked in slices of the start-date axis

The axis from 1 January 2015 (before the venue existed) to 30 September 2025
23:59:59 is cut into calendar months. Each slice is walked on its own with
`start_date_min` and `start_date_max`, and the `end_date_min` frame filter is
carried on every request. Consecutive slices meet exactly, so no market in the
frame falls between two slices. Each page is written to disk before the next is
asked for, and each finished slice is recorded, so an interrupted run resumes
where it stopped rather than starting over.

A slice the venue will not serve is **halved, and halved again**, until it is
served or until it is one hour wide.

## A window that stays broken is a hole, and the manifest counts it

A one-hour window the venue still refuses is written down as a hole: which side
of the list, the window, and what the venue said. `docs/pbc-data-manifest.json`
carries every hole and their count, alongside the hashes.

This is a disclosure, not a remedy. A hole means some markets that belong in the
frame were never listed, so the wallets who traded only in those markets were
never sampled. **If the frozen manifest records any hole at all, the study's
report says so in the same breath as its number**, and the number is read as
coming from the frame the venue was willing to serve, not from the frame as
registered.

## Markets with no start date

A market the venue returns with no `startDate` matches no slice and is not
listed. The filter already in force before this amendment excluded those markets
too, so this is unchanged, and it is written here because it is now visible.

## Still one look

Nothing in this amendment has been run on data. The ledger of looks at our own
machine still stands at nothing run, one registered.
