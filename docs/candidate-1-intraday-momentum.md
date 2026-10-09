# Candidate 1, intraday momentum: pre-registered before any code

Phase 8 task 5, first candidate. **Committed before a line of this candidate's code
exists** — `git log` is the evidence, and that is the only thing that makes the
predictions below worth anything.

The question, exactly as `WAYS.md` posed it and exactly as `analysis/power.py` already
defines it: **does the first half-hour's return predict the last half-hour's return of
the same session?** Signal `first_window` = close of the 09:55 bar ÷ session open − 1.
Outcome `last_half_hour` = session close ÷ open of the 15:30 bar − 1. Both clocks live
in `[power]` and are candidate definitions, not dials: moving one tests a different
hypothesis.

Nothing below is a new look at a mean. Every number here is a **variance** or
arithmetic on one, which is why task 1's method costs no trials. The ledger stands at
**337** and the measurement this document authorises will take it to **345**.

## The published effect, and the part of it we cannot lean on

Gao, Han, Li and Zhou, *Market intraday momentum* (JFE 2018), SPY, 1 Feb 1993 to 31 Dec
2013: the last half-hour return regressed on the first half-hour return gives a slope of
**6.94** (×100) with a Newey–West **t of 4.08** and an **R² of 1.6%** — so **|r| =
0.126**. After costs their market-timing strategy returns **4.46% a year**, and they
conclude the profit survives costs.

They also report the effect is stronger on high-volatility and high-volume days: R²
**0.6 / 1.0 / 3.3%** across volatility thirds and **1.1 / 2.3 / 3.1%** across volume
thirds. **But those figures use `r1` and `r12` as JOINT predictors, not `r1` alone**, so
the implied |r| of 0.18 is an upper bound for a two-predictor model and not a magnitude
this candidate can claim. Where the conditioned forms below are scored against 0.18 the
number is flattering them; scored against the single-predictor 0.126 the margin over our
own bar is 1.06×, and that is the honest figure.

## Our two bars, per form

The Šidák bar is computed **after** this candidate's own claims are counted, not before:
**3.795** at 347 trials. Cost is each form's own measured spread from
`analysis/costs.measured_table()`, at the plain `rest/rest` bucket — this candidate
enters at 15:30 and exits at the close, and phase 7 measured that there is no closing
effect to match the opening one (the last bar runs at 1.02× the rest of the day).

The economic column is new, and it is the step task 1 stopped short of. Task 1's "worth"
column is `|r| × sd(outcome)`, which is what a **signal-weighted** position earns. A
fixed-size trade takes the sign only, and a sign rule earns `|r| × sd(outcome) × E|z|`.
Measured on this panel, **E|z| = 0.693** — below a normal's 0.798, because the signal is
fat-tailed. So the worth column overstates a fixed-size trade by **1.44×**.

| form | n | days | SE (2-way) | **need \|r\|** | sd(out) | cost | **\|r\| for 1%/yr** | verdict |
|---|---|---|---|---|---|---|---|---|
| **A** panel, 31 names, unconditional | 32,961 | 1,064 | 0.0196 | **0.074** | 35.4bp | 1.76bp | 0.104 (0.112 capped) | **dead by MEASUREMENT** |
| **B** SPY alone — the published form | 1,064 | 1,064 | 0.0442 | **0.168** | 27.1bp | 0.22bp | 0.211 | **dead on paper** |
| **C** panel, cross-sectionally demeaned | 32,961 | 1,064 | 0.0201 | **0.076** | 23.2bp | 1.76bp | 0.162 (0.174 capped) | **dead on paper** |
| **D** panel, top-third RANGE days | 10,990 | 355 | 0.0315 | **0.120** | — | 1.76bp | — | **the only live form** |
| **D'** panel, top-third VOLUME days | 10,990 | 355 | 0.0349 | **0.132** | — | 1.76bp | — | **live, second** |
| | SPY on either subset | 355 | 0.063–0.076 | **0.241–0.287** | — | 0.22bp | — | **dead on paper** |

Position sizing follows the Risk Engine's own caps, not a number invented here:
`max_position_pct = 0.10` and `max_portfolio_exposure_pct = 0.50`, so **five** positions
at a time, and `max_trades_per_day = 4` where the capped column says so.

*(Corrected 2026-10-09: this paragraph first said "ten positions", which is 50% divided
by the 4.87% MEDIAN position phase 7 measured, while the table beside it was computed at
the 10% cap — 50/10 = five. Two sizing conventions in one passage, and the prose carried
the one the numbers did not. It changes nothing in this candidate's verdict, which turned
on |t| 0.80, but it is the same prose-against-number slip for the fifth time and it is
recorded rather than quietly edited.)*

## Three of the four forms die before any code

**Form A is dead by measurement, not on paper — and that distinction is the whole
value of this candidate.** On paper it is the best-conditioned thing this phase has
produced: it needs |r| 0.074, the published magnitude is 0.126, and **366 sessions would
be enough to see that at our bar while we hold 1,064** — we are powered three times
over. Task 1 already made that look and recorded it (ledger trial 313): **two-way
t = −0.546**, which is |r| ≈ 0.011. **The published effect is twelve times what our panel
shows, and the sign is negative.** This is not "we cannot tell". This is a well-powered
look at the stated hypothesis finding nothing, which is the most useful kind of negative
result and the reason task 1 printed those correlations even though the arithmetic did
not need them.

**Form B, the published form, is dead on paper.** SPY alone over 1,064 sessions has a
two-way SE of 0.0442, so it needs |r| **0.168** against a published 0.126: we would need
**1,874 sessions and hold 1,064**, a factor of 1.76. The route out is real and
priceable — Alpaca's SIP 5Min history reaches 2016, so about nine years is purchasable —
and it is **not bought**, for the same reason PEAD's 8-K route was not: it buys a
strategy worth **0.58% of equity a year** at our own 10% position cap, which does not
repay the download or the risk of a new data path. Named, priced, declined.

**Form C, market-neutral, is dead on paper in the sharpest possible way: an effect
exactly at our statistical bar LOSES money.** Demeaning cuts sd(outcome) from 35.4bp to
23.2bp while the cost stays 1.76bp, so at |r| 0.076 the net is **−0.56bp per trade**,
−0.70% of equity a year. Its economic bar is 0.162 against a statistical bar of 0.076 —
a factor of **2.1**, the second-worst conditioning in the phase after conditional
reversal.

**And Form C's death is the uncomfortable part of this document.** Measured on the panel,
**64% of a name's last-half-hour variance is one common factor** (mean correlation with
the cross-sectional mean 0.800), against only **23%** of the signal's. So the form that
is economically alive, A, is substantially *a market-timing bet wearing thirty-one
tickers*, and the form that removes the market cannot pay for itself. That is the same
shape as the structural wall, the VIX filter and the daily horizon: whenever this project
finds something, the mirror says beta. It is stated here **before** the test rather than
offered afterwards as an explanation.

## What will actually be tested, and the honest risk in testing it

Forms **D** and **D'**: the panel conditioned on the day being in the **top third by
realised range**, and separately in the **top third by dollar volume** — the paper's own
Table 3 conditioners, split into thirds the way it splits them. Against the
single-predictor 0.126 these need 0.120 and 0.132, so D clears by **1.06×** and D' fails
by 0.95×; against the paper's two-predictor 0.18 both clear comfortably. D is therefore
the live form and D' is reported beside it because the paper conditions on both.

**The risk in this, named rather than hidden: these are two conditioned looks taken after
the unconditional form failed.** That is the garden of forking paths, and the only things
that keep it honest are that the conditioners are **specified by the published paper and
not chosen by me**, that they are committed here before the code, and that every look is
counted in the ledger. If I had picked the conditioners myself after seeing t = −0.546,
this document would be worthless.

**The rule, stated so it cannot drift:** at 15:30, for each name whose session is in the
selected third, take the sign of that name's 09:30–10:00 return, enter a fixed-size
position in that direction, exit at the close. No stop — the horizon *is* the exit, which
is why this candidate is measured in basis points and correlation rather than in R.
**It therefore has no sizing rule in this system**: `risk_per_trade_pct` sizes from a
stop distance and there is no stop. Position size above is the Risk Engine's position
cap, used as a stand-in, and a real sizing rule for horizon trades is a gap this
candidate exposes rather than fills.

## Predictions

One quantity, one threshold, falsification clause first — the rule carried out of task 4,
where my wording was looser than my code for the fourth task running.

**P1 — *Falsified if* the two-way |t| of form D's correlation is ≥ 3.795.** Prediction:
it is below. Basis: the unconditional panel showed |r| ≈ 0.011 and the published
conditioning lift is 1.44× in |r|, which takes 0.011 to 0.016, not to 0.120.

**P2 — *Falsified if* the two-way |t| of form D' is ≥ 3.795.** Prediction: below. Same
basis.

**P3 — *Falsified if* the LONG and SHORT sides of whichever of D and D' scores higher
agree in sign.** Prediction: they disagree. Basis: 64% of the outcome is one common
factor, so any apparent effect is a market-timing bet and the mirror is what exposes it.

**P4 — *Falsified if* cross-sectional demeaning raises |r| for whichever of D and D'
scores higher.** Prediction: demeaning reduces it. Basis: the same 64%.

## Claims counted, and the kill criterion

**Eight claims**, enumerated rather than rounded: D's correlation and each side of its
mirror (3), D' and each side of its mirror (3), and the demeaned version of each (2).
Ledger 337 → **345**. The E|z| figure, the variance table above and the common-factor
shares carry no standard error and are descriptions, not claims.

**If P1 and P2 both hold, candidate 1 is dead** and the reason stays written beside its
name — forms A dead by measurement, B and C dead on paper, D and D' measured and below
the bar. The next candidate is **gap fade**, which task 1 moved up: required |r| 0.100
against end-of-day's 0.142, and a cost floor of 1.89× the pooled round trip rather than
the 2.79× the plan claimed, because only its entry sits in the first bar.

**If either clears, nothing is traded on it yet.** It becomes a new brain beside the
technical one under `core/signal.py`, the out-of-sample seal stays shut, and the
surviving form is re-tested on the held-out symbols and dates only when it is the last
hypothesis standing.

## Would a billion-dollar fund run this, and if so why is it still here?

**Yes, and that is the problem.** It is one trade a day in the most liquid instrument on
earth, published in the *Journal of Financial Economics* in 2018, with a free
implementation in two lines. If it still pays, it pays because the position has to be
market-sized to matter — the paper's own 4.46% a year is a fully-invested market-timing
strategy — and a fund that can take that size can also arbitrage it away. Our own answer
is worse than theirs in both directions: we cannot take market size (`max_position_pct`
is 10%), and our invisibility advantage is worth **nothing** in SPY, where size is no
barrier to anyone. Under our caps the published magnitude is worth **0.58% a year**
(SPY alone) to **1.69% a year** (the panel, uncapped). The honest reading is that this
candidate was always going to be tested for completeness rather than hope.

## What this document cannot establish

- Every number is **in-sample** and the seal is enforced in code (`_assert_sealed`
  raises on a held-out symbol or a sealed date). Nothing here touches 2026 or the 16
  held-out names.
- The published magnitude is from **1993–2013 on SPY**. Using it as the effect size our
  sample should show assumes it is stable across two decades and transfers from SPY to a
  31-name panel. Both assumptions are doing real work in the table above and neither is
  tested here.
- `E|z| = 0.693` is measured on this panel's signal distribution; it would differ on
  another universe.
- The economic column assumes a fixed-size position at the Risk Engine's cap and no
  compounding, and it ignores the overnight and financing effects a 30-minute trade does
  not have. It is arithmetic on measured inputs, not a portfolio simulation.
- **The cost model's own uncertainty is a meaningful share of this candidate's margin.**
  At 1.76bp against a gross of a few basis points, a 20% error in the spread table moves
  the net by more than a third. Task 1 said this in one line and it is the reason this
  candidate was conditional on task 2 in the first place.

---

# Result: candidate 1 is dead, in all four forms

Measured by `analysis/candidates.py`, written after this document was committed in
`4749ea8`. Ledger 337 → **345**, Šidák bar **3.793**, expected best by luck 2.939.

| form | n | days | \|r\| | need | two-way t | gross | net | |
|---|---|---|---|---|---|---|---|---|
| **D** top-third RANGE days | 10,990 | 355 | **0.0252** | 0.1195 | **−0.80** | −1.03bp | −2.79bp | below the bar |
| … market-neutral | 10,990 | 355 | 0.0080 | 0.1083 | +0.28 | +0.17bp | −1.59bp | below the bar |
| **D'** top-third VOLUME days | 10,990 | 355 | **0.0246** | 0.1323 | **−0.71** | −0.61bp | −2.37bp | below the bar |
| … market-neutral | 10,990 | 355 | 0.0021 | 0.1007 | −0.08 | +0.25bp | −1.51bp | below the bar |

**All four predictions held.** P1 and P2: neither conditioned form clears 3.793 — they
come in at 0.80 and 0.71, which is below even the 2.939 an empty search of 345 looks
returns by luck. P3: the mirror disagrees in sign on both, **LONG −3.46bp against SHORT
+1.52bp** on high-range days and −2.35 against +1.18 on high-volume days. P4: demeaning
cuts |r| from 0.0252 to 0.0080 and from 0.0246 to 0.0021.

**The sign is negative in both live forms.** What little is there is intraday *reversal*,
not momentum — and at |t| under 1 it is nothing at all. And the mirror says what the
structure really is: both sides imply a **negative mean last half hour** (−3.46bp after
an up first half hour, −1.52bp after a down one), so this is a drift with a sign attached
rather than a signal. The published effect is positive momentum; our sample shows a
negative drift.

**Form D was powered to see the published magnitude and did not.** Its requirement is
0.1195 against a published 0.126, so the published effect would have cleared our bar
here by 5% — and the measured |r| is 0.0252, five times too small. D' needed 0.1323,
marginally more than 0.126, so D' alone would have been under-powered; D was not.

**One prediction's reasoning was wrong even though the prediction held.** P1's stated
basis was that the published conditioning lift (1.44× in |r|) would take our
unconditional 0.011 to about 0.016. Measured, conditioning takes it to **0.025** — a
lift of 2.3×, *larger* than the paper's own and larger than I allowed for. The lift is
real; it is simply irrelevant at this magnitude. Reported because the prediction being
right for a partly wrong reason is the kind of thing that otherwise goes unnoticed.

**And one claim of mine was too strong, caught by a test I wrote to pin it.** I first
wrote that on a demeaned panel the two mirror sides are "identically equal by
construction". They are not: the two sides hold different numbers of rows, so the exact
identity is *mean × count*, and the sides come out 3% apart in the test fixture. What is
true — and what the report now says — is that demeaning forces both sides to **share a
sign**, so `reads_as_beta` is structurally `False` there whatever the data says. It is a
guard that cannot fire, and the first draft of the report printed it beside the real
mirror where its agreement read as reassurance.

**Two of the project's own guards caught this module**, as they caught task 1's first
draft: `tests/test_no_magic_numbers.py` on `BASIS_POINTS` and on the published 0.016.
The 0.016 was *not* moved to config, on walk-forward's precedent — a pre-registered
number that can be edited without a commit is not pre-registered, so it sits in
`DEFINITIONAL` with that reason while `condition_thirds = 3`, which is a real
definition of the published split, went into `[power]`.

## What is dead, and why, written beside its name

- **A, panel unconditional** — dead by measurement. Powered three times over for the
  published magnitude; observed |r| ≈ 0.011, twelve times too small, negative.
- **B, SPY alone (the published form)** — dead on paper for want of days: 1,874 sessions
  needed against 1,064 held. The route out is named and priced (SIP 5Min reaches 2016)
  and **declined**, because it buys a 0.58%-a-year strategy at our 10% position cap.
- **C, market-neutral** — dead on paper: at our own statistical bar it loses 0.56bp a
  trade, because demeaning cuts sd(outcome) 35.4 → 23.2bp while the cost stays 1.76bp.
- **D and D', the paper's conditioned forms** — measured, |t| 0.80 and 0.71, below the
  bar and below luck, with the mirror reading beta on both.

**Nothing was applied anywhere.** The out-of-sample seal is untouched: no held-out symbol
and no 2026 date reached any of this, and `power._assert_sealed` raises rather than
trusting that. `[history].symbols` is unchanged.

**Next is gap fade**, which task 1 moved up a place: required |r| **0.100** against
end-of-day's 0.142, and a cost floor of **1.89×** the pooled round trip rather than the
2.79× the plan claimed, because only its entry sits in the first bar.
