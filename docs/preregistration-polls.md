# Pre-registration: US election forecasts from polls

Registered: 2026-12-27, before any poll-based forecast or backtest was run.
Part of `docs/preregistration-forecasts.md` (Amendment 1, "US elections and
votes"). Same method as the football and NFL forecasts: written plan, backtest
with a gate, live forecasts kept as they were, scored afterwards. Changes only
as dated amendments.

## What this covers, and what it does not

- **Covers:** general elections between one Democratic and one Republican
  candidate, for President, Senate, Governor and House, forecast from public
  polls of that race. The question is the chance that the Democratic
  candidate wins. Naming a race is not endorsing a candidate; the wording of
  every page stays neutral and says nothing about who should win.
- **Does not cover:** primaries, multi-candidate and non-partisan races, and
  any race with fewer than `MIN_POLLS` polls in the window. There is no
  forecast for these; nothing is invented to fill the gap.
- **Volume:** 2027 has no federal general election. Live forecasts wait for races
  that fit; until then this document, the backtest and a study of how far polls
  missed are the output. The first verdict needs at least 30 resolved races.

## Data

- Past polls and results: FiveThirtyEight's open polls archive
  (`pollster-ratings/raw_polls.csv` in `fivethirtyeight/data`), licensed
  **CC BY 4.0**: polls of US races 1998 to 2022 with the actual result of each
  race. The credit line "Polling data: FiveThirtyEight (CC BY 4.0)" goes on every
  page. The archive no longer grows, so live polls come from another source,
  decided in a later amendment before any live forecast.
- A compact copy of the polls used is kept in `data/polls/polls.json`.

## The model (fixed)

- Margin = Democratic share minus Republican share, in points, two-candidate
  polls only; actual margin likewise.
- Forecast date: `HORIZON` (14) days before election day. A race is forecast from
  its polls taken from `HORIZON` to `HORIZON + WINDOW` (44) days before the
  election, with weights `0.5^((days_out - 14)/HALF_LIFE)`, `HALF_LIFE` 10 days,
  all polls of equal standing. The poll average is the weighted mean margin.
  A race needs at least `MIN_POLLS` (3) polls.
- Chance that the Democrat wins: `Phi(average margin / sigma)`, `Phi` the normal
  distribution function. `sigma` is the root mean square of (actual margin -
  poll average) over the training races of the same type (President, Senate,
  Governor, House); a type with fewer than 30 training races uses the pooled
  value. No bias correction.

## Split

- Training (sigma and baseline B computed): election years 2000 to 2014.
- Test (scored once): 2016, 2018, 2020, 2022.

## Baselines and score

- Score: Brier, `(chance - outcome)^2`, outcome 1 if the Democrat won, else 0.
  Always 50% scores 0.25.
- A: 50%. B: the poll leader wins with the training frequency of poll leaders
  winning; the chance is that frequency for the leader and one minus it for the
  other (50% at a dead heat). B knows who leads and nothing about by how much.
- Gate: the 95% bootstrap interval (2000 resamples of races, seed 20261227)
  of the mean score difference, model minus B, must lie wholly below zero.
  Otherwise nothing is forecast live and the result is written in the
  repository.
- Reported with it: the average and the spread of the poll error by race type,
  and a calibration table (bins of 0.1, Wilson 95% range, bins under 30 races
  marked "too few").

## Live use

Decided in an amendment before the first live forecast: the live poll source and
its licence, how a race's polls are collected, and the first races. Each
forecast then has its own page and is kept as it was.

## Amendments

### Amendment 1 (2026-12-27): the backtest, run once

Run once, with the plan as written. 603 training races (2000 to 2014), 254 test
races (2016 to 2022: 2016: 78, 2018: 62, 2020: 71, 2022: 43). Sigma, the typical miss of the poll average in margin
points: President 3.8, Senate 5.3, Governor 6.0, House 6.0. In the training
races the poll leader won 87.1% of the time. Test: mean Brier score 0.1103 for
the model, 0.1422 for B, 0.2500 for A (always 50%). The gap to B is -0.0319, 95%
interval -0.0509 to -0.0130: it passed the gate. In the test years the poll average
missed by 3.2 points on average in the Democrats' favour (the actual margin was
that much lower for the Democrat than the polls said), with a root-mean-square
miss of 6.7 points; the model has no bias correction, as planned, and this is a
known weakness that a later amendment may address before any live forecast.
