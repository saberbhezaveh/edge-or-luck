# Pre-registration: weekly jobless claims

Registered: 2026-12-28, before any claims forecast or backtest was run.
Part of `docs/preregistration-forecasts.md` ("official economic events") and the
same method as `docs/preregistration-econ.md`: written plan, one backtest with a
gate, live forecasts kept as they were, scored afterwards. Changes only as dated
amendments.

## What this covers, and what it never covers

- **Covers:** one official US weekly figure: the number of initial claims for
  unemployment insurance, not seasonally adjusted, summed over the 50 states, the
  District of Columbia, Puerto Rico and the Virgin Islands (53 reporting
  jurisdictions).
- **Never covers:** the price of any stock, bond, currency, commodity or crypto
  asset, or anything that could be read as advice to buy or sell one. Every page
  says it is a statistical forecast, not advice.

## Data

- U.S. Department of Labor, Employment and Training Administration, ETA 539
  weekly claims file `https://oui.doleta.gov/unemploy/csv/ar539.csv`: one row per
  jurisdiction and week. The week ending (Saturday) is `rptdate`; initial claims
  are column `c3`. Works of the US government; the credit line "Data: U.S.
  Department of Labor, Employment and Training Administration." goes on every page
  and is not an endorsement.
- A week is kept only if all 53 jurisdictions are in the file for it; its figure is
  the sum of `c3`. A compact copy is kept in `data/econ/claims.json`. The check
  against the published figure: the sum for the week ending 2026-12-05 is compared
  with the advance not-seasonally-adjusted figure DOL printed for it (264,267); a
  small difference after revision is expected, a large one stops the plan.
- Past figures are as they stand in the file now (revised); a live forecast is
  scored against the figure as first seen by our run when the week appears. This
  difference is a known limitation and is stated on every page.

## The question

For a week `W` (ending on a Saturday): will the initial claims of the week after it,
`W + 7 days`, be **higher or lower** than those of `W`? A forecast is made once
the figure for `W` is in the file, before the figure for `W + 7 days` is published,
and is resolved when that figure appears. Equal figures are not expected; if they
occur the week is not scored.

## The model (fixed)

Claims have a strong calendar pattern, so the model asks what happened in the same
week of earlier years. For a target week ending on date `D`:

- Look at the `Y` most recent earlier years that are not 2020 or 2021 (the
  pandemic years, left out as evidence). In each, take the week whose ending date
  is nearest to the same month and day as `D`, and ask whether its claims were
  higher than the week before it.
- With `u` such years higher out of `n`, the chance of **higher** is
  `p = (u + a) / (n + 2a)`; the chance of **lower** is `1 - p`.
- `Y` in (5, 10, 15) and `a` in (0.5, 1, 2). Nothing else is chosen.

Baselines: **B** is the share of weeks that were higher in the training years,
used as the chance of higher for every week; **half** is 50% every week.

## Test

- Burn-in 1987 to 1999 (only evidence), training 2000 to 2014 (chooses `Y` and `a`
  by the lowest mean Brier score, ties to the smaller `Y`, then the smaller `a`),
  test 2015 to 2025 (weeks by the year of `D`). The test is run once, with the
  setting chosen on training; the test weeks include 2020 and 2021.
- Score: Brier score for the two outcomes (`(p - o)^2`, `o` is 1 if higher).
  Gap = model minus B on every test week, with a 95% interval from `BOOTSTRAP`
  (2000 resamples) of the weekly gaps, seed 20261228.
- **Gate:** the model goes live only if the upper end of the 95% interval of the gap
  is below zero. A failed gate is reported and nothing is tuned afterwards.
- A calibration table by chance bin (Wilson 95% interval; fewer than 30 cases
  reads "too few") is reported with the result.

## Live

If the gate is passed, a forecast is made each week as above, with its own page,
kept as made and never edited. The first verdict (model vs B on the scored
forecasts, with its interval) is said only after at least 30 resolved forecasts.

## Amendments

### Amendment 1 (2026-12-28): what the data showed, before any backtest

The data were fetched once (`claims-data` workflow). Not a result of the model, only
of the file:

- 2,100 weeks, ending 1986-02-22 to 2026-12-12, each with all 53 jurisdictions.
- The check against DOL's printed advance figure: for the week ending 2026-12-05
  our sum is 265,613 against 264,267 printed (+0.51%, a normal later revision); for
  2026-11-28, 181,457 against 182,092 (-0.35%). The week ending 2020-03-21, 2,912,512,
  also matches the well-known jump. The week ending is `rptdate`, as planned.
- Weeks are missing in 1986 to 1988 and not after (the gaps are weeks in which a
  jurisdiction is absent). So that nothing is guessed: a week whose previous week
  is missing has no change and is neither scored nor used as evidence.
- Evidence years start in 1987: "the `Y` most recent earlier years" means among the
  years 1987 and later, fewer than `Y` if there are not that many (2000 has 13).
- The weekly gap in the test is `(p - o)^2` of the model minus `(B - o)^2` of B,
  and the calibration table is on the chance of **higher**.

### Amendment 2 (2026-12-28): the backtest, run once, and it passed its gate

Run once, with the plan as written (and Amendment 1): training 2000 to 2014 (783 weeks),
test 2015 to 2025 (574 weeks, 2020 and 2021 included).

- Chosen setting: `Y` = 15, `a` = 0.5.
- Mean Brier score on the test weeks: model 0.1493, B (training share of higher
  weeks, 48.7%) 0.2489, half 0.2500. The gap to B is -0.0996, 95% interval -0.1140
  to -0.0831: it is entirely below zero, so **the gate is passed**.
- The model called the direction of the week (higher or lower) right in 79% of the
  test weeks. In the calibration table, no chance bin with at least 30 cases read
  "above its chance"; two read "below its chance" (the chance bins 0.2 and 0.3: the
  model gave lower chances of "higher" than the weeks showed).

**What this does and does not say.** The figure is not seasonally adjusted, and claims
follow the calendar (holidays, school years, the start of quarters). The model
knows the calendar and B and half do not, so beating them says "the calendar
matters", not "this model sees the economy". No baseline that knows the calendar
in another way (for example last year's change in the same week) was planned, so none
was run; any later comparison to one would be a new amendment. The weekly test cases
within a year are not independent, so the interval is probably narrower than it should
be. Both are written on every page. Nothing was changed after seeing the result.

### Amendment 3 (2026-12-28): the live rules, written before any live forecast

The gate was passed (Amendment 2). The model is frozen as chosen: `Y` = 15, `a` = 0.5.

A first draft of this amendment forecast the week after the latest week in the file.
The file turned out to lag the Department of Labor's own Thursday release by about
nine to eleven days, so that week would already have been published when we forecast
it. That draft was dropped before any live forecast existed. The model does not need
last week's figure (it uses only the same week of earlier years), so the forecast is
made ahead instead:

- A daily run reads the ETA 539 file fresh (in memory; only our own forecasts and the
  figures we score against are kept). On a run date `t` it forecasts the week
  ending on the first Saturday on or after `t + 5 days`, if that week has no
  forecast: the chance that its claims are **higher** than the week before. So a
  forecast is made at least five days before the week ends, and always before DOL
  publishes the figure (the Thursday after the week ends).
- If the latest week in the file is more than 28 days old, nothing is forecast.
- A forecast is never changed. When the week and the week before it are both in the
  file, the forecast is scored (higher or lower, from the file as it then stands); equal
  figures are not scored. The model is scored with the Brier score against B (the
  training share, 48.7%) and half.
- The verdict (model vs B on the scored forecasts, with a 95% bootstrap interval)
  is said only after at least 30 scored forecasts. Until then every page says "n of
  30 scored".
- Every page repeats the limit of Amendment 2: the figure is not seasonally
  adjusted, the model knows the calendar, and beating B does not mean the model sees the
  economy.
