# A smaller universe: measure its spread before deciding anything

Phase 8, task 4. Our only **structural** advantage is being invisible, and it is worth
nothing in the thirty-one most traded names on earth, where size is no barrier to anyone.
The question is whether a thinner arena is **payable** — and the plan's own instruction is
that if it is not, that is the answer and no strategy gets written for it.

    python data/arena_sample.py --draws 1500        # needs the network: run on the Mac
    python data/arena_sample.py --read <parquet>    # describe a measurement already taken

## The paper arithmetic, and it decides more than I expected

**The tick floor is set by PRICE, not by liquidity.** A penny crossed on a $5 share is 20
basis points however deep the book is. That is arithmetic, not a measurement:

| share price | one tick | minimum possible spread |
|---|---|---|
| $5 (our `min_price`) | $0.01 | **20.0 bps** |
| $10 | $0.01 | 10.0 bps |
| $20 | $0.01 | 5.0 bps |
| $50 | $0.01 | 2.0 bps |
| $200 | $0.01 | 0.5 bps |

Our measured round trip today is **1.78 bps**. So our own `min_price = 5.0` admits names
whose spread cannot be better than **eleven times** what we pay now, before any question of
depth, volume or impact.

**And what that costs depends almost entirely on the holding horizon**, which is why this
task comes after task 2 and not before it. Task 2 measured the two stop geometries: a 5Min
level puts the stop 36 bps from the entry at the median, a 1D level 921 bps.

| round trip | cost in R, 5Min stop | cost in R, 1D stop |
|---|---|---|
| 1.78 bps (us today) | 0.049 | 0.0019 |
| 5 bps | 0.139 | 0.0054 |
| 10 bps | 0.278 | 0.0109 |
| 20 bps | **0.556** | 0.0217 |
| 50 bps | 1.389 | 0.0543 |

Against which: task 1 put the daily lever's required correlation at 0.060, and
0.060 × 807 bps (the standard deviation of a 20-session move) = **48.4 bps of gross edge**,
which on a 921 bps stop is **0.0526 R**.

**So the two boundaries are known before any download:**

- **At the two-hour horizon, a thinner universe is unpayable by arithmetic.** A 5 bps name
  costs 0.139 R per round trip, which is nearly four times the whole gross R interval we have
  ever measured ([−0.019, +0.037]). There is no band below us that works at 36 bps of stop.
- **At the daily horizon the break-even round trip is about 48 bps**, because that is where
  the cost equals the entire required edge. Anything near it is pointless; a tenth of it —
  about **4.8 bps** — is the most a cost should be allowed to take, and the price that keeps
  the tick floor under 4.8 bps is **$21**.

That last number is the useful one, and it is about the wrong axis from the one our config
screens on: **`min_price = 5.0` should be nearer $20, and `min_dollar_volume = 20M` may be
measuring the wrong thing entirely.** Both are currently labelled as written from principle
rather than measured, and this task is where that gets settled.

## What the download is still for

The tick floor is a **floor**. A thin name's real spread can sit far above it, and no
arithmetic says how far. So the measurement answers the one question that cannot be derived:
**for names in each band of dollar volume, how far above their own tick floor does the book
actually sit?**

## How the candidates are chosen, and why not by me

A hand-picked basket of thin names would be the purest form of cherry-picking available in
this project, so no name is chosen. The frame is a **random, seeded sample of tradable US
common stocks** from the broker's own asset list, stratified afterwards by **median daily
dollar volume** into bands that straddle our current floor:

    > $500M · $200–500M · $50–200M · $20–50M · $5–20M · < $5M

Our thinnest name trades $212M a day, so the first two bands describe where we already are
and the rest describe where we might go. A few names are measured per band, not a basket per
band: the output is a **curve against size**, not a verdict on one list, and a curve answers
phase 16 as well as this task.

The measurement method is phase 7's, unchanged: the moment is drawn **uniformly inside** a
randomly chosen RTH 5Min bar, and the basis points come from the quote's **own midpoint**,
never from a bar price. One documented difference, and it is the whole point of the task:
phase 7 drew its sample from our own filled signals because "the cost that matters is the one
paid where the rules actually fire". There are no signals in a universe we do not trade, so
this draws a **grid** — which that same docstring says "would measure the universe". Measuring
the universe is exactly what is wanted here.

Two biases, stated rather than discovered later. The asset list is **today's**, so a name that
delisted is absent: the sample is of survivors and its spreads are therefore **optimistic**.
And the broker's tradable list contains trusts, ADRs and shells as well as operating
companies; they are part of the real arena and are kept, with the composition of each band
printed so the reader can see what is in it.

## Pre-registered, before the module existed

**P1 — the tick floor binds.** Every measured spread is at or above 10000 × tick ÷ mid, and
for most names under $20 the measured median sits within 20% of that floor. *Falsified by
spreads below the floor (which would be a data error) or by cheap names quoting far wider
than the floor, which would mean depth matters more than the tick even at $5.*

**P2 — no band below our current universe is payable at the two-hour horizon.** Every band's
median cost exceeds **0.10 R** on a 36 bps stop. *Falsified by any band under 0.10 R.*

**P3 — at the daily horizon, bands down to $20M a day stay payable**, meaning a median round
trip under 48 bps. *Falsified if the $20–50M band's median round trip exceeds 48 bps, which
would put the boundary above our own config floor.*

**P4 — the median round trip rises monotonically as the band gets thinner.** *Falsified by any
inversion between adjacent bands with enough names to compare.*

**P5 — price explains the spread better than dollar volume does.** This is the prediction
that matters, because it says our config screens on the wrong axis. Specifically: in
log(bps) against log(price) and log(dollar volume), **price carries the larger standardised
coefficient**, and its coefficient is near −1, which is the tick floor's own signature.
*Falsified if volume carries the larger one — in which case `min_dollar_volume` is the right
screen after all and `min_price` is a side issue.*

## The verdict this task is allowed to reach

An explicit yes or no on whether a thinner arena is payable, **per horizon**, with the
boundary named in dollars of daily volume and in dollars of share price. If the answer is no,
that is the answer and no strategy is written for that arena — and the honest reading of the
arithmetic above is that the answer is **no at two hours and conditional at a day**, which
makes this a question about the *price* screen rather than about the *volume* screen.

Nothing here changes the live universe. `[history].symbols` is not touched by this task.

## Runs 1 and 2, and why neither of them answers the question

Written after run 2 and before run 3, so the record is not assembled once the answer is
known.

**Run 1 (24 names) measured its own sampling flaw.** Alpaca's `us_equity` class holds ETFs,
warrants, rights, units and preferreds, and the filter kept every one of them, so the two
thinnest bands came back mostly funds. That matters because of one asymmetry: **a thin
fund's spread is held tight by arbitrage against its basket, and a thin stock's is held
tight by nothing.** Split by hand, the names under $20M a day gave 51.70 bps for stocks
against 14.67 for funds — three and a half times — so the pooled band median described
neither instrument. P4 failed (the $500M band came back worse than the $200M one, because
the tick floor binds on cheap high-volume names) and P5 failed as stated, with volume
carrying −0.548 standardised against price's −0.179.

**Run 2 (36 names) was built to fix exactly that, and did not.** The frame was typed
correctly — 331 funds, 227 stocks, 42 preferreds of 600 candidates — and then every one of
the 36 measured names came back labelled `stock`, EFA, SQQQ, XPP, VLUE, CGMU, BSCV, FLKR
and IMTB among them. `liquidity()` builds its rows from the bar dict's keys, so the `kind`
column never crossed into the readings, and `main()` never joined it back. Nothing raised,
because three separate places had a default ready: `to_measure` grouped on band alone,
`grid_legs` wrote `getattr(name, "kind", STOCK)`, and `per_name` read `if "kind" in part`.

Each of those turned an absent fact into a plausible word, which is the lesson worth more
than the run: **the missing merge was survivable.** The sample is wrong as well as the
labels, so this is not a relabelling job — six names per band pooled is not six per band
per kind, and with funds three in five of the frame a pooled draw comes back mostly funds
again. Run 2's band medians (500M 5.88 bps, 200M 15.11, 50M 9.41, 20M 5.27, 5M 22.48,
0M 76.14) are **run 1's pooling flaw wearing the word "stock"**, and no verdict is taken
from them.

Fixed in `58aedaf`: `typed()` joins the kind and raises for any name it cannot type, all
three defaults are gone, a single-kind result now warns loudly, and the report prints each
name's text beside its kind so a misclassification is visible rather than averaged.

**What survives both runs, because it is a property of price and not of instrument type:**

- The tick floor binds *exactly* — within 3% — on 9 of run 2's 36 names: EFA, SQQQ, KDP,
  MAT, CGMU, GNTX, SHC, KOS, BSCV. These names are not paying for depth. They are paying
  for the smallest increment the exchange allows.
- **KOS at $2.26 quotes 44.15 bps from the penny alone**, against the 48.4 bps break-even
  where cost equals task 1's whole required edge. Nothing about that name's book is thin;
  it is simply cheap.
- The thinnest names do not reliably *have* a quote at a random moment: AVLN returned 7
  usable quotes of 20 asked for, PLUT 6, HTCR 11, SMTI 17. A name that cannot be quoted at
  a uniformly drawn moment inside the session cannot be traded at one either, and that is a
  cost the spread does not show.
- P5 failed again as stated, label-free: volume −0.678 standardised against price −0.155.
  The framing was the wrong shape, and that is my fault rather than the data's — **price
  sets a floor and volume drives how far above it the book sits.** Asking which "explains
  more" forces a comparison between a floor and a driver. Run 3 reports both, and the
  question it answers is the one the config actually turns on: *where is the boundary*, in
  dollars of volume and in dollars of price, per horizon.

Trials: run 1 counted 2, run 2 counted 1 (P5 alone, the only label-free claim in it).
Cumulative 334, Šidák bar 3.79.
