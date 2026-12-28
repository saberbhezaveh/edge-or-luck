# Pre-registration: weekly US continued jobless claims

Registered: 2026-12-28, after the data were fetched and checked, before any continued-claims forecast or backtest was run.
Part of `docs/preregistration-forecasts.md` ("official economic events") and the
same method as `docs/preregistration-claims.md` and `docs/preregistration-diesel.md`: written plan, one backtest with a
gate, live forecasts kept as they were, scored afterwards. Changes only as dated
amendments.

## What this covers, and what it never covers

- **Covers:** one official US weekly figure: continued weeks claimed (people still
  claiming unemployment benefits under state programs, a count of people, not seasonally
  adjusted), published by the U.S. Department of Labor, Employment and Training
  Administration (DOL), summed over the 53 reporting jurisdictions.
- **Never covers:** a price, a stock, a bond, a currency or a crypto asset, or anything
  that could be read as advice to buy or sell one. Every page says it is a statistical
  forecast, not advice.

## Data

- DOL's weekly claims file `https://oui.doleta.gov/unemploy/csv/ar539.csv` (the same file as
  initial claims). The figure is column `c8` (continued weeks claimed), summed over the 53
  jurisdictions. DOL data are works of the US government, free to use; the credit line "Data:
  U.S. Department of Labor, Employment and Training Administration." goes on every page and
  is not an endorsement.
- **The week.** A row's `rptdate` is the week the claims were filed; the continued weeks
  claimed in it reflect the week before. Each figure is therefore keyed to its `rptdate`
  minus 7 days (a Saturday), the week DOL itself calls the week of insured unemployment.
- A compact copy of the weeks is kept in `data/econ/continued.json`. The check against
  DOL's printed advance figure: for the week ending 2026-12-05 DOL printed 1,658,055 insured
  unemployed under state programs; our sum for that week must be within 2% of it, or the plan
  stops (a file keyed one week off is off by more than that).
- Past figures are as they stand in the file now (revised); a live forecast is scored
  against the file as it stands when the week appears. This difference is a known
  limitation and is stated on every page.

## The question

For a week `T` (ending on a Saturday): will continued claims in `T` be **higher or lower**
than in the week before? Equal figures are not expected; if they occur the week is not scored.

## The model (fixed)

Continued claims follow the calendar (winter layoffs, the school year, the start of
quarters, holidays), so the model asks what happened in the same week of earlier years. For
a target week ending on date `D`:

- Look at the `Y` most recent earlier years (1987 or later; **2020 and 2021 are left out as
  evidence**, because the pandemic broke the pattern). In each, take the week whose ending
  date is nearest to the same month and day as `D`, and ask whether its figure was higher
  than the week before it.
- With `u` such years higher out of `n`, the chance of **higher** is
  `p = (u + a) / (n + 2a)`; the chance of **lower** is `1 - p`.
- `Y` in (5, 10, 15) and `a` in (0.5, 1, 2). Nothing else is chosen.

Baselines: **B** is the share of weeks that were higher in the training years, used as the
chance of higher for every week; **half** is 50% every week.

## Test

- Burn-in 1987 to 1999 (only evidence), training 2000 to 2014 (chooses `Y` and `a` by the
  lowest mean Brier score, ties to the smaller `Y`, then the smaller `a`), test 2015 to
  2025 (weeks by the year of `D`; 2020 and 2021 are **kept in the test**, as in the initial
  claims test, so the model is scored through the pandemic too). The test is run once, with
  the setting chosen on training.
- Score: Brier score for the two outcomes (`(p - o)^2`, `o` is 1 if higher). Gap = model
  minus B on every test week, with a 95% interval from 2000 resamples of the weekly gaps,
  seed 20270102.
- **Gate:** the model goes live only if the upper end of the 95% interval of the gap is
  below zero. A failed gate is reported and nothing is tuned afterwards.
- A calibration table by chance bin (Wilson 95% interval; fewer than 30 cases reads "too
  few") is reported with the result.
- Stated before the run: the figure is not seasonally adjusted, the model knows the
  calendar and the baselines do not, so a pass would mean "the calendar matters", not that
  the model sees the labour market. The weekly test cases within a year are not independent.
  Continued claims move slowly week to week, so the weeks are strongly related.

## Live

If the gate is passed, the live rules are set in an amendment written before any live
forecast, in the way of `docs/preregistration-diesel.md` Amendment 3: a forecast made at
least five days before the week ends and so before DOL publishes it, kept as made and
never edited. The first verdict is said only after at least 30 scored forecasts.

## Amendments

### Amendment 1 (2026-12-28): what the data showed, before any backtest

The data were fetched once (`weekly-data` workflow). Not a result of the model, only of the file:

- 2,100 weeks, ending 1986-02-15 to 2026-12-05, Saturdays only; no two consecutive equal figures.
- The check against DOL's printed advance figure: for the week ending 2026-12-05 our sum
  is 1,634,644 against 1,658,055 printed (-1.4%, a normal difference: the printed number is
  an advance figure and our sum is of the file as it stands); for 2026-11-28, 1,744,616
  against 1,762,620 printed (-1.0%). The weeks are keyed as planned.
- 30 weeks are missing, all in 1986 to 1988 (11, 16 and 3), none after. So that nothing is
  guessed: a week whose previous week is missing has no change and is neither scored nor
  used as evidence.
- Evidence years start in 1987: "the `Y` most recent earlier years" means among the years
  1987 and later, fewer than `Y` if there are not that many (2000 has 13), with 2020 and 2021 left out.
- The weekly gap in the test is `(p - o)^2` of the model minus `(B - o)^2` of B, and the
  calibration table is on the chance of **higher**.
- The model and the test are run by the shared engine `analysis/directory/weekly.py`.

### Amendment 2 (2026-12-28): the backtest, run once, and it passed its gate

Run once, with the plan as written (and Amendment 1): training 2000 to 2014 (783 weeks),
test 2015 to 2025 (574 weeks, 2020 and 2021 included).

- Chosen setting: `Y` = 15, `a` = 0.5 (the largest `Y` and the smallest `a`: the best
  setting sat at the edge of the grid, which is reported here and not extended).
- Mean Brier score on the test weeks: model 0.1487, B (training share of higher weeks,
  39.0%) 0.2349, half 0.2500. The gap to B is -0.0861, 95% interval -0.1027 to -0.0695: it
  is entirely below zero, so **the gate is passed**.
- The model called the direction of the week (higher or lower) right in 79% of the test
  weeks. In the calibration table, no chance bin with at least 30 cases read "above its
  chance"; one read "below its chance" (the bin 0.9, 42 weeks: the model said about 95%
  higher, 86% were higher).

**What this does and does not say.** Continued claims follow a strong yearly pattern, and
the model knows the calendar while the baselines do not, so this says "the calendar matters"
here, not that the model sees the labour market. No baseline that knows the calendar in
another way was planned, so none was run. The weekly test cases within a year are not
independent, so the interval is probably narrower than it should be. All of this is written
on every page. Nothing was changed after seeing the result.

### Amendment 3 (2026-12-28): the live rules, written before any live forecast

The gate was passed (Amendment 2). The model is frozen as chosen: `Y` = 15, `a` = 0.5.

- A daily run reads the DOL file fresh (in memory; only our own forecasts and the figures we
  score against are kept). On a run date `t` it forecasts the week ending on the first
  Saturday on or after `t + 5 days`, if that week has no forecast: the chance that its
  continued claims are **higher** than the week before. So a forecast is made at least five
  days before the week ends, and always before DOL publishes the figure (about two weeks
  after the week ends).
- If the latest week in the file is more than 28 days old, nothing is forecast.
- A forecast is never changed. When the week and the week before it are both in the file,
  the forecast is scored (higher or lower, from the file as it then stands); equal figures
  are not scored. The model is scored with the Brier score against B (the training share,
  39.0%) and half.
- The verdict (model vs B on the scored forecasts, with a 95% bootstrap interval) is said
  only after at least 30 scored forecasts. Until then every page says "n of 30 scored".
- Posts are said on Saturdays only (a forecast and a result), with the picture of each; the
  first forecast of this series is said the day it is made.
- Every page repeats the limit of Amendment 2.
