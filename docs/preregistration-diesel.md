# Pre-registration: weekly US distillate fuel oil stocks (diesel and heating oil)

Registered: 2026-12-28, after the data were fetched and checked, before any diesel forecast or backtest was run.
Part of `docs/preregistration-forecasts.md` ("official economic events") and the
same method as `docs/preregistration-claims.md`: written plan, one backtest with a
gate, live forecasts kept as they were, scored afterwards. Changes only as dated
amendments.

## What this covers, and what it never covers

- **Covers:** one official US weekly figure: distillate fuel oil stocks (diesel and
  heating oil, all sulfur grades), in thousand barrels, published by the U.S. Energy
  Information Administration (EIA) in the Weekly Petroleum Status Report, for weeks
  ending on a Friday.
- **Never covers:** the price of diesel, oil or any other commodity, stock, bond,
  currency or crypto asset, or anything that could be read as advice to buy or sell
  one. A stock of barrels is a physical quantity, not a price. Every page says it is a
  statistical forecast, not advice.

## Data

- EIA's historical weekly series `WDISTUS1` (weekly U.S. ending stocks of distillate
  fuel oil), the file `https://www.eia.gov/dnav/pet/hist_xls/WDISTUS1w.xls`. EIA data
  are works of the US government, free to use; the credit line "Data: U.S. Energy
  Information Administration." goes on every page and is not an endorsement.
- A compact copy of the weeks is kept in `data/econ/diesel.json`. The check against the
  published figures: EIA said that for the week ending 2026-12-18 distillate stocks were
  115 million barrels, up 1.7 million; our copy for that week and its change are compared
  with them (a difference of more than 0.3 million barrels in the level, or more than 0.1
  million in the change, stops the plan).
- Past figures are as they stand in the file now (revised); a live forecast is scored
  against the file as it stands when the week appears. This difference is a known
  limitation and is stated on every page.

## The question

For a week `T` (ending on a Friday): will distillate fuel oil stocks at the end of `T`
be **higher or lower** than at the end of the week before (a build or a draw)? Equal
figures are not expected; if they occur the week is not scored.

## The model (fixed)

Stocks follow the calendar (the heating season, the harvest, refinery maintenance),
so the model asks what happened in the same week of earlier years. For a target week
ending on date `D`:

- Look at the `Y` most recent earlier years (1983 or later; no year is left out). In each,
  take the week whose ending date is nearest to the same month and day as `D`, and ask
  whether its stocks were higher than the week before it.
- With `u` such years higher out of `n`, the chance of **higher** is
  `p = (u + a) / (n + 2a)`; the chance of **lower** is `1 - p`.
- `Y` in (5, 10, 15) and `a` in (0.5, 1, 2). Nothing else is chosen.

Baselines: **B** is the share of weeks that were higher in the training years, used as the
chance of higher for every week; **half** is 50% every week.

## Test

- Burn-in 1983 to 1999 (only evidence), training 2000 to 2014 (chooses `Y` and `a` by the
  lowest mean Brier score, ties to the smaller `Y`, then the smaller `a`), test 2015 to
  2025 (weeks by the year of `D`). The test is run once, with the setting chosen on training.
- Score: Brier score for the two outcomes (`(p - o)^2`, `o` is 1 if higher). Gap = model
  minus B on every test week, with a 95% interval from 2000 resamples of the weekly gaps,
  seed 20270101.
- **Gate:** the model goes live only if the upper end of the 95% interval of the gap is
  below zero. A failed gate is reported and nothing is tuned afterwards.
- A calibration table by chance bin (Wilson 95% interval; fewer than 30 cases reads "too
  few") is reported with the result.
- Stated before the run: the figure is not seasonally adjusted, the model knows the
  calendar and the baselines do not, so a pass would mean "the calendar matters", not that
  the model sees the diesel market. The weekly test cases within a year are not independent.

## Live

If the gate is passed, the live rules are set in an amendment written before any live
forecast, in the way of `docs/preregistration-claims.md` Amendment 3: a forecast made at
least five days before the week ends and so before EIA publishes it, kept as made and
never edited. The first verdict is said only after at least 30 scored forecasts.

## Amendments

### Amendment 1 (2026-12-28): what the data showed, before any backtest

The data were fetched once (`weekly-data` workflow). Not a result of the model, only of the file:

- 2,308 weeks, ending 1982-08-20 to 2026-12-18, Fridays only; no two consecutive equal figures.
- The check against EIA's published figures: for the week ending 2026-12-18 our copy is
  115,001 thousand barrels, EIA said 115 million, and the change from the week before,
  +1,661, matches the +1.7 million EIA reported.
- Six weeks are missing, all in 1982 to 1983 (the gaps after 1982-08-27, 1983-04-15,
  1983-04-29 and 1983-05-20). So that nothing is guessed: a week whose previous week is
  missing has no change and is neither scored nor used as evidence.
- Evidence years start in 1983: "the `Y` most recent earlier years" means among the years
  1983 and later, fewer than `Y` if there are not that many (2000 has 17).
- The weekly gap in the test is `(p - o)^2` of the model minus `(B - o)^2` of B, and the
  calibration table is on the chance of **higher**.
- Stated before the run, as for crude oil and gasoline: not seasonally adjusted, the model
  knows the calendar, the baselines do not, and the weekly test cases are not independent.
- The model and the test are run by the shared engine `analysis/directory/weekly.py`, which
  was checked to give the same backtest, forecasts and posts as the separate gasoline code.

### Amendment 2 (2026-12-28): the backtest, run once, and it passed its gate

Run once, with the plan as written (and Amendment 1): training 2000 to 2014 (782 weeks),
test 2015 to 2025 (574 weeks).

- Chosen setting: `Y` = 15, `a` = 2 (the largest of each; on training the lower score
  improved as both grew, so the best setting sat at the edge of the grid, which is reported
  here and not extended).
- Mean Brier score on the test weeks: model 0.2108, B (training share of higher weeks,
  51.9%) 0.2520, half 0.2500. The gap to B is -0.0412, 95% interval -0.0558 to -0.0269: it
  is entirely below zero, so **the gate is passed**.
- The model called the direction of the week (build or draw) right in 67% of the test
  weeks. In the calibration table, no chance bin with at least 30 cases read "above its
  chance"; one read "below its chance" (the bin 0.6, 76 weeks).

**What this does and does not say.** Distillate stocks follow a strong yearly pattern, and
the model knows the calendar while the baselines do not, so this says "the calendar matters"
here, not that the model sees the diesel market. No baseline that knows the calendar in
another way was planned, so none was run. The weekly test cases within a year are not
independent, so the interval is probably narrower than it should be. All of this is written
on every page. Nothing was changed after seeing the result.

### Amendment 3 (2026-12-28): the live rules, written before any live forecast

The gate was passed (Amendment 2). The model is frozen as chosen: `Y` = 15, `a` = 2.

- A daily run reads the EIA file fresh (in memory; only our own forecasts and the figures we
  score against are kept). On a run date `t` it forecasts the week ending on the first
  Friday on or after `t + 5 days`, if that week has no forecast: the chance that its
  stocks are **higher** than the week before. So a forecast is made at least five days
  before the week ends, and always before EIA publishes the figure (the Wednesday after).
- If the latest week in the file is more than 28 days old, nothing is forecast.
- A forecast is never changed. When the week and the week before it are both in the file,
  the forecast is scored (higher or lower, from the file as it then stands); equal figures
  are not scored. The model is scored with the Brier score against B (the training share,
  51.9%) and half.
- The verdict (model vs B on the scored forecasts, with a 95% bootstrap interval) is said
  only after at least 30 scored forecasts. Until then every page says "n of 30 scored".
- Posts are said on Saturdays only (a forecast and a result), with the picture of each.
- Every page repeats the limit of Amendment 2.
