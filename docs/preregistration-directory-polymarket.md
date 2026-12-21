# Pre-registration: the directory, a second source (Polymarket)

**Written before any line of the code it describes, and before one byte of
data was fetched for it.** 18 December 2026. It adds a source to
`docs/preregistration-directory.md`, which said that another source is added
by a new document and never by an edit. Everything in that document stands for
this one except where this one says otherwise.

## Why this source

Hyperliquid is one venue of one kind: perpetual futures on crypto. A
prediction market is a different animal -- a contract bought at a price
between nought and one that pays nought or one -- and the question the
directory asks ("how much of what is public can be told apart from luck?")
means something different there, because the market is, in principle, built
to be hard to beat. Polymarket publishes every trade with the wallet that made
it, on an interface that needs no key and no account
(<https://docs.polymarket.com/api-reference/data-api/overview>). The engine
already knows its fee formula (`engine/markets/prediction.py`) and the earlier
calibration study already turns its trades into positions
(`analysis/pbc/positions.py`). Nothing is traded and nothing is bought: this
reads public data, as the Hyperliquid source does.

## What is asked

The same question as the Hyperliquid directory, word for word: of the public
records of one venue that were readable end to end, how many did not pass the
inspection even under the most generous assumptions, and how many did.

## The selection rule, fixed now

* **Source.** Polymarket International's public Data API (v2) for trades and
  activity and its public Gamma API for how a market resolved. No key, no
  account, no order.
* **Window.** Ten minutes of the venue's own trade feed (every trade, both
  sides of each fill), opening when the run starts and recorded to the second
  in UTC. The feed is read after the window closes and the trades whose block
  timestamps fall inside it are taken. A run that cannot read the feed is
  recorded as failed and **not retried by moving the window**.
* **Addresses.** The first 25 distinct wallets in order of first appearance in
  that window. No leaderboard.
* **History.** The wallet's trades and activity from 180 days before the
  window opened, **but never from before 1 October 2026**. That date is when the
  fee schedule the engine holds took effect; before it the rates changed
  twice and we have those changes from one source, so the engine refuses to
  price them (`engine/markets/prediction.py`, `TABLE_IN_FORCE_FROM`). The
  history therefore starts short and grows week by week until it is 180 days
  long, in April 2027. Every run says how many days it covered.
* **Usability filter.** Fewer than 50 trades is not a record, and neither is a
  wallet with more than 100,000 trades in its history, which cannot be read in
  one run. Both are about size and never about profit, and the number set
  aside for each reason is reported. *The 100,000 is provisional (see Amendment 1), chosen
  before any wallet was read, and will be reviewed after the first dry run,
  which is not published; a change to it is written here as an amendment
  before any run is published.*
* **Cadence.** Weekly, Wednesdays at 14:00 UTC, so that the two sources do not
  say the same day. A missed run is recorded as missed.

## What a position is, and what is priced

* A position is built exactly as in `analysis/pbc/positions.py`: first in,
  first out, per outcome token; a sale with nothing to close is dropped and
  counted; a trade after the market resolved is dropped and counted; a market
  in which the wallet split, merged or converted is dropped and counted; a
  position held to the end settles at what the market paid, nought, a half or
  one, and **only a market the venue itself reports as closed with every
  outcome at exactly 0, a half or 1 counts as resolved.**
* **The fee is taken as zero.** Polymarket charges takers a published fee that
  depends on the category (up to 0.07 on crypto) and nothing on geopolitics.
  The directory prices every trade at the zero rate, as it prices every
  Hyperliquid record at a zero spread: the kindest possible pricing, so that
  a record that fails anyway fails even then, and a record that passes has
  **not** been shown to pass at the fee it really paid. "Passed" is an upper
  bound here, exactly as there.
* **Passing** is the separator the calibration study fixed
  (`analysis/pbc/study.py`, `passed`): every gate and check passes, except the
  one line (G3, both sides of the book) that cannot run on a venue where a
  position is always a purchase, which is set aside only where it says so.
  The ten lines, the stages and the words are the sheet's own.
* **One version was tried**, as in the first document.

## The line that is not crossed

All of the first document's lines apply. In addition, because this feed
carries more about a person than a Hyperliquid one does:

* **A profile is never read into anything.** Each row of the feed can carry a
  display name, a pseudonym, a biography and a picture. They are discarded on
  arrival, before anything else is done with the row, and never written to a
  file, an entry, a page or a post. A test checks that a row carrying them
  produces an entry in which none of them can be found.
* No address appears in any file, page or post; the same check refuses it.
* **No watch list yet.** A Polymarket record that passes is counted and
  nothing more: it is not given a pseudonym and it is not followed. Extending
  the watch list to a second venue needs its own written rule, because "tested
  again on data that did not exist when it passed" has to be defined for a
  position held for months, and it will be written before the code.

## What is posted, and where

As in the first document: one story, four voices, one article, the same
numbers, the same gate, the same source line -- naming Polymarket's public API
and saying in a sentence what was taken from it. The trend and the running
total are kept **per source**; this source has no first look, so its trend
starts at its first run. Every post says which venue the records are from, so
that nobody reads a Polymarket count as a Hyperliquid one.

## What would show this is wrong

* If the instrument cannot read half of what it is given, week after week, the
  series says so in its first line. A prediction market is a new thing for it,
  and the first weeks are likelier than most to say so.
* If the count that passes is no higher than a table of wallets that never
  looked at the market would give, nothing here is evidence of skill. The
  comparison with simulated traders is a separate piece of work and is not
  claimed here.

## What this does not claim

Nothing here is a statement about any trader's net result, or about whether a
prediction market is efficient. A wallet's public trades are not its whole
book: a position hedged elsewhere looks like a loss here, and a wallet may
trade through several addresses. These are declared, not corrected.

## Amendment 1 (18 December 2026, before any run was published)

The first dry run, which was recorded and shown nowhere, read 25 wallets. Of
them 14 were set aside for having more than 20,000 trades, 1 for having fewer
than 50, and 10 were read end to end, none of which passed. Setting aside more
than half of a sample for its size would make the series a statement about
quieter wallets only, so the limit is raised from 20,000 to 100,000 trades.
Nothing else changes. This is written before any run was published and before
the number could be chosen by looking at any run's result; the dry run that
prompted it is kept in the data, as held, and is not shown. The limit remains
provisional until the next dry run has shown that a run still finishes within
its time.

## Amendment 2 (19 December 2026, before any run was published)

Two changes, both made before anything about wallets was published.

1. A wallet that left more than a tenth of the volume it opened still open
   (the engine's own limit, 10%) is not graded and does not count as passed,
   whatever its closed positions show. Closed positions alone flatter a wallet
   that sells its winners and sits on its losers. Such wallets are counted and
   the count is stated in every run.
2. No Polymarket run is published until the benchmark in
   `docs/preregistration-null-benchmark.md` allows it. That document is the
   control for this source, and it is rerun whenever the inspection or the
   reader changes.

## Amendment (19 December 2026, before the first scheduled run)

The run time moves from 00:00 UTC to 14:00 UTC on the same weekday. The owner
lives in Houston and wants the three sources to go out on Sunday, Wednesday and
Friday by Houston's calendar, in the morning (14:00 UTC is 8 am in winter, 9 am
in summer). The sampling window opens when a run starts, so it now opens at
14:00 UTC, when more of the venue's traders are awake than at midnight; the
wallets taken can therefore differ from those a midnight run would take. Nothing
else about the method changes.

## Amendment, 21 December 2026 (a watch list for this source)

This source now has its own watch list. It is written, with every rule, in
`docs/preregistration-directory.md`, "Amendment, 21 December 2026: the watch
list for the other two sources". The line above that says there is no watch
list yet is superseded by it.
