# Pre-registration: weekly US natural gas storage, against its usual change

Registered: 2026-12-28, after the data were fetched and checked, before any model
or backtest was run. Part of `docs/preregistration-forecasts.md` ("official economic
events") and the same method as `docs/preregistration-claims.md` and
`docs/preregistration-oil.md`: written plan, one backtest with a gate, live
forecasts kept as they were, scored afterwards. Changes only as dated amendments.

## What this covers, and what it never covers

- **Covers:** one official US weekly figure: working gas in underground storage,
  Lower 48 states, in billion cubic feet (Bcf), published by the U.S. Energy
  Information Administration (EIA) in the Weekly Natural Gas Storage Report, for weeks
  ending on a Friday.
- **Never covers:** the price of natural gas or of any other commodity, stock, bond,
  currency or crypto asset, or anything that could be read as advice to buy or sell
  one. A stock of gas is a physical quantity, not a price. Every page says it is a
  statistical forecast, not advice.

## Why the question is not "up or down"

Storage rises in summer and falls in winter, so "will it rise?" is answered by the
calendar and would be a cheap forecast. The question is instead whether the week's
change is above or below the **usual change for that week**, which takes the season
away and leaves the part that is not the calendar.

## Data

- EIA's weekly series `NW2_EPG0_SWO_R48_BCF`, the file
  `https://www.eia.gov/dnav/ng/hist_xls/NW2_EPG0_SWO_R48_BCFw.xls` (with
  `WGTSTUS1w.xls` as a second address). EIA data are works of the US government; the
  credit line "Data: U.S. Energy Information Administration." goes on every page and is
  not an endorsement.
- A compact copy of the weeks is kept in `data/econ/gas.json`: 886 weeks, ending
  2010-01-01 to 2026-12-18, Fridays, none missing. The check against EIA's published
  figures: for the week ending 2026-12-18 EIA said 3,655 Bcf, for 2026-12-11 3,756 Bcf,
  a change of -101; our copy says the same.
- Past figures are as they stand in the file now (revised); a live forecast is scored
  against the file as it stands when the week appears. This difference is a known
  limitation and is stated on every page.

## The definitions

- **Change** `c` of a week: its stocks minus the stocks of the week before.
- **Usual change** `n` of a week ending on date `D`: the mean of `c` for the same week
  of each of the 5 calendar years before the year of `D` (the week ending nearest to the
  same month and day; all 5 must exist, so the first usual change is for 2015).
- **Deviation** `d = c - n`. **Outcome** `o` is 1 if `d > 0` (the week built more, or
  drew less, than usual) and 0 if `d < 0`. A week with `d = 0` is not scored.

## The question

For a week `T` (ending on a Friday): will the change of `T` be **above or below** its
usual change? The forecast is made once the week `L = T - 14 days` is published, which
is before `T` ends, so it is made at least five days before `T` ends and always before
EIA publishes `T`.

## The model (fixed)

- The predictor `x` is the mean of the deviations `d` of the `M` weeks ending with `L`
  (all `M` must exist).
- From the earlier cases (a case is a week `T'` for which `x` and `o` exist and `T'`
  is published at the time of the forecast; cases start in 2015), count `n_pos` cases
  with `x > 0` and `u_pos` of them with `o = 1`, and `n_neg` cases with `x < 0` and
  `u_neg` of them with `o = 1`.
- The chance of **above** is `p = (u_pos + a) / (n_pos + 2a)` if `x > 0`, and
  `p = (u_neg + a) / (n_neg + 2a)` if `x < 0`; if `x = 0` it is 0.5.
- `M` in (1, 2, 4) and `a` in (0.5, 1, 2). Nothing else is chosen.

Baselines: **B** is the share of weeks that were above in the training years, used as
the chance of above for every week; **half** is 50% every week.

## Test

- Burn-in 2015 (cases only), training 2016 to 2020 (chooses `M` and `a` by the lowest
  mean Brier score, ties to the smaller `M`, then the smaller `a`), test 2021 to 2025
  (weeks by the year of `T`). The test is run once, with the setting chosen on training.
- Score: Brier score for the two outcomes (`(p - o)^2`). Gap = model minus B on every
  test week, with a 95% interval from 2000 resamples of the weekly gaps, seed
  20261230.
- **Gate:** the model goes live only if the upper end of the 95% interval of the gap is
  below zero. A failed gate is reported and nothing is tuned afterwards.
- A calibration table by chance bin (Wilson 95% interval; fewer than 30 cases reads "too
  few") is reported with the result.
- Stated before the run: the test is 260 weeks, so the interval is wide, and the weekly
  cases are not independent. A failure is a likely result, not a surprise: whether this
  week's weather-driven surprise carries over two weeks later is weak. It would be
  reported as a study.

## Live

If the gate is passed, the live rules are set in an amendment written before any live
forecast, in the way of `docs/preregistration-claims.md` Amendment 3. The first verdict
is said only after at least 30 scored forecasts.

## Amendments

### Amendment 1 (2026-12-28): the backtest, run once, and it did not pass its gate

Run once, with the plan as written: training 2016 to 2020 (261 weeks), test 2021 to 2025
(259 weeks).

- Chosen setting: `M` = 4, `a` = 2 (the largest of each; on training the lower score
  improved as both grew, so the best setting sat at the edge of the grid, which is
  reported here and not extended).
- Mean Brier score on the test weeks: model 0.2535, B (training share of weeks above
  usual, 49.0%) 0.2498, half 0.2500. The gap to B is +0.0037, 95% interval -0.0067 to
  +0.0137: it crosses zero and its centre is on the wrong side, so **it did not pass**.
- The model called the direction right in 53% of the test weeks, in a range of chances
  that stayed between 0.4 and 0.7 (no chance bin with at least 30 cases read "above its
  chance"; the 0.6 bin read "below its chance": the weeks there went above usual less
  often than the model said).

By the rule written in advance, **nothing is forecast live.** Nothing was changed after
seeing the result. The honest reading is that, once the season is taken away, whether a
week's storage change is above its usual change two weeks after a surprise is not
something this simple rule could tell from chance. Any new model would be a new
pre-registration, and the test weeks used here would then no longer be untouched.

### Amendment 2 (2026-12-28): a wrong second address is removed

The "Data" section above named `WGTSTUS1w.xls` as a second address for the gas file. That
address is EIA's **gasoline** stocks file, not natural gas. It was never used (the first
address answered, and the check against EIA's printed figures would have refused it). It is
removed from the code; the data, the backtest and its result are unchanged.
