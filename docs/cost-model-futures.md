# The futures cost model, and where every number in it came from

`engine/markets/futures.py`. Four contracts, read on 2026-10-13.

## Why futures first

Almost nothing about a futures cost has to be estimated. The tick is a fixed
size with a fixed dollar value, the exchange fee is published per contract, the
regulatory fee is a flat fraction of a cent, and on the liquid contracts the
spread is the one-tick minimum the exchange itself enforces. A stock's spread
has to be measured per name per minute; a contract's does not.

## The table

| root | tick size | tick value | $ a point | exchange + clearing, per side |
|---|---|---|---|---|
| ES — E-mini S&P 500 | 0.25 | $12.50 | $50 | $1.386 |
| MES — Micro E-mini S&P 500 | 0.25 | $1.25 | $5 | $0.353 |
| NQ — E-mini Nasdaq-100 | 0.25 | $5.00 | $20 | $1.386 |
| MNQ — Micro E-mini Nasdaq-100 | 0.25 | $0.50 | $2 | $0.353 |

NFA assessment: **$0.011 per contract per side**.

**Two sources had to agree before a figure went in.** Fees: TradeStation's
published exchange-fee table and Interactive Brokers' published CME fee
recovery, which give $1.38/$1.386 for ES and NQ and $0.35/$0.353 for the
Micros, and $0.01/$0.011 for the NFA assessment. **Where two published figures
disagreed, the larger is used** — a cost that is too high can only make a
record look worse, and an error in that direction needs no evidence behind it.
Tick and point values: a tick-value reference cross-checked against a second
page for ES and MES, and against a third for NQ and MNQ.

## What is deliberately NOT in the table

**Crude (CL), gold (GC), the Treasury notes (ZN, ZB) and the FX contracts
(6E).** They clear on NYMEX, COMEX and CBOT, whose fee schedules carry their
own effective dates — the NYMEX/COMEX schedule read on the same day was
effective 2 November 2026 against CME's 1 October 2026 — and for several of
them only one source was found for the fee. A contract not in the table
**raises** rather than being priced by analogy with one that is. Adding them is
a later task, and it is a task about sources, not about code.

## The window: from 1 February 2024

That is the date the CME equity-index non-member fee went from **$1.33 to
$1.38** a side. Before it, the figures in this file were not in force, so the
model refuses the trade rather than pricing it with rates that were never
checked for it — the same rule `engine/markets/us_equity.py` applies before
2021.

The gap is small: $0.05 a side, $0.10 the round trip, **0.8% of one ES tick**.
That is an argument for extending the window with a dated table later. It is
not an argument for pretending today's rates reach backwards, and it is a real
limitation now: **a record that starts before February 2024 cannot be
inspected for futures.**

## The two things the model refuses to invent

**The broker commission.** It is the broker's, not the exchange's, and across
retail futures brokers it runs from roughly $0.25 to $2.25 a side. On a Micro
contract that range is larger than everything else in the cost put together, so
there is no median worth substituting. `extras["commission"]` is required and
its absence raises.

**The spread.** One tick is the exchange minimum and on these four contracts it
is what the book shows nearly all of the time — but that is a fact about
liquidity, not a measurement of this submitter's fills.
`extras["spread_ticks"]` is required; a caller that wants the exchange minimum
passes `ONE_TICK` **and says on the sheet that it did**. An assumption made
inside the model would be invisible; the same assumption made by the caller is
on the record.

A spread tighter than one tick is refused as a data error. A spread of zero is
priced, not refused: a locked book is rare and real.

## How the spread is charged

Half a tick on each leg, measured from the mid, so a round trip crossing both
ways pays **one whole tick** — the "one tick round turn" that futures traders
price slippage at, and the same shape `us_equity.py` uses for a stock. A resting
limit order that is taken pays none of it (`extras["style"] == "passive"`).
Assuming aggressive when the trader was patient overcharges, which can only make
a record look worse.

One ES round trip, by hand: `$12.50 + 2×$1.386 + 2×$0.011 + 2×$0.35 = $15.994`
at a $0.35 commission.

## What this task found in the interface

**`CostModel` had no point value, and the omission was invisible while the only
market was equities, where the number is 1.** It surfaced on the first contract:
`in_r` divided a cost in dollars by a stop measured in index points, which is
not a multiple of what was risked. Measured: one ES contract, a 5-point stop,
this model's own $15.99 round trip is **0.064R** — and without the $50 a point
it reads as **3.20R**, a cost larger than the whole of what was risked.

So `CostModel.point_value(symbol)` is now part of the interface, the contract
test requires every model to declare it, and `in_r` takes it as a required
argument rather than defaulting it to one. Basis points are unaffected: the
point value is in the money on top and in the notional underneath, so it
cancels — which is why `analysis/reproduce_phase_8.py --strict` still
reproduces phase 8 to 1.28e-13 after the change.

**The first draft of the illustrating numbers was wrong** — $4.69 and 0.019R
against 0.938R, which was my arithmetic with the tick left out of the cost. The
test now pins the model's own figures, and the wrong ones are recorded here
because they are the kind of mistake this file exists to catch.

Sources: [TradeStation exchange execution and clearing
fees](https://www.tradestation.com/pricing/exchange-execution-and-clearing-fees/),
[IBKR CME fees](https://www.interactivebrokers.com/en/accounts/fees/CME.php),
[CME clearing fees and dated
schedules](https://www.cmegroup.com/company/clearing-fees.html), [AMP: CME
exchange fee increase effective 1 February
2024](https://www.ampfutures.com/news/cme-exchange-fee-increase-effective-february-1-2024),
[tick value cheat
sheet](https://crosstrade.io/learn/futures-trading/tick-value-cheat-sheet),
[futures contract specs
explained](https://www.metrotrade.com/futures-contract-specs-explained/), [MNQ
point value](https://blog.traderspost.io/article/mnq-point-value-per-contract).
