# Pre-registration: QOIROT forecasts (political, social, sports)

Status: written before any code. Changes only as dated amendments at the end.
Registered: 2026-12-27.

## What this is

QOIROT publishes its own probabilities for public events, **before** they
happen, and scores them in public after. The point is the open scoreboard,
not being right. We expect to be about as good as the market, not better.

## What may be forecast

- Public, resolvable events: elections and votes, official decisions, sports
  results, countable social quantities.
- Named people and parties are allowed **for public elections and votes only**
  (decision of the owner, 2026-12-27). Never endorsement, never "vote for",
  no insults, no advice. Each post says: "A statistical forecast. Not advice
  and not support for anyone."
- **Not allowed:** price forecasts of securities or crypto with any call to
  act (buy, sell, target price). Not allowed: anything about private people.
- Nothing about the owner's personal circumstances appears anywhere.

## Sources (status: candidates, none yet connected)

A source is used only when all three hold: its terms allow it, access is
stable (API or file, no scraping against terms), and it is listed here with
the date it was checked.

| Source | Use | Checked 2026-12-27 |
|---|---|---|
| Polymarket public data | market probability (already used) | yes, already in use |
| Kalshi public market data (docs.kalshi.com) | market probability, history | public endpoints need no key; **terms still to read** |
| Silver Bulletin polling averages | poll input | free averages exist; **licence for reuse not read** |
| Wikipedia opinion-polling tables | poll input | CC BY-SA; **table stability not tested** |
| MIT Election Lab, official results | past results for scoring | **not yet read** |
| football-data.co.uk, ClubElo | sports results, ratings | public; **terms not read** |

FiveThirtyEight was shut down by ABC in March 2025; it is not a source.
Raw data from a source is never republished; only our own numbers are.

## Method (four layers, fixed before code)

1. **Poll correction.** Estimate each pollster's lean from past elections and
   remove it. Combine polls with a state-space (latent trend) model.
2. **Historical error.** Use the real distribution of past poll errors, with
   errors correlated across contests, in a Monte Carlo of at least 10,000
   draws. Output is a probability, not a lead.
3. **Sports.** Elo-style strength plus a Poisson goals model, fitted only on
   results before the match.
4. **Stacking.** Own model, market price and polls are combined; weights are
   learned from scored past events, then probabilities are calibrated
   (isotonic or Platt). A model is never published without a backtest.

Fundamentals models (economy, approval) are excluded: about 20 elections is
too few and they overfit.

## Scoring (fixed)

- Score: Brier score and log score per forecast.
- Baselines shown beside us, always: "always 50%" and "the market price at
  the time we published".
- Backtest gate: a layer is published only if its backtest Brier score is
  not worse than the market price on the same past events. If it fails, we
  say so and publish nothing from it.
- First verdict (better, equal or worse than the market) only after **at
  least 30 resolved events**; before that the scoreboard says "too early".
- A forecast is timestamped and never edited. A wrong one stays.

## Posts

- Fixed templates, no free-written commentary; the "why" is a chart (which
  source got what weight, where we differ from the market).
- Charts carry the QOIROT mark. Every post links to the scoreboard page.
- Runs through the series queue; the owner approves nothing in the series.
- Telegram, Mastodon, Bluesky, Dev.to rules as for the other series.

## Open before code

1. Read and record the terms of every source in the table.
2. Choose the first events (owner decides).
3. Legal check of named-election forecasts is the owner's decision; the
   author is not a lawyer.

## Amendments

### Amendment 1 (2026-12-27): all seven fields

Owner decision: all fields are in scope. Order of building: football and
other sports (volume), US elections, official economic events, science and
social counts, culture, then conflict.

1. European football. 2. US elections and votes. 3. Other sports (NBA, NFL,
tennis). 4. Official economic events only (rate decisions, published
statistics against a fixed threshold; no security or crypto prices).
5. Science and social counts (earthquakes, weather, own counts). 6. Culture
(awards, contests). 7. Conflict.

Conflict rules (stricter):
- Only yes/no events with an official, public resolution, for example a
  ceasefire in force by a date, a formal agreement signed by a date.
- Never casualties, never tactics, positions or troop movements, never
  anything that could help one side.
- Neutral wording, no adjectives, no side taken; sources listed per event.
- If an event cannot be resolved from an official public source, it is not
  forecast.
- Each conflict forecast links the same disclaimer as all others.

The owner knows this field carries more risk than the others and has
decided to include it. The author is not a lawyer.

### Amendment 2 (2026-12-27): every forecast has its own full page

Owner decision: each forecast becomes one page on the site, with the whole
analysis open. The page is written by code from a fixed template (no free
text), so it is the same for every event. It contains, in this order:

1. The question, the resolution rule and the resolution date, fixed before
   the event; time of publication.
2. Our probability, and beside it the two baselines (always 50%, market
   price at the time).
3. Every source used: name, link, date and time it was read, the number it
   gave, and its licence or terms line. A source that was tried and not used
   is listed with the reason.
4. Each analysis step with its input and output numbers: poll correction
   (lean removed per pollster), error distribution and number of simulation
   draws, rating and goals model, stacking weights, calibration.
5. A chart for each of: where our number comes from, where it differs from
   the market, the simulation spread. All carry the QOIROT mark.
6. What the model cannot know (stated per field).
7. The backtest that allowed publication (events, Brier score, against the
   market).
8. After the event: the result, our score, and the running scoreboard. The
   page above that line is never edited.
9. The standard disclaimer: a statistical forecast, not advice, not support
   for anyone.

Limits: a source's own data is shown only as far as its terms allow (the
number we used and a link, not a copy of its tables). The page never holds
the owner's personal details. Social posts link to this page.

### Amendment 3 (2026-12-27): first source checks

- **openfootball (football.json and country repos):** dedicated to the public
  domain (CC0). Approved for European football results and fixtures. It can
  lag by weeks in the current season; the page says so when it does.
- **football-data.co.uk:** its page limits use to private individuals, bars
  commercial use and use by bots, scrapers or AI. **Not used.**
- **ClubElo:** its page could not be read (robots.txt unreachable). **Not
  used.** Our own Elo is computed from openfootball results instead.
- **Kalshi:** using its API means accepting a Developer Agreement, and its
  data terms ban bots on kalshi.com. The agreement was not read in full and
  may require an account. **Not used** until read; Polymarket remains the
  market source.
- The other sources in the table are still unread and still not used.

### Amendment 4 (2026-12-27): Football-Data.org

Used for the current season of the five football leagues only, under
`docs/preregistration-football.md` Amendment 4. Free plan, attribution on
every page, key held as a GitHub secret.

