# What the calibration study says about other markets, and what it does not

Task `pbd`. Written 18 October 2026, after `pbc` reported and after
`docs/pbc-result.md`. It adds no measurement. It fixes, in writing, how far the
one calibration result is allowed to travel — because the pressure to let it
travel further will come later, from us.

## The one-sentence version

`pbc` measured one thing, on one venue, over one six-month window, and the
measurement came back too wide to read. **It establishes nothing about the
thresholds on any market, including the one it was run on.** Everything below
is detail about why, and about the part that is worse than it first looks.

## What `pbc` actually was

| | |
|---|---|
| Venue | Polymarket |
| Window judged on | up to 1 October 2025 |
| Window measured on | 1 October 2025 – 29 March 2026 |
| Records | 1,687 wallets (339 passed, 1,348 not passed) |
| Quantity | LIFT: our separation minus the separation from ranking on past result |
| Result | −2,190 bps, 95% interval [−5,102, +407], clustered by date |
| Reading | UNDERPOWERED |

## Why that venue, and why the reason does not generalise

Polymarket was not chosen because prediction markets matter most to the
product. It was chosen because it is the only venue we could find with all
three of:

1. **A public, per-account record.** Every trade is on a public chain, keyed to
   a wallet. We could take *every* account meeting a condition fixed in
   advance, which is what keeps the sample from being a selection.
2. **Fast resolution.** A position resolves in hours to weeks, so a six-month
   window after the cut holds hundreds of settled positions per account.
3. **A published, dateable cost.** `engine/markets/prediction.py` can price a
   trade from the venue's own fee schedule rather than from an assumption.

**Futures, equities, forex and spot crypto have none of the first and little of
the second.** There is no public per-account trade record for any of them. To
run this study on futures we would need records volunteered by the traders
themselves — which is the self-selected sample the design was built to avoid —
and we would then have to seal them, judge them, and wait years for enough
positions to settle after the cut, without looking.

So the honest statement is not "we have not calibrated the futures thresholds
yet". It is: **we do not have a way to calibrate them in any horizon we can
plan around.** Task `p3d` exists because of this sentence.

## What the result does *not* transfer

- **Not the thresholds.** The Šidák bar, the luck floor, the minimum trade
  count, and every C-line threshold remain exactly as unvalidated as they were
  before `pbc` ran — on futures, on equities, on forex, on crypto, and on
  Polymarket itself.
- **Not the negative point estimate.** That the cheap benchmark separated about
  twice as well on 1,687 wallets over 180 days is not evidence that it would on
  futures. It is barely evidence that it would on Polymarket again.
- **Not the comparison itself.** The benchmark — ranking by past result — is
  only available where records are long enough to rank. The question our
  customer brings is not "which of these thousand is best" but "does this one
  record, in front of me, establish anything". The benchmark has no answer to
  that question, which is a reason it is not a competitor, not a reason to
  dismiss what it beat.

## What *does* transfer

- **The machinery ran, at scale, on records nobody curated.** 147,590 accounts
  read, 148,322 files, 1,687 taken all the way to a verdict: the cost model's
  date windows, the position builder, two-way clustering, and the FIFO/LIFO
  sensitivity path all executed on real data. That is a software result, not a
  statistical one — it says the engine works, never that its thresholds are set
  right.
- **A structural lesson with teeth.** On a venue with no stops and no short
  side, C3 and G3 cannot run, so the sheet can never say PROVEN. It was set
  aside on all 1,687 wallets (C3) and 1,300 of them (G3). **Any market with
  that shape inherits it** — sports betting, long-only spot crypto, any record
  without stop prices. Amendment 2 to the calibration pre-registration is where
  this was first written down, and `pbz` is where it has to be answered.

  **CORRECTION, 1 November 2026 — half of this bullet is wrong, and the half
  that is wrong was our arithmetic, not the market's shape.** C3 never needed a
  stop: its bar is derived entirely in basis points of notional and the division
  by the average stop width was a unit conversion for a research figure quoted
  in R (`docs/economic-bar-without-r.md`). C3 now runs on a record with no
  stops, including a betting record, where it is measured against the stake.
  **So the conclusion survives on G3 alone:** a market with no short side still
  cannot hold the mirror up, so it still cannot say PROVEN — but "C3 cannot run"
  was never true of any market, and the sentence above should have read "G3
  cannot run, and C3 could not run because of a defect in us". The count
  *1,687 wallets set aside on C3* is a fact about the code of 18 October 2026
  and about nothing else.

  **And one consequence that must be written down rather than discovered
  later:** `pbc`'s separator was *every line runnable on this market passed*,
  and that set of lines was taken to exclude C3. Under today's code C3 is
  runnable there, so **`pbc`'s 339 / 1,348 split is not reproducible from the
  frozen bytes with the current engine**. The published result stands as it was
  computed; it is not re-run, because the one look it was allowed is spent. Any
  future re-reading of that data is a different study and needs its own
  pre-registration.
- **One measured number about this venue only:** the verdict flipped under LIFO
  for 105 of 1,687 records (6.2%). That is a fact about Polymarket records, and
  about nothing else.

## How much more data the question would have needed — PROVISIONAL

Derived from the published interval alone. **No record was re-read and the
study was not re-run**; this uses only the two numbers already in
`docs/pbc-result.json`.

The 95% interval is 5,509 bps wide, so its half-width is **2,754 bps**. For the
study to have resolved a true LIFT of a given size, the half-width must be
smaller than it:

| To resolve a LIFT of | half-width needed | naive scaling of the sample |
|---|---|---|
| 2,190 bps (what was seen) | 2,190 | ×1.6 |
| 1,000 bps | 1,000 | ×7.6 |
| 500 bps | 500 | ×30 |

Those multiples assume the interval shrinks with the square root of the sample,
**and that assumption is wrong in the direction that makes them optimistic.**
The interval is clustered by date, so its width is set by variation *between*
the roughly 180 days after the cut, not by the number of wallets within them.
Adding wallets to the same 180 days shrinks the within-day part and leaves the
between-day part alone. The binding constraint is the length of the window, not
the size of the sample — and if the between-day part is the larger one, then
past some point more wallets buy nothing at all, while a longer window keeps
buying.

This is labelled PROVISIONAL because the decomposition that would settle it —
how much of the variance is between days and how much within — is a second look
at frozen data, and `pbc` registered one look and used it. **If this question is
ever asked seriously, it needs a fresh pre-registration and a fresh sample, not
a re-reading of these records.**

## The standing rule this fixes

> The calibration result may be cited for what it measured — one venue, one
> window, inconclusive, with a point estimate against us — and for the two
> transferable items above. **It may not be cited, in any market, as support for
> a threshold.** Where a threshold needs defending, the defence is the
> arithmetic on the record in front of us, shown on the sheet, and the sheet
> says plainly that the threshold itself is not validated against outcomes
> (`p3d`).

If a future session finds itself reaching for `pbc` to justify a number, that is
the signal that the number has no justification yet.
