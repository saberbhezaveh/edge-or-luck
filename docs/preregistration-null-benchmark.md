# Pre-registration: simulated traders through the directory's inspection

**Written before any line of the code it describes, and before one simulated
trader was inspected.** It is the control the Polymarket source was missing.

## Why

The first dry runs of the Polymarket source read 25 wallets each. One passed
none of ten; the next passed 6 of 15. Hyperliquid's runs pass about one in
twenty. A difference that large has two explanations: the wallets differ, or
the instrument is easier to pass on this venue for a reason that has nothing to
do with the wallets. Nothing is published about wallets until the second
explanation has been tested, because a pass count with no control is a number
with no meaning.

## What is simulated

Traders with a known property, built from nothing but prices and a random
number generator, and put through the same code a real wallet goes through
(`analysis.directory.polymarket.judge`, which prices them as `geopolitics`,
fee zero, one version tried). Every simulated position is a purchase of 10
shares of one outcome that either settles at 1 or at 0, or is sold, as
described. Settlement is drawn so that the price is the true probability,
except in the last kind.

| Kind | What the trader does | What the instrument should do |
|---|---|---|
| `fair` | Buys at a price drawn uniformly from 0.05 to 0.95, holds to settlement. | Pass almost never: no edge exists. |
| `favourites` | The same, at prices from 0.90 to 0.99. | Pass almost never. Wins look constant, the edge is nothing. |
| `both_sides` | Buys both outcomes of each market, at p and 1 - p. | Pass almost never. |
| `disposition` | Buys as in `fair`; sells a position that is going to win at halfway to 1, and never sells one that is going to lose. | Pass never: it must not be graded, for what it left open. |
| `skilled` | As `fair`, but each purchase wins with probability 0.08 above its price (at most 0.99). | A positive control. Reported, with no threshold: it says how much the instrument can see. |

Each kind is 1,000 traders, a third each with 100, 300 and 1,000 positions.
Entries are spread over the 60 days from 5 October 2026 at a random minute and
held 1 to 10 days. The generator is seeded with 20261219. The numbers above are
chosen from what the first dry runs showed about real wallets' size, and not
from how any simulated trader fares.

## What is reported

For each kind: the share that passed, with the 95% Wilson interval, and how many
were not graded for leaving more than a tenth of their volume open.

## The rule

The Polymarket series is not published unless, for each of `fair`,
`favourites`, `both_sides` and `disposition`, the upper end of the 95% interval
of the share that passed is at most 10%. If it is higher for any of them the
instrument is examined first, and a fix, if any, is written here as an
amendment before the benchmark is run again. The benchmark is rerun, and the
numbers kept in `data/directory/null-benchmark.json`, whenever the inspection
or the Polymarket reader changes.

## What this does not say

That the simulated kinds are the only ways a wallet can mislead the
instrument. A pass by the control kinds being rare shows that these ways do
not work, not that none does. Real wallets also trade many outcomes of one
market, and use positions the instrument cannot yet see. Those remain declared
limits of the series.
