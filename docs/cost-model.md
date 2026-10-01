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

## The choice that decided the answer was not a choice — 2026-10-01

The entry was charged half a spread as a stand-in for adverse selection, and that single
setting moved net R from −0.0266 (t −1.76, interval touching zero) to −0.0585 (t −3.48). It
looked like the largest open question in the model. It was the wrong question.

**Whether an order rests or crosses is a fact about where its price sits relative to the
market, not a setting.** A buy above the market has to wait for price to rise to it and then
takes the ask — aggressive, whatever the order type is called. A buy below the market rests
as a bid and is taken. Mirror both for a sell. Our entries are a mixture, because
`strategies/setups.py` builds them differently per setup: a breakout enters at the level
being broken, which sits above the close for a long; a pullback, reversal or range enters at
the signal bar's close, which the next bar's open lands either side of.

Measured against the open of the bar after the signal, over all 30,893 filled trades:

| | share | cost | gross R |
|---|---|---|---|
| **aggressive** (crosses) | **60.2%** | 0.0634 R | −0.0031 |
| **passive** (rests) | **39.8%** | 0.0390 R | +0.0279 |

By setup, exactly as the geometry says it must: breakout 69.7% aggressive, pullback 52.1%,
reversal 51.4%, unnamed 86.9%. Any single global setting is wrong for about two trades in
five, and `analysis/costs.py::entry_style_for` now derives it per trade. The config key
survives only as a fallback for a trade whose market price cannot be recovered.

### What that does to the result

| | mean | se | t | 95% |
|---|---|---|---|---|
| gross R | +0.0093 | 0.0144 | +0.64 | [−0.019, +0.037] |
| net R, assumed cost | −0.0916 | 0.0178 | −5.15 | [−0.126, −0.057] |
| net R, measured cost, global aggressive | −0.0585 | 0.0168 | −3.48 | [−0.092, −0.026] |
| **net R, measured cost, style derived** | **−0.0444** | 0.0159 | **−2.79** | [−0.076, −0.013] |

Mean cost **0.101 → 0.068 → 0.0537 R**. The optimistic end of the gross interval is now
**1.4×** smaller than a round trip, against 1.8× and originally 2.7×. Cost by way out also
separates properly: TARGET 0.034 R, TIME_EXIT 0.036, STOP 0.084.

### What is left of the open question, and which way it points

For the 60.2% that cross, touch-is-fill is the right rule: an order that becomes marketable
when price reaches it does fill on a trade at that price. The question survives only for the
39.8% that rest, and it is now **bounded** rather than open:

| the resting 39.8% are… | cost | net R | t |
|---|---|---|---|
| filled as modelled, free | 0.0537 R | −0.0444 | −2.79 |
| every one adversely selected | 0.0680 R | −0.0585 | −3.48 |

Both ends are clearly negative; the interval no longer touches zero. The −0.0266 at t −1.76
was an artefact of treating every entry as passive, which three in five are not.

And the direction of the untested part is known. Tightening the fill rule — requiring a bar
to trade *through* a resting limit rather than touch it — would remove the passive fills
where price touched and turned, which for a long is price dipping to our bid and then
rallying: the best of them. So tightening can only make the gross result worse. It is
therefore not needed to settle the sign, and it is not done here, because `analysis/fills.py`
is shared with the live outcome labeller and changing it would change how real trades are
scored.

### A pattern that looked like a finding and is not

Passive entries show gross R **+0.0279** against **−0.0031** for aggressive — a spread of
+0.0310 R on a quantity cost cannot touch. It is consistent in every way the dead structural
wall was not: **LONG +0.0306 against SHORT +0.0320** (so not beta), and **first half +0.0299
against second half +0.0321** (so not one era). That consistency is what made it worth
testing properly rather than mentioning.

It does not clear the bar. Two-way clustered t **+1.38**, per-symbol t **+1.70**, 95%
**[−0.013, +0.075]** — against a Šidák threshold of **3.74** at 283 cumulative trials, and
**2.88** being what the best of that many looks like on luck alone. Recorded in
`docs/trials-ledger.md` as 9 comparisons. **Reported, not acted on.** Consistency is not
magnitude, and a strategy built on this would be built on noise that happens to be tidy.

## Two things this does not claim

- The sample asks about a moment drawn uniformly inside the bar a trade was in. A
  fill happens where price reached the limit, which is not independent of how wide the
  book is at the time. So this measures the bar, not the instant.
- The spread was measured at the timestamps of held-out trades as well as in-sample
  ones. That does not spend the seal: a spread is a property of the market, like the
  fee schedule, and nothing here read a held-out outcome. The way it *could* go wrong
  is if the cost model were tuned to make held-out results look good. It was not — the
  table is per-symbol medians, fixed before any of this was re-costed.
