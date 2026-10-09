# Candidate 3, end of day: pre-registered, and dead on paper in every form

Phase 8 task 5, third and last candidate. **Committed before any measurement code for it
exists — and no such code will be written**, because the candidate dies here, which is
what task 1's rule asks for: *anything that cannot win on paper is never coded.*

The question, as `analysis/power.py` already defines it: **does the day's run up to 15:00
continue into the last hour?** Signal `open_to_last_hour` = close of the bar before 15:00
÷ session open − 1. Outcome `last_hour` = session close ÷ open of the 15:00 bar − 1.
Buckets `rest/rest` — phase 7 measured that there is no closing effect to match the
opening one, so the last hour is priced at the plain spread.

**The sign is pre-registered as POSITIVE.** The plan's mechanism for this candidate is
that the closing auction is the one place volume comes toward us, so the hypothesis is
*continuation*: the day's direction carries into the close. A negative correlation would
be end-of-day **reversal** — a different hypothesis with a different mechanism, and
claiming it by flipping the sign afterwards is not available.

Everything below is a **variance** or arithmetic on one, plus one correlation that task 1
recorded on 2026-10-07. **No new look is taken and no trial is spent.** The ledger stays at
**353**.

## It dies on the economics, in every form, and conditioning makes it worse

The smallest effect that is **both provable and worth the benchmark** is `max` of the two
bars — `analysis/stopping.binding_bar`. Against it: the nearest published magnitude in
this family, from Gao, Han, Li and Zhou (JFE 2018) on SPY, 1993–2013 — **r12 alone, R²
1.1%, t 2.62, so \|r\| ≈ 0.105**, and their *joint* two-predictor R² of 2.6% gives
**\|r\| ≈ 0.161** as the most generous reading available.

| form | stat bar | econ bar | **binding** | × \|r\| 0.105 | × the generous 0.161 |
|---|---|---|---|---|---|
| **A** panel, all 31 names | 0.1423 | 0.1836 | **0.1836** | **1.75×** | 1.14× |
| **C** panel, market-neutral | 0.0801 | 0.2943 | **0.2943** | 2.81× | 1.83× |
| **D** top-third RANGE days | 0.2256 | 0.1247 | **0.2256** | 2.15× | 1.40× |
| … market-neutral | 0.1433 | 0.2490 | **0.2490** | 2.37× | 1.55× |
| **D'** top-third VOLUME days | 0.2587 | 0.1401 | **0.2587** | 2.46× | 1.61× |
| … market-neutral | 0.1282 | 0.2567 | **0.2567** | 2.45× | 1.59× |
| **B** SPY alone | 0.2610 | 0.6566 | **0.6566** | 6.26× | 4.08× |

**Every form needs a larger effect than anyone has published for a comparable quantity** —
1.75× to 6.26× against the single-predictor figure, and **above even the two-predictor
figure in all seven**. The best-conditioned form is the plain panel, and it needs 0.1836.

**And the two conditioners the paper itself specifies make it worse, not better.**
Conditioning on the top third by range or volume raises the statistical bar (0.1423 →
0.2256 and 0.2587, because a third of the sample is a third of the power) faster than it
lowers the economic one (0.1836 → 0.1247 and 0.1401, because volatile days have a wider
canvas). Net, the binding bar goes **up**. That is worth stating because it is the
opposite of what conditioning did for candidate 1, where the estimate rose 2.3× — here the
requirement rises faster than any plausible lift.

**The comparison's weakness, stated rather than buried:** r12 is a **half-hour** predictor
and ours is a **5.5-hour** window, so this is an anchor across different quantities, not a
like-for-like benchmark. The paper tests no window longer than a half hour (its Table 13
regresses the last half hour on all twelve earlier ones, each as its own 30-minute return),
so there is no exact published figure for this hypothesis — the same hole candidate 2 had.
The anchor is used because an approximate anchor beats none, and because the margin is
large enough that the approximation would have to be wrong by 75% to change the verdict.

## And what is already measured agrees

Task 1 recorded this candidate's unconditional correlation on 2026-10-07 (ledger trial
314): **two-way t +1.245**, so **\|r\| ≈ 0.0466**, and the sign is **positive** — the
pre-registered continuation direction. Scored by the stopping rule:

- **Evidence state: `nothing`.** 1.245 is below **2.956**, which is what the luckiest of
  364 looks returns when nothing at all is there.
- It is **0.33×** the statistical bar and **0.25×** the binding bar.
- Proving an effect of 0.0466 at our own bar would take **9,946 sessions — 39 years —**
  against the 1,064 held.

## The common factor, for the third time

Measured on the panel: **67% of a name's last-hour variance is one common factor** (mean
correlation with the cross-sectional mean 0.816), against 44% of the signal's. That is the
highest of the three candidates — candidate 1's last half hour was 64%, candidate 2's
session 48%. **The later in the day the outcome sits, the more of it is simply the market**,
which is a coherent finding across all three candidates and the reason every market-neutral
form in this phase has been unaffordable: demeaning removes most of the canvas and none of
the cost.

## Verdict

**Dead on paper, in all seven forms, and `nothing` on the evidence already recorded.** No
measurement code is written, no download is bought, and no trial is spent. This is the
third candidate to die on paper, after conditional reversal and PEAD in task 1 — which is
what the paper step is for.

**That closes task 5.** Of the five candidates in `WAYS.md`: conditional reversal and PEAD
dead on paper (task 1), intraday momentum dead by measurement, gap fade `nothing` with a
power gap recorded, end of day dead on paper. **No candidate is `alive`.**

**So the stopping rule fires.** See `docs/stopping-rule.md`: continue only on evidence, and
there is none.

## Would a billion-dollar fund run this, and if so why is it still here?

The plan's reason for ranking this candidate second was that **the closing auction is
the one place volume comes toward us** — the one session moment where a small order is
filled at a price it cannot move. That reasoning is sound and it is not what kills the
candidate. What kills it is that the auction's depth is worth nothing without a signal to
spend it on, and the signal needed here is larger than any published for its family. **A
good answer to the wrong question**, which is the same verdict task 1 reached about PEAD's
8-K route.

## What this document cannot establish

- The anchor is **approximate**: a half-hour predictor standing in for a 5.5-hour one.
- `benchmark_annual_return = 0.0429` is an annualisation of figures measured over 4.3 years
  of in-sample history; a different benchmark period moves the economic bar and therefore
  the binding one.
- The economics assume a fixed-size position at the Risk Engine's cap, and **a horizon
  trade still has no sizing rule** in this system — the third candidate in a row to expose
  that gap and not fill it.
- Everything is in-sample. The seal is untouched and nothing here read a held-out symbol or
  a 2026 date.
