# Pre-registration: where could the edge be?

> ## Result, 2026-09-29: nothing goes forward — and the way it failed is the finding
>
> **My prediction above was wrong.** Three of the 150 cells cleared the Šidák bar of
> 3.74, and they were not a lone lucky cell: gross R rose monotonically as the target
> loosened (1R +0.001 · 1.5R +0.012 · 2R +0.023 · 3R +0.042 · **none +0.092**) and as the
> horizon lengthened (12 bars +0.051 → 390 bars **+0.165**). A wall, not a spike. One cell
> even showed positive *net* R, the first we had ever seen.
>
> **A control killed it.** A signal that picks direction should improve in *both*
> directions when given more room. Market drift improves one and damages the other:
>
> | horizon | LONG | SHORT |
> |---|---|---|
> | 12 | +0.067 | +0.015 |
> | 48 | +0.140 | +0.011 |
> | 156 | +0.202 | −0.047 |
> | 390 | **+0.287** | **−0.109** |
>
> Perfect mirror. The book is 69% long and US equities rose across these five years, so
> "hold longer with no target" is "hold market exposure longer". It is beta, not edge, and
> it is what the phase-7 Buy & Hold benchmark exists to catch, arriving early.
>
> **And a stronger negative than the null itself.** Look at the SHORT column: it gets
> *worse* the longer a trade is held. If the entry signal carried any information about
> direction, shorts would improve with room too. They do not — so the LONG/SHORT decision
> is carrying nothing, and what looked like performance was exposure.
>
> So the paragraph below headed "What a negative result means" now applies as written, and
> it was written before any of this was seen.

Written 2026-09-29 and committed **before the search was written, let alone run**. That
ordering is the whole point: a grid decided after seeing which cell looks good is not a
grid, it is a story. `git log` is the evidence of the ordering.

## Why search at all

Over 17,734 in-sample trades the entry rules produce gross R = **+0.009**, two-way
clustered SE **0.014**, a 95% interval of **[−0.019, +0.037]**, against a mean cost of
**0.101 R**. An edge big enough to pay for its own execution is ruled out *within these
rules*. Four pre-registered claims about *which trades* are better all died.

So the remaining question is not which trades, but **what shape of trade**. Three numbers
were never measured — they were chosen once and never revisited:

| | chosen | why it is suspect |
|---|---|---|
| holding horizon | 24 bars of 5Min (2 h) | **48% of trades end at the horizon**, not at a level |
| target | 2R | with a 2 h cap, a 2R move is rarely available: only 14.5% reach it |
| stop width | the plan's `min(S20, 1.5·ATR)` | cost per share is ~fixed, so this *sets the entry fee*: at the median 0.39% stop it is 0.10 R |

The target and the horizon disagree with each other, and the stop sets a toll that the
gross edge cannot pay. None of that is a claim about the market; it is a claim about
choices we made.

## The grid — fixed here, before any result

**Axis 1 — holding horizon**, in 5Min bars: `12, 24, 48, 78, 156, 390`
(1 hour, 2 hours, 4 hours, one session, two sessions, one week).

**Axis 2 — target**, as a multiple of the risk: `1.0, 1.5, 2.0, 3.0, None`
(`None` = no target at all; the trade ends at the stop or at the horizon).

**Axis 3 — stop width**, as a multiple of the plan's own stop distance:
`0.75, 1.0, 1.5, 2.0, 3.0`.

**6 × 5 × 5 = 150 combinations.** Every one is run and every one is reported, including
the ones that look bad. They are added to `docs/trials-ledger.md`, which stands at 124
trials, taking the cumulative count to **274** and the Šidák bar to about **|t| = 3.70**.

## How it is measured

- **Primary outcome: mean gross R per trade**, two-way clustered by symbol and by day —
  the same test as everywhere else. Gross, because the cost term changes mechanically
  with the stop width and would otherwise flatter wide stops for no reason.
- **Secondary: net R** under the current (assumed) cost model, reported beside it.
- **In-sample only.** The date seal and the sixteen held-out symbols stay shut. This
  search must not touch them; if something survives, they are what tests it.

## The decision rule, also fixed here

A combination is worth carrying forward only if **all three** hold:

1. its gross R clears the Šidák bar for the cumulative trial count (≈ 3.70), *not* the
   |t| ≥ 2 we used before and which the guard has since shown to be far too low;
2. it is a **plateau, not a spike** — its neighbours on each axis are comparably good
   (`analysis/robustness.sensitivity`). A lone good cell in a grid of 150 is what fitting
   noise looks like;
3. it holds its sign across **both halves** of the in-sample period.

Anything clearing all three becomes a hypothesis for the sealed data — one hypothesis,
written down, tested once.

## What I expect, written before looking

So that the result cannot be reinterpreted afterwards:

- **Gross R stays inside noise across all 150 cells.** That is the prediction. The bounded
  interval above is about the entries, and exits cannot manufacture an edge that the
  entries do not contain.
- **Net R improves with stop width**, close to monotonically, and this will be almost
  entirely the cost term falling — not the gross term rising. If net improves while gross
  stays flat, that is arithmetic, not a discovery, and it must not be reported as one.
- **The longer horizons will not rescue the 2R target.** More time means more chance to
  reach 2R, but also more chance to be stopped first.

## What a negative result means, also written before looking

If nothing clears the bar, that is **not a wasted search** — it is the answer to "is the
geometry the problem?", and the answer is no. It would mean the entry signal itself is
what lacks information, and no arrangement of exits around a coin makes it pay. The next
place to look would then be a different source of signal (the brains of phases 10–13),
not a different shape of trade.

That sentence is here so it cannot be written differently afterwards.

## One limitation, stated up front

The signals being re-scored were generated under the *original* 2-hour horizon, with one
position at a time per symbol. A longer horizon would in reality have blocked some later
signals that this re-scoring still counts. So this measures **"do these entries pay better
under different exits?"** and not **"what would a system with this geometry have traded?"**
The second question needs a fresh sweep per combination, which is 150 sweeps of five hours
each and will not be done on speculation. If a combination survives, re-running it properly
is part of confirming it.
