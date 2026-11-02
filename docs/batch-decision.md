# Batch: one call, many records

Task `ppa`, 1 November 2026. The decisions, before the code.

A prop firm sees hundreds of applicants a year and every bad one costs real
money. One record at a time through a web form is not how that buyer works.
This is the first thing on the B2B path and `ppb` (a keyed API) and `ppc` (the
group report) are built on it.

## 1. The input is ONE table with a record-id column, not 500 files

Not a convenience. **A prop firm's applicants trade on the firm's own
platform**, so the firm already holds every applicant's fills in one database
under an account id. Asking it to split that into 500 broker exports and upload
them is asking it to undo its own data.

It also settles the column mapping (`p1f`) **once for the batch** instead of
500 times, and the mapping is the one step that needs a human to confirm it.

*What would change this:* a buyer whose applicants bring statements from their
own brokers, where one mapping cannot serve the batch. Then the unit is a group
per broker shape, not a file per applicant. That buyer has not appeared and the
shape above is not built to exclude them.

## 2. Rows are grouped by id BEFORE anything is read

Not an implementation note. For a fill-level table, pairing is what turns fills
into trades, and pairing across two applicants would close one person's buy
with another person's sell — inventing round trips that nobody made, in both
records at once. Grouping first is the only reason that cannot happen, and a
test asserts it on a table whose two applicants interleave.

## 3. The variant count is required, per record or per batch, and never
defaulted

The Šidák bar comes from the submitter's own count and never from our ledger.
In a batch the submitter is the firm, and the firm does not know what each
applicant tried. So: a column if the table has one, otherwise one count the
caller states for the whole batch — **and no default**, because the default
would be 1, which is the most generous bar there is. A number that flatters
every record in a batch of 500 is not a number to reach for silently.

`A2` already says, on every sheet, which count was used and that we cannot
check it. In a batch that sentence is carrying more weight than usual, so it
carries the number the caller gave.

## 4. Three outcomes per record, and one of them is ours

* **a sheet** — the record was read and measured;
* **refused** — the record could not be read, with the sentences a person can
  act on (no stop column, nothing closed, an instrument we have no rates for);
* **broke** — *we* failed on this record. Not phrased as the record's fault and
  not counted with the refusals. A bug of ours is not a message to a stranger
  (`p3e`), and in a batch it is worse: a crash blamed on an applicant is a
  verdict we never made.

**No record can stop the batch**, and no record's failure changes another
record's result.

## 5. What the batch deliberately does NOT do

**No ranking, no "best of", no statistic computed across records.** That is
`ppc`, and it carries a problem this task must not quietly pre-empt:

> A firm that screens 500 applicants and keeps the best has made a 500-trial
> search. Every per-record bar on those sheets was built for *the applicant's*
> search, not the firm's. A table of 500 verdicts with three PASSES at the top
> invites exactly the error this whole product exists to prevent.

The per-record verdicts are not wrong — a record either proved something or did
not, whoever else applied — but **the selection** needs its own bar, and the
group report is where that is answered. Written here so `ppc` cannot skip it.

## 6. Single-threaded, because it was measured

Per record, through the same seam every sheet is made by, on this machine:

| record | trades | seconds |
|---|---|---|
| real crypto record, smallest | 861 | 0.12 |
| a realistic evaluation account | 300 | 0.044 |
| real crypto record, largest | 21,000 | 2.09 |

Crypto runs the session-boundary clause, so each of those is three measurements
and not one; a futures record that supplies its own day is cheaper.

Extrapolating from those gave "500 evaluation accounts in about 22 seconds",
and then the batch was actually run rather than multiplied: **500 records of
300 trades each, 150,000 rows, 4.8 seconds.** The estimate was four times too
slow because every row above is a crypto record, and crypto pays for the
session-boundary clause that a futures record does not. The lesson is the
project's own: multiply a measurement by 500 and you have an assumption, not a
measurement.

500 of the heaviest records we have ever seen is still about 17 minutes, and
that one is extrapolated and labelled as such.

So: no concurrency, no streaming, no job queue. If a buyer ever needs 500 heavy
records interactively, that is a task of its own and these are the numbers that
would justify it.

## 7. Determinism

Same table in, same results out, and the order of the rows does not change any
record's verdict — only the order they are reported in, which follows first
appearance. Nothing is carried between records. Tested, because a batch that
quietly shares state between records would produce a different answer for the
same applicant depending on who applied before them.
