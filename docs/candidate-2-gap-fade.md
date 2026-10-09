# Candidate 2, gap fade: pre-registered before any code

Phase 8 task 5, second candidate. **Committed before a line of this candidate's
measurement code exists** — `git log` is the evidence. Task 1 moved this candidate up a
place, and the arithmetic below says why that was right for a reason task 1 did not
reach.

The question, as `analysis/power.py` already defines it: **does the overnight gap reverse
over the session that follows it?** Signal `gap` = session open ÷ previous close − 1.
Outcome `session` = session close ÷ session open − 1. Entry in the **first** bar (the
widest book of the day, 2.787× the rest), exit at the close: a round trip of **1.89×** the
pooled spread, which is the figure task 1 corrected from the plan's double-counted 2.79×.

**The sign is pre-registered.** "Fade" means a **negative** correlation. A positive one is
gap *continuation*, which is a different hypothesis with a different mechanism, and
claiming it afterwards by flipping the sign would be the cheapest win available in this
project. If the correlation comes back positive, this candidate is recorded as dead and
continuation is a separate pre-registration or nothing.

Everything below is a **variance** or arithmetic on one, so it costs no trials. The ledger
stands at **345**; the measurement this document authorises takes it to **353**.

## This candidate is the opposite shape to candidate 1

| form | SE (2-way) | **need \|r\|** (stat) | cost | gross per unit \|r\| | **\|r\| for 1%/yr** | ratio | at the bar |
|---|---|---|---|---|---|---|---|
| **A** panel, 31 names | 0.0264 | **0.1002** | 3.33bp | 85.0bp | 0.0509 | **0.51×** | +5.23%/yr |
| **C** panel, market-neutral | 0.0187 | **0.0711** | 3.33bp | 59.5bp | 0.0726 | **1.02×** | +0.91%/yr |
| **B** SPY alone | 0.0533 | **0.2024** | 0.42bp | 64.3bp | 0.0683 | **0.34×** | +3.17%/yr |

The ratio column is the thing. For candidate 1 the economic bar was **1.4× to 2.3× harder
than the statistical** one: anything we could prove was too small to use. Here it is
**0.34× to 1.02×** — **the statistical bar is the harder one in every form.** Candidate 2
is the first thing in this phase where *proving it is harder than profiting from it*, and
form C is the best-posed test the phase has produced: its two bars coincide to within 2%,
so an effect we can prove is worth about 1% of equity a year and an effect worth less than
that is one we could never have proved.

Costs are each form's own, at **this candidate's** buckets rather than at rest/rest —
SPY's round trip here is 0.42bp, not the 0.22bp its plain-bucket figure shows, because the
entry sits in the opening bar. Getting that wrong in the other direction is what task 2
had to correct on the daily lever. Position sizing is the Risk Engine's own:
`max_position_pct = 0.10` with `max_portfolio_exposure_pct = 0.50`, so five positions at a
time, and `max_trades_per_day = 4` binds the capped figures.

## There is no published magnitude to score this against, and that matters

Candidate 1 could be scored against a published R² because the paper asked our exact
question. **This one cannot.** The literature that looks supportive — Lou, Polk and
Skouras, *A tug of war: overnight versus intraday expected returns* (JFE 2019) — is a
**different hypothesis**: sorting stocks on their **prior-month** overnight return
predicts **next-month** intraday returns at −3.24% a month (t −9.34), a persistent
clientele effect running for up to five years. Ours is **same-day**: today's gap against
today's session. The horizon, the sort and the mechanism are all different, so their
magnitude is not our effect size and is not used as one.

What their paper does give us is a methodology we should match and one place we cannot.
They answer bid-ask bounce by replacing the open with the **quoted midpoint** at the open,
and the reversal survives (three-factor intraday alpha −1.43%, t −7.05); they also drop
stocks under $5 and the bottom NYSE size quintile. Our universe already clears the price
and size screens. **We cannot match the midpoint open**: we hold bars, so our open is a
trade print, and that is a declared deviation rather than a solved problem.

## The bias this candidate has and candidate 1 did not, bounded rather than assumed

The gap **ends at** the open and the session **starts at** the open, so the same price
appears with opposite signs in the signal and the outcome. Any noise in that one price —
bid-ask bounce, a bad first print — induces a **spurious negative correlation**, which is
exactly the direction the hypothesis predicts. This is the first objection the result
would deserve, so it is bounded before the test:

sd(gap) = **111.0bp**, sd(session) = **146.1bp**, and a half spread in the opening bar is
**2.48bp**. The induced correlation is −(2.48bp)² ÷ (111.0 × 146.1) = **−0.00038**, which
is **0.38% of the required \|r\| of 0.1002**. Negligible, and now a number rather than a
reassurance. *(It is not negligible for a cheap illiquid name, where the half spread is
tens of basis points — which is one more reason task 4's answer was no.)*

## What is already known, and the trap in it

Task 1 measured form A's unconditional correlation and recorded it (ledger trial 315):
**two-way t −1.410**, so **\|r\| ≈ 0.0372**, **in the predicted fade direction**. It was
the largest \|t\| of the five candidates and it is still 2.7× below the bar.

Put that against the two bars and the trap is plain: **0.37× the statistical bar and
0.73× the economic one.** An effect of 0.0372 would be worth about 0.7% of equity a year,
and to prove it at our own bar would take **7,722 sessions — thirty-one years — against
the 1,063 we hold.** Not purchasable at any price.

**So this candidate's honest category is neither "dead on paper" nor "dead by
measurement". It is UNPROVABLE: big enough to matter, too small to prove.** That is a
third outcome the phase has not had to name before, and **task 6, the stopping rule, has
to handle it** — because "we cannot prove it" is exactly the state in which a hopeful
person starts trading something.

## What will be tested

**C, the market-neutral panel**, is the primary test and the only well-posed one. It is
the discriminator: measured on this panel, **45% of a name's gap variance and 48% of its
session variance is one common factor**, so form A cannot distinguish "the market reverses
its overnight move" from "individual names revert". Demeaning separates them, and unlike
candidate 1 the demeaned form is *better* conditioned than the raw one, not worse —
its SE falls further than its canvas does.

**The mirror on A and on C**, which has never been reported for this candidate. For a fade
the direction is −sign(gap): LONG on a down-gap, SHORT on an up-gap. If the session's
unconditional mean is non-zero — and candidate 1 found the last half hour's mean *is*
negative in this sample — a sign rule inherits that drift and the two sides come apart.

**The top third by \|gap\|**, and this conditioner is **mine, not a paper's.** Candidate 1
taught that conditioning really does lift the estimate (2.3× there, more than the paper's
own 1.44×), and a fade has a mechanism only where there is something to fade. But choosing
it myself after seeing the unconditional result is weaker than candidate 1's
paper-specified thirds, and it is labelled that way here rather than dressed up.

## Predictions

One quantity, one threshold, falsification clause first.

**P1 — *Falsified if* the two-way \|t\| of form C is ≥ 3.800.** Prediction: below. Basis:
form A's observed \|r\| is 0.0372 and C needs 0.0711, so C clears only if the effect is
**more** idiosyncratic than the raw panel suggests.

**P2 — *Falsified if* the market-neutral \|r\| is at least as large as the raw \|r\|.**
Prediction: demeaning reduces it, i.e. such gap fade as exists here is substantially a
market-level effect. **This is the prediction whose falsification would be the real
result** — a demeaned effect as large as the raw one is a genuine cross-sectional reversal
and the first thing in this project that is not beta. Said plainly so I cannot claim
afterwards to have expected it.

**P3 — *Falsified if* the LONG and SHORT sides of form A agree in sign.** Prediction: they
disagree. Basis: 45–48% common factor, and a non-zero session mean that a sign rule
inherits.

**P4 — *Falsified if* the two-way \|t\| of the top-third-\|gap\| form is ≥ 3.800.**
Prediction: below.

## Claims counted, and the kill criterion

**Eight**, enumerated: C's correlation (1), each side of A's mirror (2), each side of C's
mirror (2), the top-third-\|gap\| correlation (1) and each side of its mirror (2). Ledger
345 → **353**. The variance table, the bias bound and the common-factor shares carry no
standard error and are descriptions.

**If P1 and P4 both hold, candidate 2 is recorded as unprovable rather than dead**, with
the distinction written beside its name, and the next candidate is **end of day**
(required \|r\| 0.142, the highest of the unconditional candidates, low prior). **Nothing
is traded on an unprovable effect** — that is the whole point of having written the bar
down first.

## Would a billion-dollar fund run this, and if so why is it still here?

**Yes, and it is still here because of what it costs them rather than what it earns.** A
gap fade enters in the first minutes of the session, which is the widest book of the day
and the thinnest depth — the one part of the session where size is a real barrier. That is
the only place in this whole phase where our smallness is an actual advantage rather than
a consolation: a $10,000 order at 09:31 is invisible, and a proportional order from a
billion-dollar fund is the reason the gap exists. **This is the one candidate whose
structural story is in our favour**, which is also why it deserves the sharpest bar rather
than the most generous one.

## What this document cannot establish

- Every figure is **in-sample**; the seal is enforced in code and nothing here touches
  2026 or the 16 held-out names.
- **There is no external effect size**, so unlike candidate 1 this candidate cannot be
  declared under- or over-powered against a published number. The only anchor is our own
  in-sample 0.0372, which is the quantity under test and therefore not evidence about
  itself.
- The open is a **trade print, not a quoted midpoint**. The bias that introduces is
  bounded above at 0.38% of the requirement, but bounded is not removed.
- The economics assume a fixed-size position at the Risk Engine's cap and no compounding,
  and — as with candidate 1 — **a horizon trade has no stop, so `risk_per_trade_pct`
  cannot size it.** That gap is still open.
