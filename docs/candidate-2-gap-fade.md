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

---

# Result: no evidence, with a power gap recorded

**Corrected 2026-10-09, by the stopping rule this candidate forced into existence.**
This section first read *"candidate 2 is UNPROVABLE, and that is not the same as dead"*
and treated that as a third verdict beside alive and dead. **It is not a verdict at
all.** There are two independent axes, and `docs/stopping-rule.md` separates them:

- **Evidence** — what the data says. Candidate 2's state is **`nothing`**: its best \|t\|
  of 1.39 is below **2.946**, which is what the luckiest of 353 looks scores when nothing
  at all is there.
- **A power gap** — a property of the **sample**, true whether or not any effect exists.
  Candidate 2 has one; candidate 1 has none anywhere.

Calling the gap a verdict turns *"our test was too weak to settle a range we care about"*
into *"there is probably something there"*, and those are different sentences. The
original wording is left below the fold rather than rewritten away, because it is the
mistake this candidate taught.

Measured by `analysis/candidates.py --candidate 2`, written after this document was
committed in `dbbb98b`. Ledger 345 → **353**, Šidák bar **3.799**, expected best by luck
2.946. Candidate 1's numbers reproduce unchanged through the same code path, which is the
only independent check available on the refactor.

| form | n | days | r | need | two-way t | gross | cost | net | |
|---|---|---|---|---|---|---|---|---|---|
| **A** panel, raw *(correlation already counted in trial 315)* | 32,930 | 1,063 | **−0.0372** | 0.1002 | **−1.41** | +2.16bp | 3.33bp | −1.17bp | below the bar |
| **C** panel, market-neutral | 32,930 | 1,063 | **−0.0148** | 0.0711 | **−0.79** | +0.49bp | 3.33bp | −2.84bp | below the bar |
| **D** top third by \|gap\|, within each name | 10,995 | 1,045 | **−0.0557** | 0.1525 | **−1.39** | **+6.35bp** | 3.33bp | **+3.02bp** | below the bar |

**The sign came back negative in all three forms** — the pre-registered fade direction.
Form A reproduces task 1's t −1.410 exactly from a different code path.

**All four predictions held.** P1: form C's \|t\| is 0.79, below 3.799. P2: demeaning cut
\|r\| from 0.0372 to **0.0148**, so such gap fade as exists here is **substantially a
market-level effect** — the prediction whose falsification would have been the real
result, and it was not falsified. P3: form A's mirror disagrees in sign, **LONG +6.03bp
against SHORT −1.17bp**. P4: the conditioned form's \|t\| is 1.39, below the bar.

## The part that has to be reported carefully, because it is the best thing yet

**Form D is the first result in this project where the mirror does not say beta and the
net is positive after measured costs.** LONG **+9.13bp**, SHORT **+3.77bp** — both
positive, and the mirror flag does not fire. Read through the sign rule, that decomposes
into a genuine two-sided reversal rather than a drift: on a name's biggest **down**-gap
sessions the session then rises **9.13bp**, and on its biggest **up**-gap sessions the
session falls **3.77bp**. Both sides reverse, and the down side reverses harder, which is
the shape an overreaction story predicts.

And the economics are not trivial. At **+3.02bp net per trade**:

- **+3.04% of equity a year** under `max_trades_per_day = 4`
- **+3.81% a year** at the exposure cap of five positions

That would be, by a distance, the largest thing this project has found. **And it is at
\|t\| 1.39 against a bar of 3.799, which is noise.** To prove \|r\| 0.0557 at our own bar
needs **7,833 sessions — thirty-one years — against the 1,045 held.** Five years of SIP
history reaches about 2,400. There is no route.

**So: no evidence, and a power gap on record.** Big enough to matter if it were there,
too small to prove either way, with the sign and the mirror both pointing the right way.
This is the most dangerous state the project has been in, and it is dangerous precisely
*because* the numbers are attractive. The bar was written down first for this exact moment.

*(This paragraph originally read "the verdict is `UNPROVABLE`, recorded as its own
category". Withdrawn the same day — see the correction at the top of this section.)*

**And the stopping rule found one more thing, which is easy to misread the other way.**
Form A's power gap is **closable** — it runs from \|r\| 0.0893 (worth the benchmark) to
0.1002 (provable), and 1,339 sessions would close it against 2,608 obtainable. **That does
not mean more history would validate gap fade.** The observed \|r\| is 0.0372, **0.42× the
economic threshold**, so a closed gap would still leave this estimate not worth having.
The gap is narrow because the two bars nearly touch, not because the effect is nearly
provable.

**Nothing is traded on it.** Three things keep that honest rather than reluctant:

1. **\|t\| 1.39 is below 2.946, the score an empty search of 353 looks returns from luck
   alone.** Form D is not merely short of the bar; it is short of what nothing at all
   would have produced.
2. **The conditioner is mine, not a paper's.** Candidate 1 established that conditioning
   lifts the estimate (2.3× there, and 1.5× here: 0.0372 → 0.0557). A lift I selected
   myself, after seeing the unconditional result, is the garden of forking paths — and the
   lift here is roughly the size conditioning produces on a candidate that turned out to
   be nothing.
3. **Conditioning cut the sample, so the requirement rose faster than the estimate did.**
   \|r\| went up 1.5× and the requirement went up from 0.1002 to 0.1525, also 1.5×. The
   conditioned form is **no closer to its bar than the raw one**, which is the clearest
   statement that the lift bought nothing.

## What this changes for the phase

**It changes task 6, which is next.** The stopping rule was going to be written for two
outcomes — alive or dead. There is a third, and candidate 2 is sitting in it: an effect
whose sign, mirror and economics all read right and whose statistics never will on any
data obtainable. A stopping rule that does not name that case will be argued with the
first time it appears, which is now.

**The one route that is not closed:** form C's standard error is *lower* than form A's
(0.0187 against 0.0264), because demeaning removes the day-clustering that binds every
intraday candidate. A market-neutral cross-sectional effect is the one kind of hypothesis
in this project where **more names buy power** — the opposite of the intraday candidates,
where task 1 showed the day binds. That makes a wider universe (phase 16) a real route for
this candidate specifically, where it was not for candidate 1. It is **not bought now**:
form C's observed 0.0148 against its requirement of 0.0711 is a factor of 23 in data, and
no plausible universe closes that.

## Corrections and guards, this round

- **The project's own magic-number guard fired twice more**, on a candidate number and a
  list index written as literals. Rather than exempt them, both are now **looked up by
  name** from `power.CANDIDATES` — whose numbering is `WAYS.md`'s (1, 2, 3, 4, 6) and *not*
  task 5's running order, so a literal index could have pointed a plan at the wrong
  hypothesis after a reorder with nothing saying so.
- **One more of my own overclaims, caught by a test I wrote to pin it.** I asserted that a
  global top third by \|gap\| would be "almost all" of an artificially loud name. One name
  of twenty-one holds at most a twenty-first of the rows, so that was arithmetically
  impossible; measured, the loud name takes 13.4% against a fair share of 4.8% — a real
  three-fold over-representation, which is the point, stated at the size it actually is.
  **That is the second time in two candidates that my prose reached past my arithmetic,
  and it is now the project's most frequent single fault.**
- **The claim count does not re-count form A's correlation**, which task 1 recorded as
  trial 315. Its mirror is new and is what the count picks up. Form C's mirror *is*
  counted though it is not read — demeaning forces both sides to share a sign, as candidate
  1 established — because counting a look we cannot read raises our own bar, and that is
  the safe direction to be wrong in.

**Next is candidate 3, end of day**: required \|r\| 0.142, the highest of the unconditional
candidates, and a low prior going in.
