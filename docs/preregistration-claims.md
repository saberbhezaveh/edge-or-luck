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
