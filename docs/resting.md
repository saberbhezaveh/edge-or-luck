# The spread side: resting instead of crossing

Phase 8, task 3. The one consistent thing five years of data showed and that was never
acted on: **passive** entries carried gross R **+0.0279** against **−0.0031** for
aggressive ones — a difference of **+0.0310** on a quantity cost cannot reach, consistent
in every direction it was cut (LONG +0.0306 against SHORT +0.0320, first half +0.0299
against second +0.0321). It did not clear the bar (two-way t +1.38) and it was right not
to be acted on. But unlike everything else phase 7 found, **it has a mechanism**: instead
of paying the spread, receive it — stop consuming liquidity and start supplying it. And it
attacks the exact line item that was the whole four-year loss.

    python analysis/resting.py

## The paper arithmetic first, because task 1 says so

The measured per-style costs over 30,893 filled trades (`docs/cost-model.md`):

| | share of fills | cost |
|---|---|---|
| aggressive (crosses) | 60.2% | 0.0634 R |
| passive (rests) | 39.8% | 0.0390 R |

So crossing costs **0.0244 R** more on the entry leg, and 60.2% of fills pay it. **The most
that never crossing can save is 0.602 × 0.0244 = 0.0147 R per trade.**

Against what it would have to fix: net R is **−0.0444** with a standard error of **0.0159**.

- 0.0147 R covers **a third** of the 0.0444 gap.
- It is **smaller than one standard error** of the thing it is moving.
- Best case the mean goes to **−0.0297**, which is still 1.9 standard errors below zero.

**This lever cannot flip the sign.** That is known before any code, from numbers already
published, and it is the whole reason this document exists before the module does.

## Two structural facts, measured before any prediction

Neither involves an outcome, so measuring them first costs nothing.

**The book's geometry.** Of 22,145 in-sample signals: pullback 54.4%, breakout 34.4%,
unnamed 9.0%, reversal 2.2%. A pullback, reversal or range enters **at the signal bar's
close** — 56.6% of the book, where resting is a small change. A breakout enters **above**
the close by construction — 43.4%, where "do not cross" means "do not take it", because
buying one tick below the close is not a breakout trade, it is a different hypothesis.

**A resting limit one tick inside the close fills 98.2% of the time** within the 24-bar
window (6 symbols, 2,327 signals; LONG 98.0%, SHORT 98.7%). Only **1.8%** are never filled.
That is not the good news it looks like: one tick is nothing against a 5-minute bar's range,
so the offset that costs no fills also converts almost no crossings into rests. And **37.7%
are already marketable at the next open**, so they would cross regardless. Converting a
meaningful share would need a wider offset — which is a parameter, costs fills, and is
capped by the 0.0147 R above whatever it costs.

## And the part that cannot be engineered around

The passive/aggressive label is derived against **the open of the bar after the signal**.
That is the right way to *cost* a fill — it is a fact about how the fill happened. It is the
wrong way to *select* a trade, because at the moment the decision is taken that open does
not exist yet. **The +0.0310 gross difference is therefore not a strategy, it is a
description.** Phase 7 said "reported, not acted on" because it was below the bar; the
deeper reason is that the selector is unavailable at decision time. Anything actionable has
to be decidable from the signal bar's close, which is why the structural measurement above
is about a limit placed relative to that close and nothing else.

## Pre-registered, before the module existed

**P1 — the resting book's optimistic end is still negative.** Every entry passive:
0.0093 gross − 0.0390 cost = **−0.0297**. *Falsified by a positive mean.*

**P2 — the pessimistic end is WORSE than the status quo.** Every passive fill adversely
selected, which this project prices as paying the half-spread anyway: 0.0093 − 0.0634 =
**−0.0541**, against today's −0.0444. So resting is a bet that adverse selection is less
than the full spread, and losing that bet costs more than not taking it.
*Falsified if the pessimistic end beats −0.0444.*

**P3 — the gap between the two books is at most 0.02 R.** The arithmetic says 0.0244 R
between all-passive and all-aggressive. *Falsified above 0.03 R, which would mean the
per-style costs in the cost model do not say what this document read in them.*

**P4 — the non-fill rate of a one-tick resting limit stays under 5% across all 31
symbols.** Measured at 1.8% on six. *Falsified above 5%.*

**P5 — the gross passive-minus-aggressive difference keeps the same sign on both sides of
the mirror and stays below the bar.** This is the one place in the project where a finding
is consistent and has a mechanism, and the prediction is that consistency is still not
magnitude. *Falsified by either a sign disagreement (which would kill the mechanism) or by
clearing the Šidák bar (which would make it the first real finding in the project).*

P1 to P3 are arithmetic on numbers already published, so they are near-certain and are
written down to be held to rather than to be suspenseful. The real uncertainty is P4 across
the whole universe and P5, whose standard error and mirror have not been computed on the
difference between the two **books** before.

## The verdict this task is allowed to reach

Not "dead on paper" — the mechanism is real, the saving is deterministic, and it is free
where the geometry already rests. **Measured and insufficient**: a third of the gap, under
one standard error, and unable to change the sign. It belongs in the design as a preference
wherever it costs nothing, and it cannot be the answer to G2.

**No decision is taken on the optimistic end alone**, which is why both ends are reported
side by side and the pessimistic one is the one quoted in any conclusion.
