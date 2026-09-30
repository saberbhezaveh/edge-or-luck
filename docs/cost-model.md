# What trading actually costs

Written 2026-09-30, when the flat assumption was replaced by a measurement.

## What was assumed, and for how long

From the start of the project until today, `analysis/backtester.py` charged every
trade **1 basis point on each leg plus $0.005 a share of commission**. On the swept
universe that came to **$0.0521 a share**, or **0.101 R** against a median stop of
$0.62 — the entire margin the entry rules were being measured against. Neither half
was measured. One was simply wrong.

## The published fees, read 2026-09-29

Alpaca charges **no commission** for US listed equities traded through its API by a
self-directed account. The $0.005 was an IBKR-style rate we were charging ourselves:
$0.01 of the $0.0521 round trip, about 19% of a cost nobody was collecting.

What is actually charged, cross-checked against a second broker's schedule because a
rate with one source is a transcription risk:

| | rate | side |
|---|---|---|
| SEC, Section 31 | $0.0000206 × notional ($20.60 per $1M) | sells only |
| FINRA Trading Activity Fee | $0.000195 a share, capped $9.79 a trade | sells only |
| FINRA Consolidated Audit Trail | $0.000003 a share | both |

**The sell is the exit for a long and the ENTRY for a short.** On a $209 share the
three come to under half a cent the round trip. Measured over the swept trades they
are **8% of the total cost**. The cost of trading is the spread.

These are today's rates applied back to 2021, which is an anachronism of bounded size:
the Section 31 rate has ranged roughly $5 to $28 per million over that period, under
half a cent a share either way against a spread measured in whole cents.

## What the spread actually is

Measured, not estimated: 1,000 trades drawn at random from the 30,893 that filled,
each asked for the NBBO in force at a moment drawn uniformly inside the bar it got in
and the bar it got out. 1,993 usable quotes; 7 locked markets.

**Median 1 cent, 1.78 basis points. Half-spread 0.89 bps against the 1.0 assumed.**

So the flat rate was about right *at the median* and wrong everywhere else:

- **Across names**, by a factor of 27. SPY quotes at 0.22 bps and LIN at 6.35. Ten
  names pay **80% of the dollars from 31% of the trades**: COST, UNH, CAT, HD, META,
  BA, JPM, TSLA, MSFT, DIA.
- **Across prices**, in a U. Under $25 it is 4.13 bps, at $100–200 it bottoms at 1.18,
  above $400 it rises again to 3.06. Cheap shares are dear because a penny is a large
  fraction of them; dear shares are dear because their spreads are not penny-wide.
- **Across the session.** The first bar runs at **2.79×** the rest of the day and the
  bars to 09:55 at 1.78×; by 10:00 it is 0.81× and the last bar of the day is 1.02×.
  There is no closing effect to match the opening one.
- **In the tail.** Mean 2.41 bps against a median 1.65, p90 5.0, p99 12.6.

The model handed to `analysis/costs.py` is therefore `max(tick floor, per-symbol rate
× opening multiple × price)`. Neither unit is constant on its own: a name pinned at
one tick has constant cents and a falling rate, an unconstrained name the reverse, so
the floor picks whichever binds. Tested on a split half of the sample, mean absolute
error against the other half: **1.94 bps** for one number everywhere, **1.31** per
symbol, **1.20** once the opening is separated. It predicts an average well and a
single trade badly, which is the right way round for what it is for.

## Three bugs the first run found, all biasing the spread upwards

Recorded because each was invisible in the output and each made the number worse.

1. **A penny is not tighter than a penny.** `164.31 - 164.30` is 0.009999999999990905
   in binary floating point, so the plausibility check called every penny-wide quote
   impossible and discarded **488 of 2,000** — all of them exactly a penny, the
   tightest observations in the sample.
2. **The bar price is not the quote price.** The cached bars are adjusted for splits
   and dividends; a quote is raw. **448 of 1,999** had the two more than 10% apart
   (ABBV 112.38 against 133.34), so every dividend payer was overstated by roughly the
   dividends it has paid since. NVDA read 19.85 bps and reads 0.95 now; KO read 62.25
   and reads 1.58.
3. **The open was measured at the wrong instant.** A 5Min bar is stamped at its open,
   so the last quote at or before 13:30 UTC is the final pre-market quote. Fixing that
   to the first quote at or after the stamp did *not* move the number: the book really
   is 22.5 cents wide twelve milliseconds after the bell. It is simply not the moment
   our trades transacted in, and 13.6% of all exits land on that bar. Asking about a
   moment drawn uniformly inside the bar brought it to 6 cents.

## What it does to the result

In-sample only, through the same loader the discriminator report uses. The sealed
window stays sealed.

| | mean | se | t | 95% |
|---|---|---|---|---|
| gross R | +0.0093 | 0.0144 | +0.64 | [−0.019, +0.037] |
| net R, assumed cost | −0.0916 | 0.0178 | −5.15 | [−0.126, −0.057] |
| **net R, measured cost** | **−0.0585** | 0.0168 | **−3.48** | [−0.092, −0.026] |

Mean cost **0.101 R → 0.068 R**, a third smaller. Per share it is not smaller at all —
mean $0.0521 → $0.0554 — because the model moved money between names rather than
removing it: 24 of the 31 in-sample names got cheaper (SPY by 5×, QQQ by 4×) and seven
got much dearer (COST 3.1×, UNH 2.3×, CAT 2.0×). It falls in R because the dear names
also carry wider stops.

**The conclusion is weakened, not overturned.** The best the entry rules could be, at
the top of their interval, is +0.037 R against a cost of 0.068 R — the optimistic end
is 1.8× smaller than the cost, where under the old assumption it was 2.7× smaller.
Net R is still clearly negative.

## The one choice that decides the answer

The entry is a **limit** order, and a limit order that rests and is taken does not
cross the spread. It is charged half a spread anyway, because the backtester fills a
limit order whenever a bar *touches* it — and a touch is not a fill. A touch that
turned around would have left us at the back of the queue with nothing; a touch that
went through filled us precisely because the market was about to keep going. Half a
spread stands in for that adverse selection.

It is not a small choice:

| entry | cost | net R | t | 95% |
|---|---|---|---|---|
| charged (as configured) | 0.068 R | −0.0585 | −3.48 | [−0.092, −0.026] |
| free (a limit order is) | 0.036 R | −0.0266 | −1.76 | [−0.056, **+0.003**] |

It is the difference between *loses money* and *cannot be told apart from
break-even*. The pessimistic reading stands until one of two things settles it:
the fill rule is tightened so that a limit order must trade *through* its price to
fill, or real paper fills measure the adverse selection directly. Until then this is
an open question and not a result, and it is the single largest uncertainty left in
the cost model.

## Two things this does not claim

- The sample asks about a moment drawn uniformly inside the bar a trade was in. A
  fill happens where price reached the limit, which is not independent of how wide the
  book is at the time. So this measures the bar, not the instant.
- The spread was measured at the timestamps of held-out trades as well as in-sample
  ones. That does not spend the seal: a spread is a property of the market, like the
  fee schedule, and nothing here read a held-out outcome. The way it *could* go wrong
  is if the cost model were tuned to make held-out results look good. It was not — the
  table is per-symbol medians, fixed before any of this was re-costed.
