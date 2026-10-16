# Polymarket and Kalshi: where the fee is a published formula

`engine/markets/prediction.py`. Read 2026-10-16, two sources for each figure.
Task `pbf`, which did not exist until preparing `pbc` showed it had to.

## Why this is not the betting model

`engine/markets/betting.py` prices a sportsbook's **vig** — the margin baked
into two one-sided prices, which has to be removed by a method we had to choose
and pre-register. **These two venues are exchanges.** They charge a fee, they
publish its formula, and there is no margin to remove. Using `BettingCost` here
would replace a published number with a margin that does not exist.

It also means a prediction-market record needs **no translation at all**. A
contract is bought at a price between 0 and 1 and sold at another, so
`entry_price`, `exit_price` and `size` are already what the engine reads. A
sports bet had to be mapped onto a position bought at 1.00; a futures contract
needed a point value. This one is native.

## The formula, which both venues share

    fee = multiplier x rate x contracts x price x (1 - price)

It **peaks at 50c and almost vanishes at either end** — a quarter of the rate at
50c, a twentieth at 5c. That is the opposite of how a stock's spread behaves,
and it is worth knowing before reading a record full of longshots: the fee on a
5c contract is tiny, and the cost of being wrong about one is not.

| | Polymarket | Kalshi |
|---|---|---|
| taker rate | by category, 0 to 0.07 | 0.07 |
| maker rate | **0, always** | 0.0175, with a default multiplier of **0** |
| multiplier | none | per series; default 1 taker, 0 maker |
| settlement fee | none | none |
| rounding | 5 decimals | **up to the cent** |
| schedule dated | table in force from 2026-10-01 | printed: effective 2026-07-07 |

**Polymarket by category:** crypto 0.07; sports, economics, culture, weather and
the rest 0.05; politics, finance, tech and mentions 0.04; **geopolitics 0** —
world-event markets carry no fee at all. The category is **required** and its
absence raises: the rate is the whole of the cost and it runs from nothing to
0.07.

**Two figures to check this file against the world:** 100 Polymarket sports
shares at 50c cost **$1.25** (the venue's own worked example), and 100 Kalshi
contracts at 50c cost **$1.75**. Both are pinned by tests.

## A settlement is not a trade, and the engine works that out

Neither venue quotes outside one cent to ninety-nine. So a position that ended
at **exactly 0.00 or 1.00 was resolved, not sold** — and neither venue charges a
fee to settle. The engine therefore charges **one** fee on a position held to
the end, and it does not have to be told which happened. An **entry** at exactly
0 or 1 is impossible and is refused with a sentence.

## The hole in Polymarket's window, which is real

**Polymarket was fee-free for years.** Taker fees arrived on crypto on
**5 January 2026**, on sports on **18 February 2026**, and on nearly every
remaining category on **30 March 2026**. Before a category's own start date the
fee was **zero — a fact about the venue, not an estimate of ours**, and the
sheet says so in those words.

The table above is the one published today. Two changes to it are dated to July
and October 2026 and **we have those from one source only**. So a trade
**between a category's fee start and 1 October 2026 is refused**, with a message
that says exactly why. Extending the window needs Polymarket's own changelog and
is a task about sources, not code.

**This has a consequence for `pbc`.** The calibration study wants one calendar
cut with a complete after-period. With this window, a Polymarket record can be
priced before January 2026 (free) or after October 2026 (today's table), and not
in between — which is most of 2026. Either the study's venue changes, or its cut
does, or somebody dates the middle. That is `pbc`'s decision and it is not made
here; what is recorded here is that the gap exists and why.

## Two assumptions, both declared on the sheet

**Orders are taken as crossing the book** unless told otherwise. A resting order
is charged less on Kalshi and nothing at all on Polymarket, so this can only
overstate a cost — the single direction in which this engine allows a cost to be
wrong.

**Kalshi's series multiplier is taken as the schedule's own default.** A few
series are set to zero and pay nothing; without being told, we charge them.
Wrong in the same permitted direction, and said out loud.

## What went wrong while writing it

`math.ceil(1.75 / 0.01)` is **176**, not 175: the division comes out as
175.00000000000003 and the ceiling charges a whole extra cent on a fee that was
already exact. The quotient is now rounded to nine places first, and the test
that caught it is kept under its own name so nobody removes the rounding as
redundant.

Sources: [Polymarket's own fee
documentation](https://docs.polymarket.com/trading/fees) (formula, the category
table, makers never charged, no settlement or withdrawal fee, five-decimal
rounding) · [an independent fee
guide](https://startpolymarket.com/learn/polymarket-fees/) (the same table, plus
the July and October 2026 changes) · [Pine Analytics on the fee
rollout](https://pineanalytics.substack.com/p/polymarket-fee-rollout) (5 January,
18 February and 30 March 2026) · [Kalshi's fee schedule
PDF](https://kalshi.com/docs/kalshi-fee-schedule.pdf) (both formulas, the
multiplier table, no settlement fee, effective 7 July 2026) · [an independent
account of Kalshi's fees](https://www.turbinefi.com/blog/why-kalshi-built-for-automated-trading-2026).
