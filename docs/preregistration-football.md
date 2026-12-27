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

### Amendment 1 (2026-12-27): how "at least 24 hours ahead" is applied

Kick-off times in the data have no time zone, so a forecast is made only for a
match whose **date** is at least two days after the day the forecast is made,
and at most eight days after it. A match whose teams have fewer than five
earlier matches in the data gets no forecast. Every forecast has its own page
(`docs/preregistration-forecasts.md`, Amendment 2) and the pages say the model
is not compared with betting odds. No post goes out about football until the
owner has seen the exact post texts.

### Amendment 2 (2026-12-27): one name per club (found after the first backtest)

After the first backtest was read, a data fault was found: the source writes
some clubs under different names in different seasons (`Atalanta` until
2019-20, `Atalanta BC` from 2020-21; `Manchester United` and `Manchester
United FC`, and so on in 29 clubs), so their history was cut in two. The rule
now is fixed and mechanical: names that differ only by legal tags and
numbers (`club_key` in the code) are one club, named as in the latest season,
unless two of the names appear in the same season. The model, grid, split,
scores and gate are unchanged. The backtest was run again, and both runs are
kept here so the change cannot be hidden:

| | first run (names split) | second run (one name per club) |
|---|---|---|
| chosen half-life, K | 365, 3 | 365, 3 |
| matches scored in test | 5,235 | 5,250 |
| mean Brier, model | 0.5873 | 0.5882 |
| mean Brier, past frequencies | 0.6488 | 0.6491 |
| gap to past frequencies, 95% range | -0.0687 to -0.0543 | -0.0687 to -0.0537 |
| gate | passed | passed |

The fix did not make the score better, and it is not claimed to; it makes the
history correct. The second run is the one used.

### Amendment 3 (2026-12-27): the source can go stale; no forecast from old data

Found on the day the first live forecasts were tried: openfootball's current
season files stopped being updated on 2026-09-22 (the last automatic update
in the file's history), so results from September to December are missing,
and the reading code silently dropped four leagues' whole current season
because five matches carry a bare `[0, 0]` instead of a score object. Both are
fixed or guarded:

- A bare list in `score` means "no result". Only a missing file (404) is
  skipped; any other error stops the run instead of dropping data quietly.
- A league is forecast only if no match dated more than 3 days ago is still
  without a score. A calendar break is not "stale", a missing score is.
- The run says which leagues were skipped and why.

The backtest uses finished seasons only and is unchanged. No live football
forecast is made until the source is current again or another source passes
the source rules of `docs/preregistration-forecasts.md`.

The same silent drop had also removed whole earlier seasons of some leagues
from the first two backtests (test matches: 5,250; in fact 6,873 exist). The
third run, with complete data, is the one used. All three are kept:

| | run 1 | run 2 (names) | run 3 (complete data) |
|---|---|---|---|
| chosen half-life, K | 365, 3 | 365, 3 | 365, 3 |
| matches scored in test | 5,235 | 5,250 | 6,873 |
| mean Brier, model | 0.5873 | 0.5882 | 0.5846 |
| mean Brier, past frequencies | 0.6488 | 0.6491 | 0.6456 |
| gap, 95% range | -0.0687 to -0.0543 | -0.0687 to -0.0537 | -0.0676 to -0.0547 |
| gate | passed | passed | passed |

The model, grid, split, scores and gate were never changed between runs.

### Amendment 4 (2026-12-27): the source for the current season

Because openfootball stopped updating (Amendment 3), the current season is
read from **Football-Data.org** (free plan, one key kept as the secret
`FOOTBALL_DATA_TOKEN`; the key is never in the repository and never seen by
the author). Rules:

- openfootball stays the source of finished seasons (public domain). The
  current season's rows come from Football-Data.org, in memory at each run.
  Their match rows are **not written to the repository**; only our own
  forecasts and their scores are, and counts in `source-check.json`.
- Every page carries: "Football data provided by the Football-Data.org API."
  (their stated condition).
- Club names are matched to the history by the same tag-stripping rule; a name
  that matches nothing is reported, its matches get no forecast, nothing is
  guessed.
- The stale rule (Amendment 3) still applies to the merged data.
- Their terms (read 2026-12-27, version dated 2018) bar showing their data
  after the account is closed. We do not plan to close it; if we ever do, the
  current-season results are removed from pages. The author is not a lawyer.
- The model, grid, split and gate are unchanged.

### Amendment 5 (2026-12-27): called-off matches are not "stale"

The first source check (all five leagues "stale" although the newest results
were 1 to 14 days old) showed the rule of Amendment 3 also counted matches
that were called off or moved. A match whose status is POSTPONED, CANCELLED or
SUSPENDED is not overdue. Any other past match without a score still is. The
check now reports how many overdue matches there are by status (counts only),
so the reason for a "stale" league can be read.

### Amendment 6 (2026-12-27): only the current season can be stale

The second source check still showed every league stale, with overdue matches
that had no status at all: they were matches of finished seasons that were
never played (for example the 2019-20 season that was cut short). The rule now
looks at the current season only (July to June). A never-played match of an
old season is not overdue.

### Amendment 7 (2026-12-27): the posts

Approved by the owner on 2026-12-27; the words are fixed in `football_post.py`
and a test compares them.

- Telegram, Mastodon and Bluesky: at most one football post a day (UTC).
  Dev.to gets none of its own (a weekly summary is a separate job).
- The kind alternates with the last football post said: a forecast one day, a
  result the next. A kind with nothing to say yields to the other kind; a day
  with nothing says nothing.
- A forecast post is for the forecast with the highest chance for its favourite
  (ties by id) among those not yet said, for a match 1 to 6 days ahead.
- A result post is for the oldest said forecast whose match has been scored and
  whose result has not been said.
- Words (forecast): "FORECAST \u00b7 league \u00b7 day", "A vs B", "Our chances:
  A p% \u00b7 draw p% \u00b7 B p%", "Made before the match, never edited.",
  "Skill or luck? n of 30 scored.", the link, "A statistical forecast, not
  betting advice." Words (result): "RESULT \u00b7 league", "A h-a B", "We said:
  X p%. It happened." or "... It did not happen: it ended a home win / a draw / an
  away win.", "Score for this match: s (lower is better)", "Skill or luck? n of 30
  scored.", the link. On Bluesky the link is the word "Full analysis" or
  "Details"; if a forecast does not fit 300 characters, the line "Made before
  the match, never edited." is dropped first.
- Pictures: the gold forecast chart, and the navy result picture, both with the
  QOIROT mark.

### Amendment 8 (2026-12-27): picture fix and the link from a result to its forecast

- The first real forecast pictures showed a long club name running under the
  FORECAST label. The title now shrinks to fit (and is cut with an ellipsis as
  a last resort), and long labels are wrapped. Pictures of posts not yet said
  are drawn again once (`CHART_VERSION`); a picture that went out with a post
  is never redrawn. Forecast data is untouched.
- Owner's request: each result post carries a link to the forecast post of the
  same match on the same platform. Telegram and Mastodon: a line "Forecast
  post: <address>" before the "Details" line; Bluesky: the words "Forecast
  post" as a link. If the forecast was not said on a platform, the line is
  left out; nothing is invented.

