# Twenty-five real records: what the pipeline got wrong

Task `prb`. 30 October 2026. The result of
`docs/preregistration-real-record.md`, published as that document promised:
**the list of what broke, whatever its length.**

## What was done

Twenty-five wallet addresses, chosen by a pre-registered rule from ten minutes
of a public on-chain trade stream, with 180 days of their fills and funding
asked for from public endpoints. Every one of them is real money. The
selection is described in the pre-registration and its six amendments and is
not repeated here.

**Nothing in this document says anything about any trader.** The
pre-registration forbade attaching a verdict to an address, and the verdicts
below are counts across all 25.

## The headline

**The pipeline read all 25 end to end.** It is the first time in this
project's life that the measurement engine has seen a record real money made.
Nothing crashed, nothing was silently wrong in the arithmetic, and every one
of the ten lines produced the answer its code says it should.

**It also passed nothing.** 25 of 25 came back NOT PASSED and 0 of 25 were
gradeable. Whether that is the product being right or the product being
useless is the question §6 puts to the reader.

## 1. What broke in the FETCHING, before the product saw anything

These are in the commit history in detail; summarised because they are four
fifths of what this exercise actually found.

1. **Funding was truncated at 500 payments and nothing said so.** 21 of 25
   records came back at exactly 500 — the oldest 500, for one record ending
   83 days before the window. In **14 of 25 the funding and the fills did not
   overlap at all**, so every position would have come back unpriced and
   nothing would have said why. Paging it took the counts to as many as
   22,989.
2. **Fills were truncated in the opposite direction.** A 180-day request
   returned 0.1 to 180 days. The walker now goes both ways and in slices;
   that changed nothing, which is how we know it is the venue's limit and not
   our reader's. **21 of 25 still cover under 90% of the days asked for.**
3. **A count read as success.** The manifest said "15,508 fills", which looks
   like a complete history and was fifteen days of a hundred and eighty. It
   reports **coverage** now — days returned against days asked — and whether
   the funding reaches the fills at all.
4. **Re-asking does not return the same record.** Counts moved between runs
   where rate-limit refusals bit. A sheet computed on this data could not be
   reproduced by fetching again; it can only be reproduced against the stored
   bytes and their hashes, which is why they were stored before anything read
   them.

## 2. What broke in the PRODUCT, and is now fixed

**2.1 A third of all fills were maker rebates, and the engine refused them.**
Across the 25 records, 123,570 of ~328,000 fills carried a **negative** fee:
the venue pays its makers. Several addresses were 95–100% maker — they were
*paid* to trade. The crypto model raised `ValueError("a negative fee is not a
fee")`, and `engine.pairing.read_fills` took the absolute value of any
commission, which would have **charged a rebate as a cost**.

That absolute value was not an accident: a broker writing its costs as
negative numbers is using a sign convention, and flipping it protects against
a convention making a cost look like income. In this market a negative really
is income, and the column alone cannot tell the two apart. **So the market now
says**: `CostModel.rebates_are_real`, false everywhere except crypto. The
rebate goes on the sheet under its own name, so "a fee is never negative"
survives as a guard.

**2.2 The funding-orphan sentence was wrong in sign, 21 times out of 25.**
Funding payments that fall while no position our pairing reconstructed was
open are reported rather than dropped. The sentence said leaving them out
"makes the record look better than it was". On the real records the orphaned
totals were mostly **negative** — funding *received* — so leaving them out
made those records look **worse**. The sentence asserted a direction it had
not computed. It computes it now.

This is the most instructive failure in the whole exercise: a sentence written
to be scrupulous about a bias was confidently wrong about which way the bias
ran, and only real data showed it.

**2.3 A crypto export is not all perpetuals.** 4,453 fills across the set were
spot trades (`dir` of `Buy`/`Sell` rather than `Open Short` and so on), plus a
handful of settlements and dust conversions. They are separated and counted,
not silently included. Usefully, **every non-USDC fee token in the whole set
belongs to a spot fill** — so after the separation, every fee is in the quote
currency and nothing needs a price we do not have.

## 3. What is structurally missing, and cannot be fixed by code

> **CORRECTION, 1 November 2026. This whole section was wrong, and it was our
> arithmetic that was wrong, not the data.** C3's bar was never expressed in R:
> it is derived entirely in basis points of notional and the division by the
> average stop width was a unit conversion for a research figure. C3 now runs
> on a stopless record, so it ran on **25 of 25** (10 pass, 15 fail), and the
> two records that failed no line came out **PROVEN**. The same re-run then
> found that the sheet's own 10% open-volume promise was never enforced, which
> takes the grade off one of those two. **Nobody is graded even so: 0 of 25.**
> `docs/economic-bar-without-r.md` is the whole account, including the
> disclosure that the defect was noticed only after seeing those two records.
> Everything below is left exactly as it was published.

> **AND A LINE OF OUR OWN THAT WE CROSSED, 2 November 2026.** The
> pre-registration's one unconditional rule was: *no signed report, no sheet
> shown to anybody, and NO VERDICT ATTACHED TO AN ADDRESS -- verdicts reported
> only as counts across the set.* `docs/real-record-study.json` was committed
> with one row per record carrying that record's verdict and its index into
> `data/real_record/manifest.json`; on 1 November the manifest itself was
> committed too, by a blanket `git add -A` in a repository whose `.gitignore`
> has a deliberate carve-out for exactly that file. **Those two files together
> attach a verdict to a wallet address, which is the thing the document
> forbade before the first byte was fetched.** The repository has no remote and
> has never been pushed, so nothing left the machine -- which is luck, not a
> defence. `docs/real-record-study.json` is removed from the repository as of
> this correction; the per-set counts below are the published result, which is
> all the pre-registration ever allowed. The manifest stays, because it carries
> the hashes the work is checked against and on its own it attaches no verdict
> to anybody. A test now refuses any committed file that pairs a verdict with a
> record, so this cannot be done again by accident.


**C3 — "better than doing nothing" — did not run on a single one of the 25.**
The bar is expressed in R, R needs a stop, and **no exchange fill export
carries a stop price**. The sheet says so on its own face: all 25 carry the
note that every trade has no stop price and that the checks needing it are not
run.

So for any record built from fills — which is three of the four common futures
exports and every crypto export — **one of the ten lines is unavailable, and
it is the one that asks the most commercially interesting question.** The
product says it rather than hiding it, but it says it on every such record.

## 4. What worked, including things that could have failed and did not

* **The session-boundary falsification ran on all 25 and fired on none.**
  Three boundaries, same verdict every time. A pre-registered clause that
  cannot fire is decoration; this one can — `tests/test_session_boundary.py`
  has a record where it does — and on real data it passed.
* **The left-open disclosure is doing real work:** 8 of 25 have more than 10%
  of opened volume still open at the end of the file, above the PROVISIONAL
  threshold. One record is at 36%.
* **The documented funding sign convention held** on 1,900 of 1,901 entries
  checked against the arithmetic of the records themselves (a positive rate
  means longs pay). It was checked rather than believed before any cost rested
  on it.
* **C1 priced 25 of 25.** Every trade in every record could be costed.

## 5. The verdicts, as counts, with their caveats attached

| | as published 30 Oct | after the C3 correction |
|---|---|---|
| NOT PASSED | 25 of 25 | 23 of 25 |
| PASSED | 0 of 25 | **2 of 25** |
| Gradeable | 0 of 25 | **0 of 25** |
| Boundary-sensitive | 0 of 25 | 1 of 25 |
| No grade: volume left open | not enforced | 8 of 25 |

Line by line, across the 25: **G1** passed 25. **G2** (luck floor) failed 4.
**G3** (direction mirror) failed 14. **C1** passed 25. **C2** (survives its
own costs) failed 11. **C3** not run 25. **C4** (two-way clustering) failed
19. **C5** (not carried by one name) failed 12, not run 5. **A1** failed 7.

**Two numbers in these sheets were supplied by us because no submitter exists
to supply them, and both make the records look BETTER than a submitted record
would:**

* **The spread is zero.** Nobody can be asked what they crossed. Every sheet
  carries the model's own sentence saying the book was taken as locked and
  that this is the assumption that makes a record look best.
* **The variant count is one**, the most generous bar there is.

So the 25 NOT PASSED results are **not** statements about these traders.
Under more honest inputs the verdicts could only get worse, which is the one
direction that makes the finding safe to report at all.

## 6. The question this hands back

Twenty-five real records, every one of them real money, every one of them
busy, and **not one of them gradeable**. Three separate reasons combined: the
clustered bar is hard, one line cannot run at all without a stop, and the
records are two weeks long because the venue will not serve more.

A product that answers "we will not grade this" to every record it has ever
seen may be right every time and still be worth nothing to anybody. That is
not a question the code can answer and it is not hidden in a footnote: it is
the first thing an outside reader should be shown, and the brief written for
one already asks it.

## 7. What this does not establish

* It says nothing about the futures model, which has still never met a real
  broker statement. **`p2b` stays open.**
* It is one venue, perpetuals only, and the addresses are biased toward
  activity by the selection rule, which the pre-registration declared.
* The records are the recent slice the venue serves, not the 180 days asked
  for, for 21 of the 25.
* **`G3` is not closed by this.** The gate asks for a stamped sheet for a real
  record with a working verification link. No report was signed for any
  address here and none will be: the pre-registration forbade it before the
  first byte was fetched, and these are strangers.
