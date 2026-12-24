# Pre-registration: is a Polymarket price a fair probability? (weekly)

**Written before any line of the code it describes, and before one price of one
resolved market was read for it.** Task `pcal`. 19 December 2026.

What was looked at before writing it, and nothing else: the shape of the
public market list (how many markets close in an hour, which fields they have,
that the busiest hours are made of small sports markets that come in families),
the volume of a sample of them, and the answer of the venue's price-history
endpoint at three past moments for one market (the field names, and that it
returns one point at or before the moment asked, and an empty list before the
market existed). No outcome was compared with any price.

## Why this exists

Every other source in the directory asks the same question of **people**: of the
records of those who trade, how many look like more than luck. This one asks it
of **the market itself**: when Polymarket's price said 70%, did the thing
happen about 70% of the time? It involves no wallet and no person at all, only
public markets, so there is nothing to protect and nothing to name. And it is a
check on the venue the Polymarket directory is about: if its prices are not
calibrated, a trader's "edge" there may be the price's fault, not the trader's.

## What is asked

> **Q.** Among binary markets that resolved yes or no, what share resolved yes
> when the price a week before, and a day before, the market closed was in each
> tenth of the range?

The answer is a table, kept running from week to week, with a number of markets
beside every line.

## The markets, fixed now

* **Source.** Polymarket's public Gamma API for which markets closed and how,
  and its public Data API (v2) for the price history. No key, no account, no
  order, no wallet.
* **A market is counted if all of these hold.** It was closed in the window and
  the venue reports it resolved; it has exactly two outcomes, Yes and No; the
  final prices are exactly 1 and 0, so that it resolved decisively; it is **not**
  one of a linked family of candidates (`negRisk` false), because the members
  of a family are not independent of each other and most such families are
  sports scores; and its traded volume is at least **$10,000** over its life.
  The volume floor is about size and never about the outcome, and the venue
  applies it before listing (`volume_num_min`), so markets below it are not
  counted. Every other market that fails a condition is counted under the
  condition it failed.
* **The window.** From the end of the previous run's window to the moment this
  run opens, by the market's `closedTime`. The first run starts the window
  **eight weeks** before it opens. Windows never overlap, so a market is counted
  once, and **no market identifier is kept**: the only memory between runs is
  the instant where the last window ended.
* **The two prices.** For each market, the price of its **Yes** token, 7 days
  and 1 day before the moment it closed, as the venue's price history gives
  it for that moment. If the history holds no point at or before that moment
  (the market did not yet exist) or the latest point is more than 12 hours
  older than the moment asked (a stale price), the market has no price at that
  horizon and is counted as such, for that horizon only. A price below 0.01
  or above 0.99 is a market whose answer was already known, not a forecast, and
  is left out of the table at that horizon, counted.
* **Bins.** Ten equal bins of the price: [0, 0.1), [0.1, 0.2), and so on to
  [0.9, 1]. For each, at each horizon, kept: the number of markets, the
  average price, and how many resolved yes.

## What is reported

For each horizon and bin: markets, average price, share that resolved yes, and
that share's Wilson 95% interval. The **gap** is the share minus the average
price. A bin is called **above its price** or **below its price** only if it
has at least 30 markets and the interval excludes the average price; otherwise
the words are "no difference this sample can tell from chance". Also, for each
horizon, the Brier score of the price over all the markets in the table, beside
the Brier score of always saying 50% (0.25), so that a reader can see how much
better than ignorance the price is. These are cumulative over all weeks since
the first run, and the week's own numbers are kept beside them.

## Cadence and what is published

* **Weekly, Tuesdays at 14:00 UTC.** A missed run is recorded as missed, and the
  next window simply starts where the last ended.
* A run with fewer than **30** markets in the week at the 1-day horizon is
  recorded and nothing is posted about it ("too few"). The cumulative table
  still grows.
* **One backfill is the first run**: eight weeks of markets at once, published
  as one article, so that the first table has a sample worth reading. The owner
  reads it before anything is said.
* Posts and the article follow the directory's rules: every number is the
  run's own count in a fixed template, no model writes while it runs, the
  source is named in every text, the caveats are always there, nobody is named,
  no market's question is quoted, and a dry run is the default.

## What this does not say

That a market is "wrong", that anyone could have made money from a gap (fees,
spreads and the market's own movement are not in it), or anything about a
particular market or person. Only decisive, independent, non-trivial markets
of at least $10,000 are in it, so it says nothing about small markets, sports
score families, markets that resolved 50-50, or markets whose answer was
already clear at the time. A price a week before closing is not the price that
a trader at that moment would have faced for a market that was about to move.

## Amendment, 19 December 2026 (before any result was kept)

The first run stopped before counting anything: the venue's list of closed
markets answers only about the first 2,100 rows when read by offset (it replies
"offset too large, use /markets/keyset"). The list is now read with the venue's
cursor paging (`/markets/keyset`, 100 per page, the cursor each page returns
used for the next, same order and same volume floor). Nothing else changes:
the same markets are listed, the same rules count them.

## Second amendment, 19 December 2026 (before any result was kept)

The second and third runs listed about forty days of closed markets and then
stopped: the venue answered a page with an internal error, for one page size
and not for another, with no pattern that held from one try to the next (the
same place answered at 5 and at 30 rows and failed at 10, 20, 40, 50 and 100).
The list is now asked 50 rows at a time, and a page that is refused is asked
again, from the same place, at the next size in the order 50, 30, 25, 20, 12,
10, 5. When every size has been refused the run waits 30 seconds and goes round
again, six rounds in all; after that it stops and keeps nothing. The same
markets are listed and the same rules count them.

## Third amendment, 20 December 2026 (before any result was kept)

The fourth run read the list for three and a half hours and stopped: past
about five weeks back, the venue's list sorted by closing time answered every
page, at every size, with an internal error (the same place failed at 50 and at
30 rows, with the date filter and without it). Asking that list for a place deep
in its sort is what fails; short, filtered requests answered every time (100
requests in a row, no failure). The venue cannot filter by closing time, so the
list is now read by **scheduled end date**, one day at a time, from **120 days
before the window starts and 60 days after it ends**, by offset in a fixed
order (a day with more rows than the venue's offset allows is cut in two). A
market is then in the window by its own `closedTime`, exactly as before. Markets
whose scheduled end is later than that (closed long before their date) are read
from the closing-time list, which is short for them and stops where the closes
become older than the window. What this changes: a market that closed more than
120 days after its scheduled end is not listed. In the 5,597 markets that
closed in the five days before this was written, that was about 0.3 percent,
and it is not related to how the market resolved. Nothing else changes: the
same volume floor, the same rules, the same window.

## Fourth amendment, 20 December 2026 (before anything was said)

The workflow that counts the week now also says it. This changes where the
result goes, not what is counted. Nothing is shown on the site or said anywhere
until the owner has read the first run (the eight-week look-back) and has
released it by committing the file `data/directory/calibration/released.json`,
which names the first week that may be shown. From then on **every Tuesday**,
after the week is counted, the workflow puts up the page (the running table, at
both horizons, with every bin) and says that week on the four platforms, in
words that are a fixed template filled with the counts: how many markets were
counted, the Brier score at each horizon, and how many of the ten price bins
were above, below or consistent with their price by the rule above. A week with
status `published` (at least 30 markets at the 1-day horizon) is said; a week
with fewer is not said and its counts stay in the running table. Posts are
dry-run unless the repository variable `DIRECTORY_POST` is `live`, as for every
other post, and no market, wallet or person is named anywhere.

## Fifth amendment, 21 December 2026 (before the second edition)

Every edition said from now on carries one chart, drawn from the counts by
`analysis/directory/studycharts.py`: the average price of each of the ten bins
against how often Yes happened, at 1 day and at 7 days, with the 95% range, the
diagonal where the price is right, and a ring on a bin the rule above calls
above or below. The first edition, already said as text, is not redrawn or
re-posted. Nothing about what is counted or how a bin is called changes.

**Note, 24 December 2026.** A study cutting the same markets by the venue's topic
words is pre-registered in `docs/preregistration-calibration-topics.md`. It
changes nothing here.
