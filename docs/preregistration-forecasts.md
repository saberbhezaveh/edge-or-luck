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

(none)
