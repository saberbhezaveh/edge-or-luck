# Pre-registration: putting a real record through the pipeline

**Written before any line of the code it describes, and before one byte of
anybody's trading data was fetched.** Tasks `pra` (this document) and
`prb` (doing it). 25 October 2026.

## Why this exists

Two thousand four hundred and thirty tests pass and **not one of them has seen
a record that real money made**. Every file in `tests/` is one we wrote. A
pipeline that has only ever read its author's own fixtures is a pipeline whose
author's assumptions have never been contradicted.

`G3` -- the first stamped sheet for a real record -- has been blocked since
the project began, on `p2b`, on a stranger handing over a redacted futures
statement, because nobody here can open the account that would produce one. Crypto
was built before the B2B phase specifically to get around that
(`docs/cost-model-crypto.md`), and then the same wall: a crypto export still
belongs to somebody who has to give it to you.

On-chain perpetuals do not have that wall. Every fill and **every funding
payment** of every address is public and needs no authentication: the
`userFills` and `userFunding` endpoints take a wallet address and nothing
else. That is exactly the pair this project could not otherwise obtain --
`docs/cost-model-crypto.md` says in so many words that funding "is in no
export we have seen" and must come from a ledger the submitter joins by hand.
Here both halves are public.

## What is being asked

**Not** whether any trader is good. The question is:

> Does this pipeline read a record that real money made, and what does it get
> wrong?

The deliverable is **the list of things that broke**, published whatever its
length, including the case where it is empty.

## What this is not, and the line that is not crossed

These are strangers' records. The data is public because the system they chose
to trade on publishes it; reading it to test software is ordinary. Writing
down what our sheet thinks of an identified person is not, and is not what this
is for.

So, fixed in advance:

* **No signed report is issued for any address.** Not one. The server is not
  involved.
* **No sheet produced here is shown to anyone or published anywhere.**
* **No document or commit of ours attaches a verdict to an address.** The
  manifest records the addresses -- they are public, and reproducing this
  requires them -- together with the fill count and whether the pipeline
  handled the record. Verdicts are reported only as a count across the whole
  set, never per address.
* Nothing is fetched beyond fills and funding for the stated window. No
  balances, no positions, no identity lookups of any kind.

## How the records are chosen -- fixed here, executed later

The selection rule has to be mechanical, and it has to not select on outcome.
A leaderboard would select winners, which would be a fine way to test the
happy path and a bad way to find out what breaks.

1. **Venue:** Hyperliquid. Chosen because fills and funding are both public
   and unauthenticated, which no other venue surveyed offers.
2. **Enumeration:** subscribe to the public `trades` stream for **BTC** and
   collect the `users` field -- the two wallet addresses of each trade -- for
   **ten minutes**, beginning at the first **00:00 UTC** that falls after this
   document is committed. The window is in the future at the moment of
   writing, so it cannot have been chosen for what it contains.
3. **Order:** keep the distinct addresses in the order they first appear.
4. **Take the first 25.**
5. **Then, and only then, a usability filter that is not about outcome:** keep
   those with **at least 50 fills** in the 180 days before the window. Fewer
   than that is not a record; the sheet would say so and we would learn
   nothing about the pipeline. **The number dropped is reported.**
6. **From what remains, take the first 10** in the order from step 3. Fewer
   than 10 is reported as fewer than 10, and we do not go looking for more.

**The declared bias:** an address that trades more often is more likely to
appear in a ten-minute window. This selects for activity. It does not select
for profit, which is the bias that would matter, and the activity bias is
stated rather than removed because removing it would need a census we cannot
take.

## The new decision this forces: funding, across paired positions

The fills are fills, so `engine/pairing.py` turns them into closed positions,
and the funding payments then have to be attributed to those positions. A
payment belongs to a coin and a moment and carries the position size at that
moment; a paired position occupies an interval. The rule, fixed here:

> **Each funding payment is split across the lots open in that coin at that
> moment, in proportion to their size.** A payment that finds no open lot at
> its moment is **reported, not dropped**.

This is the same shape as the commission split `engine/pairing.py` already
does, and it is a decision of ours in exactly the way the pairing rule is --
so a record whose verdict moves with it is `funding-attribution`-sensitive and
gets no grade, on the same terms as `p5e`'s pairing clause and `p7b`'s session
boundary.

## One look

As with `docs/preregistration-calibration.md`: the window is fetched **once**
and frozen by hash in a manifest. If our code crashes we may fix it and re-run
against the stored data -- the data is not re-rolled, only the code is fixed.
**We do not choose another window because this one was inconvenient.**

## What "it worked" would mean

Nothing, on its own. If nothing breaks we will say so, and say that a first
attempt at reading real data that finds no fault is more likely to mean our
checks are weak than that our code is strong. The manifest is what makes that
checkable by somebody else: the addresses and the hashes are in it, and anyone
can fetch the same records and compare.

## Scope

Crypto perpetuals on one venue. This validates `engine/markets/crypto.py`,
`engine/pairing.py` and the reading path against real data. It says nothing
about the futures model, which remains unchecked against any real statement.
**`p2b` stays open.**

---

## Amendment 1 — which instant the rule resolved to

Added 25 October 2026, immediately after the commit it refers to. This changes
nothing: it records the arithmetic the rule above already determined, so that
nobody has to recompute it later or wonder which midnight was meant.

The document was committed as `34741d4` at **2026-10-25 05:30:49 UTC**. The
first 00:00 UTC after that is:

> **2026-10-26 00:00:00 UTC**, running to **00:10:00 UTC**.

That instant is what `analysis/real_record/plan.py` holds and what the fetch
waits for. If the fetch does not run then -- a machine asleep, a network out --
the window is NOT moved to the next convenient midnight. A missed window is
recorded as missed and the next one is chosen by the same rule applied to the
commit that records the miss, so that the choice stays as blind as it was.

## Amendment 2 — the raw data is stored before anything is read out of it

Added 25 October 2026, before the fetch was written.

The venue's exact field names for a user's fills were not established from any
source we could read; what is documented is the endpoint, not its response
schema. So the fetch stores the **raw JSON exactly as it arrives**, hashes it,
and a separate step maps it into the record schema.

The reason is `one look`. If the mapping is wrong -- a field spelled
differently, a sign convention the other way round -- we fix the mapping and
re-run it against the stored bytes. Refetching because our reader was wrong
would be re-rolling a window we promised to roll once.

## Amendment 3 — the first window was missed, and the second is chosen the same way

Added 28 October 2026.

**The window fixed in amendment 1 -- 2026-10-26 00:00:00 to 00:10:00 UTC --
was not run.** The machine that had to be at it was not. Nothing was fetched;
`data/real_record/` did not exist afterwards. The miss is recorded in commit
`d0b0ac4`, made at **2026-10-28 01:45:44 UTC**, which also landed the fetch
code the missed window was written for.

Amendment 1 said what happens now, and it said it before this could happen:
the window is not moved to the next convenient midnight, it is chosen again by
the same rule applied to the commit that records the miss. Applying it:

> **2026-10-29 00:00:00 UTC**, running to **00:10:00 UTC**.

Nothing else changes. Ten minutes, the same coin, the first 25 distinct
addresses, the 50-fill filter, the first 10 that survive it.

**Why not simply take tonight.** Tonight would be sooner and nobody would
know. That is the whole of the objection: a window chosen after a miss, by
whoever missed it, for whatever evening suits, is a window that was chosen --
and the one property this selection has to have is that it was not. The rule
costs a day and keeps the thing it was written to keep.

**If this one is missed too**, the same paragraph applies again, and will keep
applying. A sequence of misses is not a reason to relax the rule; it is a
reason to say out loud how many there have been. This is miss number one.

## Amendment 4 — miss number two

Added 29 October 2026, within minutes of learning of it.

**The window fixed in amendment 3 -- 2026-10-29 00:00:00 to 00:10:00 UTC --
was not run either.** Nothing was fetched. `data/real_record/` still does not
exist. This commit records the miss; the window that follows from it is set in
the commit after this one, which is bookkeeping only and does not move it.

This is **miss number two**, and the count is in `plan.MISSED` because a rule
that costs a day every time is a rule somebody will eventually want to relax.

**A disclosure about the timing of this commit, because it matters more than
the miss does.** It is being made at roughly 23:53 UTC, which is seven minutes
before a midnight -- so the rule hands back a window tonight rather than
tomorrow. That is a convenient outcome and the convenience was visible in
advance, so it has to be said rather than left for somebody to notice.

Two things make it defensible, and they should be checked rather than taken:

1. **The commit is being made at the first moment it could be.** The miss was
   learned of, and access to the machine regained, minutes before this. Waiting
   would have been the choice; acting now is the absence of one.
2. **Convenience is not the property being guarded.** What the rule protects
   against is choosing a window *for what it contains*, and no window's
   contents can be known before it happens. Tonight's midnight is as blind as
   tomorrow's.

If a reader thinks that reasoning is too comfortable, the cost of disagreeing
is one day, and the record of exactly what was done is in this paragraph.

### The window that follows from miss two

The miss is commit `da1a2e7`, made at **2026-10-29 23:53:57 UTC**. The first
00:00 UTC after it is:

> **2026-10-30 00:00:00 UTC**, running to **00:10:00 UTC**.

Nothing else changes: ten minutes, the same coin, the first 25 distinct
addresses, the 50-fill filter, the first 10 that survive it.

## Amendment 5 — first contact, and what it broke

Added 30 October 2026, immediately after the first run.

**The window ran.** 2,797 addresses traded in the ten minutes; the first 25
were taken; all 25 had at least 50 fills, so none was dropped by the usability
filter. The selection is **done and is not touched again**.

Then the pipeline never got to run, because **the fetch was wrong in two ways
and both of them looked like success**.

### What broke

**1. Funding was truncated at 500 and nothing said so.** `funding_of` made one
request. The venue caps the answer, and **21 of the 25 records came back at
exactly 500** — the OLDEST 500, which for the first record ended on
2026-08-08, eighty-three days before the window.

**2. Fills were truncated too, in the opposite direction, and nothing said
so.** A 180-day request returned spans of **0.1 to 180 days**, mostly a small
fraction: 15,508 fills covering fifteen days. The forward-only pager advanced
past the last fill of each page and stopped. The records that *did* cover the
full window are the ones with the FEWEST fills, which is the signature of a
cap being hit rather than of history running out.

**3. Therefore, in 14 of the 25 records the fills and the funding do not
overlap at all.** Every position in those records would have been charged no
funding, come back unpriced, and said nothing about why — on the one market
this project built specifically because funding is the cost nobody counts.

**4. Sixty-three rate-limit refusals**, and one page that exhausted all five
retries, so one record is short because we were refused. That part worked as
designed: the reason is in the manifest.

**The common thread is worth more than any of the four.** The manifest
reported a COUNT. "15,508 fills" reads as a complete history. It was fifteen
days of a hundred and eighty, and no number in the file contradicted it. The
manifest now reports **coverage** — days returned against days asked for — and
whether the funding reaches the fills at all, because a span cannot be
misread as success the way a count can.

The document said in advance that a first contact with real data which found
no fault would more likely mean our checks were weak. It found four, all in
the fetcher, none yet in the product. **The product has still not been tested
against a real record.**

### What is being re-run, and what is not

* **The selection is NOT re-run.** The ten-minute window happened once. The 25
  addresses are fixed and are read off disk.
* **The history for those same addresses IS re-asked**, over the same fixed
  interval in milliseconds. This is not a second roll of anything: an address
  and a time range are fixed, and the venue's answer about them is a fact that
  does not change. What changes is only that we now ask for all of it.
* The first run's manifest is committed before the second overwrites it, so
  the before and after are both on the record.

If that distinction is too convenient, the test of it is simple: nothing about
*which* records are inspected can differ between the two runs, and the
addresses in both manifests can be compared.

## Amendment 6 — run two fixed the funding and did not fix the fills

Added 30 October 2026.

**Funding is fixed.** Paging it took 500 to as many as 22,950 payments, and
**0 of 25 records now have funding that fails to reach their fills** — against
14 of 25 before. That was the finding that would have made the whole exercise
meaningless, and it is closed.

**The fills are not fixed, and the reason is not ours.** Walking the full 180
days in both directions returned, for most records, the same slice as before
and sometimes slightly less: **21 of 25 still cover less than 90% of the days
asked for**, several under 5%. Crucially, **records with no rate-limit
refusals at all are among the shortest**, so being throttled is not the cause.
The four records that cover the whole window are the four with the fewest
fills.

That is the signature of a cap on what the venue will serve **for one range**,
not of a history that runs out. `analysis/pbc/fetch.py` met the same wall in
the calibration study and its amendment 3 took the same way out: **ask for the
range in slices**, so a cap on one slice cannot hide the slice before it. Run
three asks in 15-day slices, newest first.

### Re-asking is not re-rolling, and this is the second time

To be explicit, because it will happen again: **the history may be re-asked as
many times as our reader needs fixing. The selection may not be re-run at
all.** An address and a millisecond range are fixed facts and the venue's
answer about them does not change with asking; which 25 addresses are
inspected was decided once, in a ten-minute window that is over, and is read
off disk every time.

Both manifests so far are committed — `docs/real-record-manifest-run-1.json`
and `-run-2.json` — so the address lists can be compared across every run and
the claim above checked rather than believed.

### If slicing does not fix it either

Then the honest conclusion is that **the venue will not serve 180 days of
fills for an active address**, and the records we inspect are the recent
period the venue does serve. That is not a hidden subset: it is a shorter
window, the sheet prints the period it covers, and the report will say for how
many records the period was shorter than asked for and why. What it will not
do is quietly treat fifteen days as if it were a hundred and eighty.

## Amendment 7 — slicing changed nothing, so that is the venue's answer

Added 30 October 2026. **This closes the fetching and freezes the data.**

Run three asked for the same 180 days in fifteen-day slices. The spans came
back **identical to run two, to the tenth of a day**: 15.2, 1.3, 20.0, 12.2,
6.8 and so on, record for record. Asking for May on its own returns nothing
for an address whose fills begin in October.

So it is not a cap on one range. **The venue serves only a recent slice of
fills for an active address**, and the whole window for a quiet one — the four
records that cover all 180 days have 1,790, 5,107, 10,950 and 11,953 fills,
and every truncated one is busier. What the exact rule is we do not know, and
we are not going to guess at it in a document.

**Three runs is where this stops.** Two different methods returning the same
spans is the venue answering, not our reader failing, and a fourth attempt
would be fishing.

### What this means for the records we inspect

Each record is a **contiguous, real, recent period** of somebody's trading,
with funding that overlaps it in 24 of the 25. That is what the sheet needs.
The sheet already prints the period it covers, so a fifteen-day record is
reported as a fifteen-day record. **Twenty-one of twenty-five cover less than
90% of the days we asked for, and the report will say so.**

The one record whose funding does not reach its fills will come back
**unpriced**, with C1 saying why. That is the product working, not failing,
and it stays in the set.

### A finding that matters more than the spans

**Re-asking does not return the same record.** Between runs two and three the
counts moved — 13,603 to 12,117, 19,738 to 14,000, 8,365 to 5,768 — and the
ones that shrank are the ones where rate-limit refusals bit. Our fill counts
are therefore partly an artefact of our own fetching, and **a sheet computed
on this data could not be reproduced by fetching again.**

That is survivable only because of a decision made before any of this: the raw
answers are stored exactly as they arrived and hashed. The reference is
`docs/real-record-manifest-run-3.json` and the bytes under it, not the venue.
Anybody checking this work checks it against those hashes.

**The data is now frozen. Run three is the data.**
