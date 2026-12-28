# Pre-registration: weekly US gasoline stocks

Registered: 2026-12-28, after the data were fetched and checked,  before any gasoline forecast or backtest was run.
Part of `docs/preregistration-forecasts.md` ("official economic events") and the
same method as `docs/preregistration-claims.md`: written plan, one backtest with a
gate, live forecasts kept as they were, scored afterwards. Changes only as dated
amendments.

## What this covers, and what it never covers

- **Covers:** one official US weekly figure: total gasoline stocks
  (motor gasoline and blending components, in the U.S.), in thousand barrels, published by the U.S. Energy
  Information Administration (EIA) in the Weekly Petroleum Status Report, for weeks
  ending on a Friday.
- **Never covers:** the price of gasoline, oil or any other commodity, stock, bond,
  currency or crypto asset, or anything that could be read as advice to buy or sell
  one. A stock of barrels is a physical quantity, not a price. Every page says it is a
  statistical forecast, not advice.

## Data

- EIA's historical weekly series `WGTSTUS1` (weekly U.S. ending stocks of total
  gasoline), the file `https://www.eia.gov/dnav/pet/hist_xls/WGTSTUS1w.xls`. EIA data
  are works of the US government, free to use; the credit line "Data: U.S. Energy
  Information Administration." goes on every page and is not an endorsement.
- A compact copy of the weeks is kept in `data/econ/gasoline.json`. The check against the
  published figures: EIA said that for the week ending 2026-12-18 gasoline stocks were
  227.2 million barrels, up 877,000 barrels; our copy for that week and its change are
  compared with them (a difference of more than 0.1 million barrels in the level, or more
  than 2,000 barrels in the change, stops the plan).
- Past figures are as they stand in the file now (revised); a live forecast is scored
  against the file as it stands when the week appears. This difference is a known
  limitation and is stated on every page.

## The question

For a week `T` (ending on a Friday): will gasoline stocks at the end of `T`
be **higher or lower** than at the end of the week before (a build or a draw)? Equal
figures are not expected; if they occur the week is not scored.

## The model (fixed)

Stocks follow the calendar (the driving season, refinery maintenance, the switch of fuel blends),
so the model asks what happened in the same week of earlier years. For a target week
ending on date `D`:

- Look at the `Y` most recent earlier years (1990 or later; no year is left out). In each,
  take the week whose ending date is nearest to the same month and day as `D`, and ask
  whether its stocks were higher than the week before it.
- With `u` such years higher out of `n`, the chance of **higher** is
  `p = (u + a) / (n + 2a)`; the chance of **lower** is `1 - p`.
- `Y` in (5, 10, 15) and `a` in (0.5, 1, 2). Nothing else is chosen.

Baselines: **B** is the share of weeks that were higher in the training years, used as the
chance of higher for every week; **half** is 50% every week.

## Test

- Burn-in 1990 to 2004 (only evidence), training 2005 to 2014 (chooses `Y` and `a` by the
  lowest mean Brier score, ties to the smaller `Y`, then the smaller `a`), test 2015 to
  2025 (weeks by the year of `D`). The test is run once, with the setting chosen on training.
- Score: Brier score for the two outcomes (`(p - o)^2`, `o` is 1 if higher). Gap = model
  minus B on every test week, with a 95% interval from 2000 resamples of the weekly gaps,
  seed 20261231.
- **Gate:** the model goes live only if the upper end of the 95% interval of the gap is
  below zero. A failed gate is reported and nothing is tuned afterwards.
- A calibration table by chance bin (Wilson 95% interval; fewer than 30 cases reads "too
  few") is reported with the result.
- Stated before the run: the figure is not seasonally adjusted, the model knows the
  calendar and the baselines do not, so a pass would mean "the calendar matters", not that
  the model sees the gasoline market. The weekly test cases within a year are not independent.

## Live

If the gate is passed, the live rules are set in an amendment written before any live
forecast, in the way of `docs/preregistration-claims.md` Amendment 3: a forecast made at
least five days before the week ends and so before EIA publishes it, kept as made and
never edited. The first verdict is said only after at least 30 scored forecasts.

## Amendments

### Amendment 1 (2026-12-28): what the data showed, before any backtest

The data were fetched once (`gasoline-data` workflow). Not a result of the model, only of the file:

- 1,929 weeks, ending 1990-01-05 to 2026-12-18, Fridays only, none missing, no two
  consecutive equal figures.
- The check against EIA's published figures: for the week ending 2026-12-18 our copy is
  227,221 thousand barrels, EIA said 227.2 million (within the 0.1 million allowed), and the
  change from the week before, +877, matches the +877,000 EIA reported.
- Evidence years start in 1990, the first year of the file: "the `Y` most recent earlier years"
  means among the years 1990 and later, fewer than `Y` if there are not that many. Training
  starts in 2005 because the file starts in 1990 (Y = 15 needs the fifteen years 1990 to 2004).
- The weekly gap in the test is `(p - o)^2` of the model minus `(B - o)^2` of B, and the
  calibration table is on the chance of **higher**.
- Stated before the run, as for crude oil: not seasonally adjusted, the model knows the calendar,
  the baselines do not, and the weekly test cases are not independent.
