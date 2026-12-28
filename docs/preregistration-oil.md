# Pre-registration: weekly US crude oil stocks

Registered: 2026-12-28, before any oil forecast or backtest was run.
Part of `docs/preregistration-forecasts.md` ("official economic events") and the
same method as `docs/preregistration-claims.md`: written plan, one backtest with a
gate, live forecasts kept as they were, scored afterwards. Changes only as dated
amendments.

## What this covers, and what it never covers

- **Covers:** one official US weekly figure: commercial crude oil stocks (excluding
  the Strategic Petroleum Reserve), in thousand barrels, published by the U.S. Energy
  Information Administration (EIA) in the Weekly Petroleum Status Report, for weeks
  ending on a Friday.
- **Never covers:** the price of oil, gasoline or any other commodity, stock, bond,
  currency or crypto asset, or anything that could be read as advice to buy or sell
  one. A stock of barrels is a physical quantity, not a price. Every page says it is a
  statistical forecast, not advice.

## Data

- EIA's historical weekly series `WCESTUS1` (weekly U.S. ending stocks excluding SPR of
  crude oil), the file `https://www.eia.gov/dnav/pet/hist_xls/WCESTUS1w.xls`. EIA data
  are works of the US government, free to use; the credit line "Data: U.S. Energy
  Information Administration." goes on every page and is not an endorsement.
- A compact copy of the weeks is kept in `data/econ/oil.json`. The check against the
  published figure: EIA said that for the week ending 2026-07-17 commercial crude stocks
  were 411.7 million barrels; our copy for that week is compared with it (a difference of
  more than 0.1 million barrels stops the plan).
- Past figures are as they stand in the file now (revised); a live forecast is scored
  against the file as it stands when the week appears. This difference is a known
  limitation and is stated on every page.

## The question

For a week `T` (ending on a Friday): will commercial crude oil stocks at the end of `T`
be **higher or lower** than at the end of the week before (a build or a draw)? Equal
figures are not expected; if they occur the week is not scored.

## The model (fixed)

Stocks follow the calendar (refinery maintenance, the driving season, the heating season),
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
  seed 20261229.
- **Gate:** the model goes live only if the upper end of the 95% interval of the gap is
  below zero. A failed gate is reported and nothing is tuned afterwards.
- A calibration table by chance bin (Wilson 95% interval; fewer than 30 cases reads "too
  few") is reported with the result.
- Stated before the run: the figure is not seasonally adjusted, the model knows the
  calendar and the baselines do not, so a pass would mean "the calendar matters", not that
  the model sees the oil market. The weekly test cases within a year are not independent.

## Live

If the gate is passed, the live rules are set in an amendment written before any live
forecast, in the way of `docs/preregistration-claims.md` Amendment 3: a forecast made at
least five days before the week ends and so before EIA publishes it, kept as made and
never edited. The first verdict is said only after at least 30 scored forecasts.

## Amendments

### Amendment 1 (2026-12-28): what the data showed, before any backtest

The data were fetched once (`oil-data` workflow). Not a result of the model, only of the file:

- 2,308 weeks, ending 1982-08-20 to 2026-12-18, Fridays only.
- The check against EIA's published figure: for the week ending 2026-07-17 our copy is
  411,675 thousand barrels, EIA said 411.7 million (within the 0.1 million allowed), and the
  change from the week before, 2,010, matches the 2.0 million EIA reported.
- Four weeks are missing, all in 1982 to 1983, and one pair of weeks has equal figures. So
  that nothing is guessed: a week whose previous week is missing has no change and is
  neither scored nor used as evidence; equal weeks likewise.
- Evidence years start in 1983: "the `Y` most recent earlier years" means among the years
  1983 and later, fewer than `Y` if there are not that many (2000 has 17).
- The weekly gap in the test is `(p - o)^2` of the model minus `(B - o)^2` of B, and the
  calibration table is on the chance of **higher**.

### Amendment 2 (2026-12-28): the backtest, run once, and it passed its gate

Run once, with the plan as written (and Amendment 1): training 2000 to 2014 (781 weeks),
test 2015 to 2025 (574 weeks).

- Chosen setting: `Y` = 10, `a` = 2.
- Mean Brier score on the test weeks: model 0.2292, B (training share of higher weeks,
  54.2%) 0.2522, half 0.2500. The gap to B is -0.0229, 95% interval -0.0369 to -0.0088: it
  is entirely below zero, so **the gate is passed**.
- The model called the direction of the week (build or draw) right in 59% of the test
  weeks. In the calibration table, no chance bin with at least 30 cases read "above its
  chance"; two read "below its chance" (the chance bins 0.4 and 0.5, which hold 190 weeks:
  there the weeks went up less often than the model said).

**What this does and does not say.** The gain is small: against always saying 50% the model
is 0.021 better, against B 0.023, and a model right 59% of the time is a weak forecaster,
not a strong one. The figure is not seasonally adjusted and the model knows the calendar, so
beating B and half says "the calendar matters", not "this model sees the oil market". No
baseline that knows the calendar in another way was planned, so none was run. The weekly test
cases within a year are not independent, so the interval is probably narrower than it should
be. All of this is written on every page. Nothing was changed after seeing the result.
