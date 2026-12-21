# Pre-registration: the directory, a third source (Hyperliquid's builder-deployed markets)

**Written before any line of the code it describes, and before one trade of
these markets was fetched for the directory.** 19 December 2026. It adds a
source to `docs/preregistration-directory.md`, which said that another source
is added by a new document and never by an edit. Everything in that document
stands for this one except where this one says otherwise.

## Why this source

The first source listens to one crypto market, BTC. Hyperliquid also hosts
markets deployed by third parties under a standard called HIP-3: stock
perpetuals, index and commodity perpetuals and others, each under its
deployer's name (`xyz:SP500`, `io:NVDA`). The people trading them are not
necessarily the people trading BTC. The same venue, the same public interface
and the same fills mean the inspection needs no change: the earlier source
already reads such fills, because a wallet's history is not limited to the coin
it was seen trading. A one-time look at the venue (19 December 2026, ten
minutes, counts only) found 10 deployers and 40 markets that were busy enough
to compare, 658 distinct addresses in ten minutes across them, and that one
address's fills came back through the same call, with the same `dir` values
and a `dex:` prefix on the coin.

## What is asked

The same question as the first source, word for word.

## The selection rule, fixed now

* **Source.** Hyperliquid's public API, as in the first source. No key, no
  account, no order.
* **Window.** Ten minutes of the public trade stream, opening when the run
  starts, recorded to the second in UTC. **The markets listened to are the five
  with the largest trailing 24-hour traded value, among all builder-deployed
  markets of all deployers, as the venue itself reports it at the moment the
  window opens.** Nobody picks them; the run names them in its entry. A market
  with no 24-hour value is not eligible. If fewer than five markets are eligible
  the run lists those there are.
* **Addresses.** The first 25 distinct addresses in order of first appearance,
  both sides of every trade, as in the first source. No leaderboard.
* **History, usability, inspection, assumptions, publishing rules.** As in the
  first source: 180 days of fills and funding, fewer than 50 fills is set aside
  for size, the spread taken as zero and one version assumed, fewer than 10
  usable records is "too few" and nothing is posted.
* **Cadence.** Weekly, Fridays at 14:00 UTC, so that the three sources do not
  say the same day. A missed run is recorded as missed.
* **No watch list yet.** A Trader is followed only for the first source until a
  rule for this one is written.

## What is held back

Like the second source, this one is recorded as "held" and shown nowhere until
its first dry runs have been read by the owner and he has said it may go live.
A change to this document after those runs is written here as an amendment
before any run is published.

## What this does not say

That the five busiest markets are a sample of all of them: they are the busiest,
and a quieter market's traders are not heard. That anything is known about a
trader's whole book: a position hedged elsewhere looks like a loss here.
Funding on a builder-deployed market is read as on the others and its sign and
coverage are checked the same way; if the instrument cannot read most of what
it is given, the run says so in its first line.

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
