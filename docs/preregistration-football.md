# Pre-registration: football forecasts (European top leagues)

Registered: 2026-12-27, before any football code ran on any data.
Part of `docs/preregistration-forecasts.md`; changes only as dated amendments.

## Data

- Source: openfootball `football.json` (public domain, CC0), raw files on
  GitHub, read by our own code. No other source.
- Leagues: England `en.1`, Germany `de.1`, Spain `es.1`, Italy `it.1`,
  France `fr.1`. Seasons `2014-15` to the current one.
- A stored copy keeps only date, home team, away team and full-time score.

## The question forecast

For one league match: the probabilities of **home win, draw, away win**,
for the full-time result (90 minutes plus stoppage).

## The model (fixed)

For a match on day *d*, only matches of earlier days in the same league count.

- Each past match of a team gets weight `0.5 ** (days_ago / HALF_LIFE)`.
- Attack of a team = (sum of weighted goals scored + K * M) /
  (sum of weighted goals expected at the league average + K * M).
  Defence is the same with goals conceded. `M = 1.35` (goals per side).
- League averages: home goals and away goals per match over all earlier
  matches of the league; with fewer than 50 earlier matches, 1.5 and 1.2.
- Expected goals: home = league home average * attack(home) * defence(away);
  away = league away average * attack(away) * defence(home).
- Independent Poisson goals, scores 0 to 10 each; the three result
  probabilities are summed over that table and normalised to sum to 1.
- `HALF_LIFE` and `K` are chosen from the grid below by the training Brier
  score only, then frozen.

Grid: `HALF_LIFE` in {180, 365, 730} days; `K` in {3, 6, 12}.

## Split (fixed)

- Burn-in: seasons 2014-15 to 2015-16 (ratings only, not scored).
- Training (choose the grid point): 2016-17 to 2021-22.
- Test (walk-forward, parameters frozen): 2022-23 to 2025-26.
- A match is scored only if both teams have at least 5 earlier matches in the
  data.

## Score and baselines

- Score: three-outcome Brier score (sum over the three outcomes of squared
  error), mean over matches; also log score.
- Baseline A: one third each.
- Baseline B: the home, draw, away frequencies of the training seasons.
- No betting odds are used: we have none for past matches. A comparison with
  odds is therefore **not** claimed; the pages say which baseline was used.

## Gate (fixed)

The model may publish only if on the test seasons its mean Brier score is
lower than baseline B, and the 95% bootstrap interval of the mean difference
(per-match, 2000 resamples, seed 20261227) lies wholly below zero.
If not, nothing is published and the result is written in the repository.

## Live use

- Forecasts only for matches not yet played, made at least 24 hours before
  kick-off, stored with their time, never edited.
- A result is scored when the full-time score appears in the data.
- The first verdict (better than the baselines, or not) after at least 30
  scored live matches; before that the scoreboard says "too early".
- Fixed text, no free commentary.

## Amendments

(none)
