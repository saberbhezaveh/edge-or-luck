# Pre-registration: fills with a date and no time of day

Task `p5o`. Written 14 November 2026, **before any record was read this way**
and before any verdict under it was seen. The rule it fixes is the one
`docs/preregistration-fill-pairing.md` fixed for first-in-first-out, and for
the same reason: the decision moves every per-trade number, so it is written
down in advance and the alternative is measured rather than argued about.

## The problem, and how often it is the problem

A file of single fills has to be put in an order before it can be paired into
trades. A file with a timestamp supplies that order. **A file with only a date
does not**, and two fills on the same date cannot be ordered from the date
alone.

`p5k` wrote that down and refused such files. `p5n` then measured twenty-nine
real exports and found that of the four the reader got as far as naming, **all
four** were stopped by exactly this: Schwab and Interactive Brokers' flex
trades carry a date and no time; two others carry their time under a name we do
not know. The files people actually have are transaction statements — one row
per side, one date, no clock. So this is not an edge case to refuse; it is the
common case, and refusing it means the product cannot read the files that
exist.

## The decision

**Within each date, fills are paired in the order the file lists them.**

That is an assumption about the FILE — that a broker writes its rows in the
order the events were recorded — and not about the market. It is the only
ordering information such a file contains. Each fill keeps the position it had
in the file, and the order is stable: nothing is sorted, re-grouped or
reversed before pairing.

Every stamp on such a record is the date at midnight. A round trip opened and
closed on one date therefore has a hold time of zero, which is a consequence of
the file and is disclosed, not hidden.

## The falsification

A record read this way is **also read with the row order reversed inside each
date**, and both are inspected.

* If the two verdicts are the same, the sheet says so.
* **If they differ, the record is `row order`-sensitive and gets no grade** —
  the same treatment as `pairing`-sensitive (first-in-first-out against
  last-in-first-out) and `session boundary`-sensitive. A verdict that moves
  when we reverse an order the file never stated is our artefact, not a
  property of the record.

Reversing within the date is the right alternative and not merely a convenient
one: it is the strongest disagreement available from the same file, because any
other permutation lies between the two.

## Why the submitter is NOT asked

`p5k` asks the submitter which way round their dates are written, and `p5l`
asks which character is their decimal point. This is deliberately different.

A submitter knows how their own dates are written. **No submitter knows whether
their broker's export lists same-day fills in the order they happened.** Asking
them would get a yes that neither they nor we could check, and it would launder
our assumption through them. So the assumption is ours, it is stated on the
sheet, and it is tested by the reversal above.

## What the sheet says, always

Three sentences, on every record read this way:

1. that the file carried no time of day, so the order of same-day fills came
   from the order of the rows,
2. what the verdict was under the reversed order,
3. and, if those differ, that the record is `row order`-sensitive and no grade
   is issued.

## What would make this wrong, and the number that decides it

If verdicts move often under the reversal, then this reading is noise and
date-only files should be refused after all rather than graded.

**The criterion, fixed now:** take records that DO carry times, strip the time
of day from them, and inspect them both ways. If the verdict moves on more than
one in five of those records, this task's approach is abandoned and date-only
files go back to being refused — with `p5n`'s finding written next to the
refusal, so that nobody mistakes it for an oversight.

One in five is a judgement, not a measurement, and it is PROVISIONAL: it is
set here because a rule that cannot survive a reversal on a fifth of records is
not a rule anybody should be shown a verdict from. The measured share goes in
`docs/row-order-result.md` whatever it turns out to be.

## What this does not touch

* A file with real timestamps is unaffected: the order comes from the clock and
  no reversal is done.
* `pairing`-sensitivity (FIFO against LIFO) is unchanged and is tested as well.
  A record can be sensitive to both.
* Nothing here lets a record be graded that the clustering, the luck floor or
  the cost lines would have failed. It decides only whether the record is read
  at all, and whether the reading is admitted to be ours.

---

## Amendment 1 — 14 November 2026, written AFTER the result

`docs/row-order-result.md` reports the measurement this document fixed in
advance. The criterion was met: one record of twenty-five moved under the
reversal, against a bar of one in five, so the approach stands.

The same measurement found something the criterion does not cover. **The
verdict almost never moves and the clustered t moves enormously** — by about a
quarter in the middle record and by more than tenfold at worst. The two facts are
consistent: most of those records are nowhere near their bar, so a statistic
that swings by a factor of ten still lands on the same side of it. A record
whose t is NEAR its bar is a different matter, and that is exactly the record
the falsification clause catches — the one of the twenty-five that moved came
out PROVEN in the order of its rows and did not when they were reversed, and it
was refused a grade.

So one thing is added, and it is a disclosure rather than a threshold: **the
sheet states the clustered t as a share of its bar under both orders**, not
only whether the verdict held. A reader who is shown "the verdict is the same
both ways" and not shown 0.019 against 0.181 has been told something true and
left ignorant of the thing that matters about it. `engine/checks.py` has said
as much about its own two-ways clause since `p7b`: the interesting number is
usually not the flag but how far the record moved.

Nothing else changes. No threshold was moved, no verdict was re-decided, and
the criterion above is the one that was applied.
