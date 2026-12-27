# Pre-registration: NFL game forecasts

Registered: 2026-12-27, before any NFL forecast or backtest was run.
Part of `docs/preregistration-forecasts.md` (Amendment 1, "other sports"). Same
method as the football forecasts (`docs/preregistration-football.md`): written
plan, backtest with a gate, live forecasts kept as they were, scored afterwards.
Changes only as dated amendments.

## Data

- Schedule, scores and, for past games, the closing betting lines: the `games`
  file of the **nflverse** project (`nflverse-data`, release `schedules`),
  licensed **CC BY 4.0**. The credit line "NFL data from nflverse (CC BY 4.0)"
  goes on every page. Seasons 1999 to now; regular season and playoffs.
- A compact copy of finished seasons is kept in `data/nfl/games.json`. The
  current season is read fresh each day and its scores used in memory.
- Team codes that changed are mapped to today's: OAK to LV, SD to LAC, STL to LA.

## The model (fixed)

An Elo rating per team, the one used by public NFL forecasters:

- Every team starts at 1500. Between seasons each rating moves 1/3 of the way
  back to 1500 (`REGRESS`).
- The chance that the home team wins is `1 / (1 + 10^(-d/400))`, where `d` is
  home rating plus home advantage (`HFA` rating points; zero in a neutral-site
  game) minus away rating.
- After a game the ratings move by `K * mult * (result - chance)`, result 1 for
  a home win, 0 for an away win, 0.5 for a tie. If `MOV` is on, `mult =
  ln(|margin| + 1) * 2.2 / (0.001 * winner_edge + 2.2)` with `winner_edge` the
  winner's rating edge including home advantage (a tie has `mult = 1`); if
  off, `mult = 1`.
- Ratings used for a game are those before it. Games are processed in date
  order and nothing after a game's date is used for it.
- `K` in (10, 15, 20, 25), `HFA` in (30, 48, 65), `MOV` on or off: 24 settings.
  The one with the lowest mean Brier score on the training seasons is chosen
  and frozen.

## Split

- Burn-in (ratings run, not scored): seasons 1999 to 2005.
- Training (setting chosen): 2006 to 2015.
- Test (scored once, with the chosen setting): 2016 to 2025, complete seasons
  only. The 2026 season is live use and is not in the test.

## Baselines and score

- Score: Brier, `(chance - result)^2`, result 1, 0, or 0.5 for a tie; mean over
  games (lower is better). Always saying 50% scores 0.25.
- A: 50% for the home team. B: the home team's training-season frequency of
  winning (ties half), always.
- C, reported and not gated: the closing betting line's own chance (moneylines
  with the margin removed: `p_home = i_home / (i_home + i_away)`), on the test
  games that have both moneylines, with our score on the same games. We do not
  expect to beat it and we say what it shows either way: **this work never
  claims to beat the market unless the numbers on the same games say so.**
- Gate: the 95% bootstrap interval (2000 resamples of games, seed 20261227) of
  the mean score difference, model minus B, must lie wholly below zero.
  Otherwise nothing is forecast live and the result is written in the
  repository.

## Live use

- Forecasts for games two to eight days ahead (at least 24 hours), once, kept
  in `data/nfl/forecasts.json` and never edited; the result is added after the
  game. Each forecast has its own page (`docs/preregistration-forecasts.md`,
  Amendment 2).
- A game is forecast only if the source is not stale: no game of the current
  season dated more than three days ago is without a score.
- The first verdict (better than A and B or not) only after at least 30 scored
  live games; before that the page says "too early". Our score is shown next to
  the betting line's on the same games once the line is in the source.
- Every page names the data source and its licence, the model in plain words,
  the baselines, the backtest, what the model cannot know (injuries, quarterback
  changes, weather), and "not betting advice".

## Amendments

### Amendment 1 (2026-12-27): the backtest, run once

Run once, with the plan as written. Chosen setting on the training seasons:
K 20, home advantage 48, margin of victory on. Test, 2761 games from 2016 to 2025:
mean Brier score 0.2211 for the model, 0.2468 for B (training frequency, 0.566 home
wins), 0.2491 for A (always 50%). The gap to B is -0.0257, 95% interval -0.0312 to -0.0203:
it passed the gate. On the 2760 test games that have both moneylines, the betting
line scored 0.2099 and our model 0.2212: **the betting line is better than our
model, clearly.** Our forecasts are better than the simple baselines and worse
than the market, and every page says so.
