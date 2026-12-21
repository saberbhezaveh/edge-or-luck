# Pre-registration: the whole of Hyperliquid, month by month

**Written before any line of the code it describes, and before one record of
this data was inspected.** Task `pbulk`. 19 December 2026.

What was looked at before writing it, and nothing else: that the file for one
day exists and is about 359 MB; its column names and types; for that one day
(17 December 2026), how many fills, wallets and coins it holds, and how many
fills the busiest wallets have; and how many bytes each column takes. No
verdict was computed on anything.

## Why this exists

The weekly directory looks at 25 wallets a week, taken from ten minutes of one
market. That answers "of these records, how many pass", and it cannot answer
the two questions people actually ask:

1. Of **all** the wallets that traded in a month, what share pass?
2. Does passing **last** month predict passing **this** month? That is the
   question "skill or luck" is really about, because luck does not repeat and
   skill, if it exists, should.

## What is asked

> **Q1.** Of the wallets that traded Hyperliquid's own perpetual markets in a
> calendar month and could be read end to end, how many did not pass the
> inspection at zero spread, and how many did?
>
> **Q2.** Among wallets read end to end in two consecutive months, is the share
> that passes in the second month higher for those who passed in the first than
> for those who did not?

Neither question is about any person. Both are counts.

## The data, fixed now

* **Source.** Hydromancer's "Reservoir" archive of Hyperliquid fills
  (`s3://hydromancer-reservoir/by_dex/hyperliquid/fills/perp/all/date=YYYY-MM-DD/fills.parquet`,
  region ap-northeast-1, one file per UTC day, licence CC BY 4.0, requester
  pays). It is a mirror of Hyperliquid's public node output, not Hyperliquid
  itself. Every post and article that uses it says so and credits it.
* **Columns read:** `address`, `coin`, `price`, `size`, `side`, `timestamp`,
  `direction`, `fee`, `is_liquidation`. Nothing else is downloaded.
* **Periods.** Calendar months in UTC, complete months only. The archive starts
  on 28 July 2025, so July 2025 is skipped and the first month is August 2025.
* **A second source is added only by a new document.** If this archive goes
  away, the official `hl-mainnet-node-data` bucket is the fallback, by a new
  document too.

## Who is counted

* **Readable.** A wallet with at least 50 fills in the month. It is the same
  floor the weekly directory uses (`FEWEST_FILLS`), kept rather than tuned. It
  is about size and never about profit; the number below the floor is reported.
* **Set aside for size.** A wallet with more than 100,000 fills in the month is
  set aside, usually a bot or a market maker, for size and never for result,
  and the number set aside is reported. This is the same line the Polymarket
  directory draws.
* **Everyone else is read.** No sampling, no leaderboard, no "top". The
  pipeline takes about a tenth of a second per record, so there is no reason to
  choose.
* **What the pipeline sees.** Perpetual fills only, as the weekly directory
  reads them: `direction` is mapped to the API's `dir` values, anything that is
  not a perpetual trade is counted under what it was and left out, and
  liquidations are kept. If the archive's `direction` values do not match the
  API's, the mapping is written as an amendment to this document **before** the
  first run, and the run that finds the mismatch publishes nothing.

## The assumptions that decide the answer

* **The spread is zero** and **one version was tried**, exactly as in
  `docs/preregistration-directory.md`: the most generous pricing and the most
  generous bar. "Pass" is the sheet's own verdict, unchanged.
* **Funding is not included.** This archive holds fills, not funding payments.
  The weekly directory adds funding; this one cannot. A wallet's funding can
  help or hurt it and the sign is unknown for any one wallet, so **neither count
  here is a firm bound**, unlike the weekly count of records that failed "even
  at zero spread". Every text says "without funding" next to the numbers, and
  the numbers are never put beside the weekly directory's as if they were the
  same measurement.
* **One month per record.** A record is one wallet in one calendar month. A
  month is shorter than the 180 days the weekly directory reads, so more
  records will stop at "too little data" than there. That is a property of the
  window and is reported as such: where each record stopped is shown beside the
  pass count, as always.

## What is reported for each month

All whole numbers or shares with their interval, and nothing finer: wallets
seen; below the 50-fill floor; set aside for size; readable; read end to end;
where the rest stopped; did not pass; passed. A share is given with its
Wilson 95% interval. Totals and medians of fills and round trips, as in the
weekly directory, and no minimum, maximum or spread.

A **reference** is printed beside the pass share: the coin-flip study found
that records made by pure chance pass between 0.7% and 5.6% of the time
depending on how the simulated trader behaves (1.6% for a fair coin). It is a
reference for what luck alone does, not a test of this population, whose
records are different in length and kind, and it is said so.

## The persistence test (Q2), fixed now

For each pair of consecutive months (M, M+1), take the wallets read end to end
in **both**. Split them by whether they passed in M. Report, with Wilson 95%
intervals:

* A: of those who passed in M, the share that pass in M+1;
* B: of those who did not pass in M, the share that pass in M+1.

The sentence that is published is chosen by this rule and by no judgement:

* fewer than 30 wallets in A: "too few passers to say";
* the lower end of A's interval is above the upper end of B's: "those who passed
  passed again more often than the rest";
* the upper end of A's interval is below the lower end of B's: "those who passed
  passed again less often than the rest";
* otherwise: "no difference that this sample can tell from chance".

The first release gives all pairs, and a pooled figure over **disjoint** pairs
only (August-September 2025, October-November, and so on) so that no wallet-month
is used twice. The same wallet can still appear in several disjoint pairs, so
the pooled interval is narrower than the truth and is said to be a floor on the
uncertainty. This is **survivorship by construction**: only wallets active in
both months are in the test, and the text says so.

No result of this test changes the rule that chooses it. If a different test
seems better after seeing the data, it is written as an amendment with its date
and the first one is still printed.

## Cadence

* **One backfill**, run by hand once, over every complete month from August 2025
  up to the last complete month before the run, published as **one article** and one set of posts: the whole history, with
  all months and all pairs.
* **Then monthly**, on the **first Saturday of each month at 14:00 UTC**, for the
  month that just ended and the pair it forms with the one before. A month's
  last file lands the next day (usually 10:00-12:00 UTC), so a run on the first
  Saturday always has it. The first scheduled run is Saturday 2 January 2027.
  A missed run is recorded as missed.
* The monthly run rereads the previous month rather than keeping anything from
  it. **No address is ever stored**; addresses exist in memory for the length of
  one run, like the weekly directory's.

## The line that is not crossed

Same as the directory, and stricter: no address appears anywhere; there is no
watch list, no pseudonym and no score for any wallet from this source, because
the population is everyone and singling out a record from it would be
singling out a person. A check refuses to save anything shaped like an address.
Raw files are never committed and are deleted when the run ends.

## Cost and credentials

* **Bytes.** The nine columns above are about 88 MB for the measured day, so
  about 2.7 GB a month, about 42 GB for the backfill and about 5-6 GB for a
  monthly run (two months are read). At AWS's published transfer price that is
  a few dollars once and well under two dollars a month; this is an estimate,
  not a bill. A run **refuses to start** if the files it would read exceed a
  budget: 70 GB for the backfill, 12 GB for a monthly run.
* **Credentials.** A read-only AWS user whose keys are stored as repository
  secrets (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`) by the owner. They are
  never printed, never written to a file and never seen by the assistant that
  wrote this.
* **The free account plan ends in six months** (June 2027). Past that point the
  scheduled runs need the paid plan; the run reports the error rather than
  failing quietly.

## A check on the source

Each run compares 20 wallets against Hyperliquid's own API: the 20 whose
SHA-256 of the address comes first in sorted order among wallets with at most
2,000 fills in the most recent complete UTC week the archive holds. For each,
the number of fills in that week is compared with the API's. The run records
"N of 20 matched" and nothing else about them. Fewer than 19 matching means the
status is **source disagrees**, nothing is posted, and the run is still
recorded. The check can only reach recent weeks, because the API serves only a
wallet's latest fills; it does not vouch for the older months.

## What is posted

The same machinery as the other sources: Bluesky, Mastodon, Dev.to, Telegram
and one article, every number the run's own count, built from the recorded
entry by a fixed template, no model writing anything while the pipeline runs,
source named in every text, caveat always: zero spread, without funding,
survivorship in the persistence test. Nobody is named. No text gives advice or
promises anything. Off until it is on: a dry run prints what would be sent. A
text that fails a sanity check is not sent. The backfill article is released
by the owner after reading it; the monthly runs are released by the same
repository variable switch as the others.

## What this does not say

That any wallet is skilled or unskilled; that a pass is a profit; that the
funding it leaves out is small; that a month is a long enough record to judge
anyone; or anything about wallets below 50 fills in a month, above 100,000, or
on Hyperliquid's builder-deployed markets, which the HIP-3 directory covers.

## Amendment (19 December 2026, before any run): what the code does that the text left open

Written after the code and before any run of it; it changes no number above.

* **The floor counts perpetual fills.** "At least 50 fills" and "more than
  100,000 fills" count the wallet's perpetual fills in the month (the
  directions the pipeline reads: Open Long, Open Short, Close Long, Close Short,
  Long > Short, Short > Long). Settlements and other non-trade lines are
  counted once, in total, as left out, and play no part in the floor.
* **The archive's labels match the venue's.** For 17 December 2026 the
  `direction` column holds the venue's own words (Open Long, Close Short,
  Short > Long, Settlement, ...) and `side` is `buy` or `sell`; the code turns
  `side` into the venue's `B` or `A` and passes `direction` through unchanged.
* **(Superseded by the next amendment.) The backfill is read in runs of five months that share their boundary
  month,** so that every consecutive pair is covered by exactly one run and each
  run holds only two months' verdicts in memory. That reads 19 months for 16:
  about 51 GB, inside the 60 GB budget. A month with any day missing from the
  archive is recorded as incomplete and counted in nothing.
* **A record is shown to the pipeline as the venue's own fill lines with an
  empty funding list.** Nothing is added to it and nothing is taken away.
* **The workflow records counts and posts nowhere.** The texts, the page and the
  posts for these counts are written after the first numbers exist, and the
  owner reads the backfill before anything is said.

## Amendment (19 December 2026, after a first test run was stopped, before any run completed)

The first version read the wallets one after another on one core. A test run of
two months, started at 08:45 UTC on 19 December, was after 3 hours 15 minutes
only three quarters through its first month, so a two-month job would have
needed about nine hours and the hosted runner stops a job at six. The test run
was cancelled. No count from it was seen and none was used.

Nothing about what is counted changes. What changes is how the work is
divided, and what that does to the numbers above:

* **Four worker processes** read the wallets of a month (one bucket each at a
  time). Each wallet is still judged alone, by the same code, so a month's
  counts are the same whatever the number of workers.
* **The backfill is read in runs of three months** that share their boundary
  month, not five, so a run holds two pairs and fits in the runner's time. That
  reads 23 months for 16, about 62 GB, so the budget for the backfill is **70
  GB** instead of 60. The budget for a monthly run is unchanged.

## Amendment, 19 December 2026 (before any result of the backfill was kept)

The first backfill, in runs of three months, started at 11:39 on 19 December and
ended at 17:30 the same day: four of its eight runs finished (after 2 h 50 min to
5 h 45 min) and four reached the six-hour limit of the hosted runner and were
cancelled. A cancelled run keeps nothing. The four that finished were not used
either: the backfill is one piece of work and is done again whole, so that all
of it was read the same way. No count from it was seen beyond this.

What changes is only how the work is divided:

* **The backfill is read in runs of two months**, one pair each, so there are
  fifteen runs and none holds more than one pair. That reads 30 months, about 81
  GB, so the budget for the backfill is **90 GB** instead of 70. The budget for a
  monthly run is unchanged.

Nothing about what is counted changes.


## Amendment, 21 December 2026 (the first backfill, before it was shown)

The backfill finished (15 runs of two months, every month from August 2025 to
November 2026, the source check agreeing 20 of 20). Before showing it, the same
months were compared across the runs that read them. October 2026 was read three
times (once by a monthly run on 19 December, once by one on 20 December, once
inside the backfill) and the number of wallet-months that passed was 3,160,
3,125 and 3,137 of about 72,000; the number of wallets and of wallet-months
read was identical every time. The difference is about 1% and the cause is not
established: the most likely one is that fills with the same millisecond are
read in no fixed order, which a trade-pairing step can be sensitive to. It is
**not** corrected here, and nothing about what is counted changes. It is
**disclosed wherever the numbers are shown**: a count of passes can move by
about 1% from one reading to another, and the comparison of passers with the
rest (about 12% against about 3%) is much larger than that.

The owner released the first edition on 21 December 2026 by committing
`data/directory/bulk/released.json`. Every edition from now on is shown with
two charts (the share that passed by month, and the repeat comparison with its
95% range) drawn from the counts by `analysis/directory/studycharts.py`.

## Amendment, 21 December 2026 (the monthly edition)

Each monthly run (the first Saturday, 14:00 UTC) now also says its month, with
nothing for the owner to do, on the four platforms and on the study page. What
is said is a fixed template filled with counts, as for the first edition:

- The edition is the **running result** through the newest month: the first
  backfill and every monthly file after it, put together by the same rule as the
  backfill (a month read twice keeps its later reading; the repeat test uses
  pairs of months that do not overlap; the source check must agree).
- It names the month that was added, its share that passed, and the share of the
  month before as read again; then the running total and the repeat comparison.
  The sentence about the 1% run-to-run variation is in every edition.
- It carries the same two charts, drawn from the counts.
- A month is said only if the monthly file's last month is after the backfill's
  and was counted. Nothing changes in what is counted or how a pass is decided.
- A backfill run says nothing. A dry run is what happens unless the repository
  variable `DIRECTORY_POST` is `live`.
