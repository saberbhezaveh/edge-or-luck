# Pre-registration: season forecasts (the long ones)

Registered: 2026-12-27, before any season simulation was run on any data.
Part of `docs/preregistration-forecasts.md` and built on the match model of
`docs/preregistration-football.md` (same data, same ratings, same frozen
settings). Changes only as dated amendments.

## The questions

For one league at one date, the chance that each team ends the season:

1. **first** in the table ("wins the league");
2. in the **top four** places;
3. in the **bottom three** places (a place in the table, not "relegated": the
   rules for relegation differ between leagues and years).

Leagues: `en.1`, `de.1`, `es.1`, `it.1`, `fr.1`. The final table is computed
from the full-time results: points (3 win, 1 draw), then goal difference, then
goals scored, then club name. The page says so. Ties settled by other official
rules (for example head-to-head) can differ; a tie at a boundary is rare and is
written on the page when it happens.

## The simulation (fixed)

- At the forecast date, the matches already played are taken as they are.
- Each remaining match gets expected goals from the match model with the
  ratings **frozen at the forecast date** (half-life and K as chosen in the
  football backtest: 365 days and 3), home advantage from the league's averages.
- Goals are drawn as independent Poisson counts; the season is played to the
  end `SIMULATIONS` times (20,000), the table is built as above, and each
  team's chance is the share of simulations in which it is first, top four, or
  bottom three.
- Seed fixed: 20261227.

## Baselines (always shown beside ours)

- **A, uniform:** 1/T for first, 4/T for top four, 3/T for bottom three (T =
  number of teams).
- **B, the table as it stands:** the same simulation with every team equally
  strong (league-average goals for home and away). It knows the table now and
  nothing else.

## Backtest (fixed)

- Leagues and seasons: the test seasons of the football backtest, 2022-23 to
  2025-26, five leagues; only a season whose every match was played.
- The forecast date of a past season is the day of the match that is the
  `SNAPSHOT_FRACTION` (one half) of the season's matches in date order; only
  results up to that day are used.
- Score: Brier score per team and per question (squared error of a 0/1
  outcome), mean over teams and questions.
- Gate: the mean score must be lower than baseline B, and the 95% bootstrap
  interval of the gap (resampling whole league-seasons, 2000 resamples, seed
  20261227) must lie wholly below zero. Otherwise no season forecast is
  published and the result is written in the repository.

## Live use

- One season forecast a week, on Saturdays: one league and one question, in a
  fixed order (five leagues, three questions: a cycle of fifteen weeks; the
  index is the number of whole weeks since 2027-01-02, so it never depends on
  what has been posted). A league whose season has fewer than ten matches left
  is skipped for that week, and so is a league whose source is stale.
- A season forecast is kept as it was (`data/football/season.json`) and never
  edited. A later forecast of the same question is a new forecast.
- It is resolved when every match of the league's season has a score (or is
  called off for good); then the page gets the final table, our score and the
  baselines' scores, and a result post goes out.
- The first verdict (better than the baselines or not) only after at least 15
  resolved season questions; before that the page says "too early".
- Every page: source (openfootball for past seasons, Football-Data.org for the
  current one), each analysis step, the baselines, what the model cannot know
  (injuries, transfers, managers, cup fixtures), the backtest, "not betting
  advice".

## Amendments

### Amendment 1 (2026-12-27): how many league-seasons the backtest had

The plan counted on twenty league-seasons (five leagues, four test seasons).
Only fourteen were complete in the source: the 2025-26 season of every league
and Serie A 2024-25 miss their last results, and the plan only allows seasons
whose every match was played. Nothing was changed; the number is recorded
here. The gate was run on fourteen. A forecast page says that the backtest
rests on fourteen league-seasons and passed with a small margin.
