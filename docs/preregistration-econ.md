# Pre-registration: official economic releases

Registered: 2026-12-27, before any economic forecast or backtest was run.
Part of `docs/preregistration-forecasts.md` (Amendment 1, "official economic
events"). Same method as the football and NFL forecasts: written plan, backtest
with a gate, live forecasts kept as they were, scored afterwards. Changes only as
dated amendments.

## What this covers, and what it never covers

- **Covers:** the next monthly value of two official US statistics, published by
  the Bureau of Labor Statistics (BLS): the consumer price index (all items,
  seasonally adjusted) and the unemployment rate (seasonally adjusted).
  The weekly jobless claims and central-bank rate decisions are possible later
  additions, each only by a dated amendment with its own source check and backtest.
- **Never covers:** the price of any stock, bond, currency, commodity or crypto
  asset, or any forecast that could be read as advice to buy or sell one.
  Every page says it is a statistical forecast, not advice.

## Data

- BLS public API, version 1 (no key), series `CUSR0000SA0` (CPI-U, all items,
  seasonally adjusted, 1982-84 = 100) and `LNS14000000` (unemployment rate,
  seasonally adjusted). BLS data are in the public domain; the credit line "Data:
  U.S. Bureau of Labor Statistics." goes on every page. The credit line is not an
  endorsement by BLS.
- Monthly values from 1999. A compact copy is kept in `data/econ/bls.json`; the
  live run reads the current months fresh each day.
- Past values are as they stand now, after any later revisions (the API keeps no
  earlier versions). A live forecast is scored against the value as first seen by
  our daily run when the month appears. This difference is a known limitation of
  the backtest and is stated on every page.

## The questions

- **CPI:** the monthly change `m = round(100 * (index_t / index_(t-1) - 1), 1)`
  in per cent. Question: will the next monthly change be **lower than, the same
  as, or higher than** the previous month's? Computed from the published index; the
  figure BLS prints can in rare cases differ by 0.1 and ours is the one scored.
- **Unemployment:** the rate in per cent to one decimal. Question: will the next
  month's rate be **lower than, the same as, or higher than** the previous month's?
- A forecast is made when the latest month appears in the source, for the month
  after it, and is resolved when that month appears.

## The model (fixed)

For a series with changes `d_t` (for CPI the monthly change `m_t`, for
unemployment the change in the rate), at the time of a forecast:

- Predicted next value of the monthly figure: for CPI `mu = L * m_last + (1 - L) *
  mean(last W values of m)`; for unemployment the predicted change is `mu = L *
  d_last`. `L` is the weight on the latest value.
- Spread `sigma` = standard deviation of the last `W` values of the error of that
  same rule (its own errors over the window), never less than `SIGMA_FLOOR` (0.05).
- The next monthly figure is taken as normal with mean `mu` and spread `sigma`.
  With the previous published figure `p`, the chance of **higher** is `P(X >= p +
  0.05)`, of **lower** `P(X < p - 0.05)` (CPI); for unemployment, with the
  predicted change as `X`, higher is `P(X >= 0.05)`, lower `P(X <= -0.05)`; the
  rest is **the same**.
- `W` in (6, 12, 24) and `L` in (0, 0.25, 0.5) for CPI and (0, 0.25, 0.5) for
  unemployment: nine settings per series. The one with the lowest mean Brier
  score on the training months is chosen, per series, and frozen.

## Split

- Burn-in (history only): 1999 to 2005.
- Training (setting chosen): 2006 to 2015.
- Test (scored once): 2016 to 2025, complete months only. 2020 is in. The test
  stays whole even though the pandemic months are extreme.

## Baselines and score

- Score: three-outcome Brier, the sum of squared misses over lower, same, higher
  (0.667 for always one third; 0 is perfect).
- A: one third each. B: the training-month frequencies of lower, same, higher.
- Gate: per series, the 95% bootstrap interval (2000 resamples of months, seed
  20261227) of the mean score difference, model minus B, must lie wholly below
  zero. A series that fails the gate is not forecast live and the result is
  written in the repository.
- Reported beside it: how often the most likely outcome happened, and a
  calibration table in bins of 0.1, bins under 30 shown as "too few".
- No comparison with analysts' consensus forecasts is made, because their numbers
  are not open data; so this work does not claim to beat them or to be close.

## Live use

- Each forecast has its own page, kept as it was (`docs/preregistration-forecasts.md`,
  Amendment 2). A forecast is scored with the first value of the next month that
  our run sees.
- The first verdict (better than A and B or not) only after at least 30 resolved
  live forecasts, the two series together; before that the page says "too early".
- Every page: the data source and credit, the model in words, the baselines, the
  backtest and its limitation, what the model cannot know (shocks, policy,
  weather, strikes), and "not advice".

## Amendments

(none)
