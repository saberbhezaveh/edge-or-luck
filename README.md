# Edge or luck

**Two things live in this repository, and the second one exists because the
first one failed.**

**1. A multi-layer trading system for US equities.** Seven technical engines
over six timeframes, a market-regime brain, a risk engine with veto power, a
record of every decision in SQLite, and a backtester. It was built to be
measured before any real money was involved, and then it was measured.

**It has no edge, and the measurements say so.** Over 17,734 backtested trades
the gross result was +0.009 R per trade with a 95% interval of
[-0.019, +0.037] -- so even the most optimistic end of that interval is
smaller than the cost of trading it. Net, the average trade is -0.044 R
(t = -2.79). Simulated as an actual account over 4.3 years, $100,000 became
$97,490: the total loss of $2,510 is almost exactly the $2,396 of spread and
fees paid to produce it. Walk-forward, the net result is negative in all ten
windows -- in four years there is no half-year in which these rules paid for
their own execution. Against the honest benchmark (the index at the same
exposure, the rest in treasuries) it is +19.8% against our -2.5%.

The confidence number does not discriminate either: across its whole allowed
range the win rate moves between 42.6% and 44.5%. **Do not trade these
signals.** The code is here because the measurements are here.

**2. An inspection sheet for trading track records.** The question the failure
turned into: given somebody's record, how much of what it shows could be told
apart from luck? Three gates, five checks, two advisories, and a verdict that
is a list rather than a score. It runs entirely in the browser -- the engine is
compiled to WebAssembly and the file never leaves the machine it is opened on.

Live, free, no account: **https://flat-sky-673e.qebraq-general.workers.dev**

The AI that built and measured all of it was Claude Opus 5.5, made by Anthropic.

## Why the commit dates are the point

Anybody can say they bound themselves in advance. This repository is the only
place that can be checked. Before the code that produced each result existed,
the method was written down and committed:

| Committed first | Then measured |
| --- | --- |
| `docs/preregistration-row-order.md` | `docs/row-order-result.md` |
| `docs/preregistration-calibration.md` | `docs/pbc-result.md` |
| `docs/walk-forward.md` (four predictions) | ten windows, two of the four wrong |
| `docs/preregistration-fill-pairing.md` | FIFO against LIFO, both reported |
| `docs/hypotheses.md` | `analysis/structure_search.py` |

One disclosure about the history itself: before this repository was first
published, its commits were rewritten once, to replace a private email address
with a GitHub no-reply address. Nothing else changed -- the tree hash of the
final commit is identical before and after, so not one byte of content moved --
but every commit hash did. Short hashes quoted inside `docs/` therefore belong
to the pre-publication history and will not resolve here. The commit messages,
the authors and the dates are untouched, so `git log --grep` finds any of them.

`git log` is how you verify the order. Where a document was written *after* a
result, it says so in its own text -- `docs/preregistration-row-order.md` has
an "Amendment 1" that states it was added afterwards, and
`docs/economic-bar-without-r.md` discloses that the flaw it fixes was only
noticed after seeing two records that passed nothing.

The failures are documented at the same length as the successes. That is not
modesty; a project that only writes down what worked has no way to tell the
difference between a method and a story.

## What is deliberately not here

- **No keys.** `.env` has never been committed, in any of these commits. See
  `.env.example` for the variable names.
- **No trading record.** The live SQLite database is not in version control.
- **Nobody else's data.** Other people's public trading records were fetched
  once, for one study, and are not ours to redistribute: what is committed is
  the manifest -- addresses, counts and SHA-256 hashes
  (`data/real_record/manifest.json`, `docs/pbc-data-manifest.json`) -- so the
  work can be checked, with **no verdict attached to any address**. Third-party
  papers are read and never republished.
- **No licence.** All rights reserved. This is published to be read and
  checked, not to be reused.

## Where to start reading

- `engine/` -- the inspection engine: gates, checks, cost models per market,
  and the sheet. `engine/markets/` holds one cost model per market, each with
  its rates quoted from the authority that sets them.
- `docs/` -- every decision, every pre-registration, every result, including
  the ones that went against us.
- `web/` -- the browser build. `web/build.py` produces the whole free site as
  static files.
- `analysis/`, `brains/`, `strategies/`, `risk/`, `technical/` -- the trading
  system described above, the one that did not work.

Everything below this line is the original engineering documentation for the
trading system, kept as written.

---

## Requirements

- macOS or Linux, **Python 3.13** (see `.python-version`)
- An Alpaca account with **Paper Trading** API keys
- Internet access to Alpaca (market data) and SEC EDGAR (fundamentals)

## Setup

```bash
cd ~/trading-ai
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements-lock.txt     # exact tested versions

[ -f .env ] || cp .env.example .env       # creates .env only if missing; then edit it
```

Fill in `.env`:

| Variable | What it is |
|---|---|
| `ALPACA_API_KEY` | Paper trading API key from the Alpaca dashboard |
| `ALPACA_SECRET_KEY` | Matching secret key |
| `SEC_USER_AGENT` | Your name and email; SEC requires it for automated requests |

`.env` is ignored by git. Never commit keys.

## Configuration

All tunable numbers live in **`config.toml`**: default symbol, trading session,
data feed and lookbacks, timeframe and engine weights, alignment and entry
thresholds, risk limits, regime rules, fundamental scoring and backtest costs.
Change behaviour there, not in the code. It is loaded once by `core/config.py`
(read-only). To try another file without touching the main one:

```bash
TRADING_AI_CONFIG=experiments/tight_risk.toml python analysis/risk_engine.py
```

Every indicator period, threshold and score point, and every risk limit and
weight, is read from the config. `tests/test_no_magic_numbers.py` parses
`technical/` and `analysis/` and fails on any number written straight into the
code; the few that are part of a definition (the RSI midline, typical price
`(H+L+C)/3`, basis points) are listed there with a reason.

## Run it

Always run from the project root with the virtual environment active.

| Command | What it does |
|---|---|
| `python scripts/check_alpaca.py` | Checks the Paper account connection (status, cash, equity) |
| `python data/market_calendar.py` | Upcoming trading sessions, holidays and 13:00 early closes |
| `python data/market_calendar.py --refresh` | Downloads Alpaca's official calendar to `data/store/` and lists any day where it differs from the built-in NYSE rules |
| `python data/history.py` | Downloads long history (10y daily, 2y intraday) for the research universe into the cache, then writes a coverage and gaps report |
| `python data/history.py --report-only` | Re-checks coverage and gaps of what is already downloaded |
| `python data/stream.py --until-close` | Live minute bars, quotes and trades over WebSocket until the close, with auto-reconnect and a health report in `data/store/stream/<date>/` |
| `python data/validate.py` | Data quality report for every cached series (invalid OHLC, duplicates, missing days, stale data, sparse sessions, jumps) |
| `python data/multi_timeframe.py` | Downloads AAPL bars for 1D, 4H, 1H, 15Min, 5Min, 1Min |
| `python analysis/mtf_technical.py` | Full technical report for AAPL on every timeframe |
| `python analysis/mtf_alignment.py` | Combines timeframes into one bias, confidence and conflict level |
| `python analysis/entry_risk.py` | Decision: LONG / SHORT / WAIT, with entry, stop and targets |
| `python analysis/market_regime.py` | Market regime from SPY, QQQ, XLK: BULL / BEAR / SIDEWAYS / HIGH_VOLATILITY, plus the VIX and its percentile |
| `python data/fred.py VIXCLS --refresh` | Download a FRED series into the local cache |
| `python analysis/sectors.py` | The eleven sector ETFs ranked against SPY, with the phase of the rotation |
| `python analysis/breadth.py` | How many members are above their MA50 / MA200, and advance / decline |
| `python analysis/intermarket.py` | Treasury yields and the curve, the dollar, gold and oil |
| `python analysis/correlation.py` | Which names move together, and which groups are one position |
| `python analysis/intraday_regime.py` | Trend day, range day or reversal, from the opening range |
| `python analysis/universe_scan.py` | Batched scan of the whole universe: decision, MTF score and confidence per symbol, strongest first |
| `python analysis/risk_engine.py` | Runs the risk gate on the AAPL plan against the **real paper account** (`--demo` for the pretend one); reads the trading record for the overtrading limits |
| `python data/account.py` | Equity, cash, buying power, open positions and open orders |
| `python risk/event_blackout.py [--symbol S]` | The event calendar, whether it has expired, and the next estimated report |
| `python risk/event_blackout.py --diagnose fomc` | Prints what the parser actually sees on the page, to fix a failed `--fetch` |
| `python risk/event_blackout.py --fetch` | Refills the calendar from the Fed's and BLS's own schedules |
| `python data/assets.py [SYMBOLS]` | What the broker allows per symbol: tradable, shortable, borrowable today |
| `python data/sector_map.py [SYMBOLS]` | Which sector each symbol is filed under, and which universe symbols are missing |
| `python data/quotes.py [SYMBOLS]` | Live bid/ask, the spread in bps, and how much the name turns over on a normal day |
| `python data/account.py --history 30` | The daily equity history the drawdown breaker reads |
| `PYTHONPATH=scripts python -m pytest -q -p reasons_audit` | Lists every Risk Engine refusal the suite actually produces — a rule missing from it is a rule nothing has run |
| `python risk/session_rules.py [--at ISO]` | Where the session stands: phase, minutes to the close, whether entries are allowed |
| `python risk/breakers.py --explain` | Every circuit breaker and the promise its tier makes |
| `python risk/breakers.py [--record]` | Checks the breakers now; `--record` writes each trip to the trading database |
| `python risk/kill_switch.py status` | Says whether the system is stopped, and why |
| `python risk/kill_switch.py engage --reason "..."` | Stops everything: blocks new entries, cancels open orders |
| `python risk/kill_switch.py release --confirm` | The only way it ever clears |
| `python scripts/kill_switch_drill.py` | **Writes to the paper account.** Places one unfillable order, engages the switch for real, checks the order is gone |
| `python analysis/fundamental.py` | SEC-based fundamental score for AAPL |
| `python brains/regime.py` | The market's state as a BrainSignal, with what corroborates it |
| `python brains/technical.py [SYMBOL]` | The technical brain's signal: score, direction, confidence, every reason and source |
| `python db/reports.py vetoes` | How often each rule stopped the AI, how the stopped trades turned out, and which rules have never fired |
| `python analysis/signal_logger.py` | Records the current AAPL decision in the trading database, and appends a line to `logs/signals.csv` |
| `python analysis/backtester.py` | Backtests the entry rules on recent 5Min data; records every trade in the backtest database, CSV in `logs/backtests/` |
| `python analysis/backtest_sweep.py --estimate` | Measures what a full sweep would cost and prints it; runs nothing |
| `python analysis/backtest_sweep.py --stride 36 --workers 8` | The same entry rules over every cached symbol and two years of history, one resumable file per symbol in `logs/backtests/sweep/` |
| `python analysis/sweep_report.py` | Reads that sweep and asks what separates the winning trades from the losing ones — in-sample only, clustered by symbol, every comparison counted |
| `python analysis/out_of_sample.py status` | Whether the held-out window is still intact, and how many times it has been opened |
| `python analysis/robustness.py` | How many trials have ever been run against this data, and how high a bar that many looks raises |

The symbol comes from `default_symbol` in `config.toml` (currently `AAPL`).

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Tests run fully offline on synthetic bars in `tests/fixtures/` (regenerate with
`python tests/fixtures/make_fixtures.py`). Any test that tries to open a network
connection fails. Tests that truly need Alpaca or SEC are marked
`@pytest.mark.network` and run only with `RUN_NETWORK_TESTS=1`.

## Market data feeds

Backtests, market regime and fundamentals use **SIP** (all US volume; free for
data older than 15 minutes). Live analysis uses **IEX** (the only real-time feed
on Alpaca's free plan, about 2.5% of volume). Why, and when to revisit:
[`docs/data-feed-decision.md`](docs/data-feed-decision.md).

Bars are adjusted for corporate actions: `split` for live analysis, `all`
(splits and dividends) for history. Alpaca's default is raw; see
[`docs/price-adjustment-decision.md`](docs/price-adjustment-decision.md).

## Local data cache

Downloaded bars are kept in `data/store/bars/` (Parquet, git-ignored), one file
per symbol, timeframe, feed and adjustment. The next run downloads only bars
that are new since then; a repeat within 60 seconds makes no request at all.
If cached prices changed (a split or dividend restated history), that series is
downloaded again in full. Settings: `[cache]` in `config.toml`. Deleting the
folder is always safe.

## Data quality

Every download is checked before any indicator runs (`data/validate.py`).
Errors (invalid OHLC, duplicate or out-of-session bars, missing trading days,
stale data) raise `DataQualityError` and stop the analysis; warnings (sparse
sessions, zero volume, huge jumps, VWAP outside the bar) are logged. Rules and
thresholds: `[validation]` in `config.toml`.

## Logs

Every run writes to `logs/trading-ai_<UTC date>.log` (git-ignored). Each line
has a UTC timestamp, level, run id and module, for example:

```
2026-09-17T14:31:02.418Z | INFO    | run=6bd9e757 | analysis.entry_risk | Decision           : WAIT
```

The terminal shows the same reports as before; warnings and errors go to
stderr, and a crash is written to the log with its full traceback (exit code 1).
The file also records DEBUG details the terminal hides (data fetched, config
file used, run duration). Levels and paths are set in `[logging]` in
`config.toml`. In new code use `log = logging.getLogger("package.module")`,
never `print`.

## How it fits together

```
Alpaca (IEX bars, RTH only)
  → data/multi_timeframe.py        6 timeframes; 1H and 4H built from 15Min aligned to 09:30
  → technical/*                    7 engines, each scores -100..+100
  → analysis/mtf_technical.py      runs all engines, reads last COMPLETE bar
  → analysis/mtf_alignment.py      one bias per timeframe → weighted MTF score
  → brains/technical.py            that score as a BrainSignal: why, from where, as of when
  → strategies/setups.py           names the trade: breakout / pullback / reversal / range
  → analysis/entry_risk.py         LONG / SHORT / WAIT + entry, stop and targets for that setup
  → analysis/risk_engine.py        sizing and hard limits (can veto)
       ↑ analysis/market_regime.py market context shrinks position size
  → analysis/signal_logger.py      records the decision in the trading record
    analysis/backtester.py         replays the same rules on history, into the backtest record
```

Planned layers (not built yet): database memory, execution engine, fundamental,
macro, news/sentiment, quant/ML models, a local LLM (Gemma 4) and a Meta Brain
that combines them.

## Folder map

```
trading-ai/
├── data/
│   ├── quotes.py              what it would cost to trade now, and how thin the name is
│   ├── assets.py              what the broker allows per symbol
│   ├── sector_map.py          which sector a symbol belongs to
│   ├── sectors.csv            the map itself, checked in
│   ├── bar_cache.py           local Parquet cache of downloaded bars
│   ├── history.py             long-history download + coverage report
│   ├── market_calendar.py     trading days, holidays, early closes
│   ├── validate.py            data quality checks (blocks bad data)
│   ├── fred.py                daily FRED series (VIX), cached and point-in-time
│   ├── account.py             the real Alpaca account: equity, positions, open orders
│   ├── stream.py              live WebSocket bars, quotes, trades
│   └── multi_timeframe.py     Alpaca bar download, session filter, 4H build
├── db/
│   ├── database.py            connect, migrate, dump the schema
│   ├── journal.py             record decisions and predictions; audit the record
│   ├── reports.py             reports on the record (trades not taken)
│   ├── provenance.py          which code, config and libraries a run used; rebuild it
│   ├── labeler.py             attach the real outcome once a horizon has passed
│   ├── migrations/            numbered schema migrations (source of truth)
│   └── schema.sql             generated, readable copy of the schema
├── technical/
│   ├── trend.py               EMA/SMA, slopes, crosses, trend strength
│   ├── momentum.py            RSI, MACD, Stochastic, Williams %R, ROC, ADX
│   ├── volatility.py          ATR, Bollinger, historical volatility (per-timeframe), regime
│   ├── volume.py              RVOL, OBV, MFI, A/D line
│   ├── price_action.py        candles, gaps, patterns, breakouts
│   ├── daily_levels.py        previous day / week and 52-week levels, from daily sessions
│   ├── vwap_support.py        session VWAP, support/resistance, level score
│   ├── market_structure.py    swings, HH/HL/LH/LL, BOS, CHoCH
│   ├── true_range.py          true range and Wilder averages, computed once per frame
│   └── sessions.py            shared session helpers (trading date, session start)
├── brains/
│   ├── technical.py           the MTF read as one BrainSignal
│   └── regime.py              the market's state as one BrainSignal
├── strategies/
│   └── setups.py              what kind of trade this is, and its entry and stop
├── analysis/
│   ├── mtf_technical.py       per-timeframe technical analysis
│   ├── mtf_alignment.py       multi-timeframe alignment and confidence
│   ├── entry_risk.py          entry qualification and trade plan
│   ├── risk_engine.py         portfolio risk gate
│   ├── market_regime.py       market and sector regime
│   ├── sectors.py             the eleven sector ETFs, ranked against SPY
│   ├── breadth.py             how many members are above their averages
│   ├── intermarket.py         rates, the dollar and commodities
│   ├── correlation.py         which names are really the same trade
│   ├── intraday_regime.py     what kind of day this is
│   ├── fundamental.py         SEC XBRL fundamentals
│   ├── backtester.py          no-look-ahead backtest
│   ├── backtest_sweep.py     the same rules over every cached symbol
│   ├── fills.py              what happened to a trade, defined once
│   ├── sweep_report.py       what separates winners from losers, if anything
│   ├── out_of_sample.py      the window nobody is allowed to look at yet
│   ├── robustness.py         how high a bar the searching has raised
│   ├── signal_logger.py       records a decision, then writes the CSV report
│   └── universe_scan.py       many-symbol scan with batched downloads
├── risk/
│   ├── breakers.py            automatic stops, each with a declared tier
│   ├── event_blackout.py      days when the market stops being about the chart
│   ├── event_sources.py       refilling the calendar from the Fed and BLS
│   ├── session_rules.py       what the clock allows
│   └── kill_switch.py         the one switch that stops everything
├── core/
│   ├── decide.py              THE one path from bars to a decision
│   ├── config.py              loads config.toml (read-only)
│   ├── text.py                readable numbers for reports (1st, 2nd, 3rd)
│   ├── signal.py              the BrainSignal contract every brain answers in
│   ├── timestamps.py          one definition of a UTC timestamp, for every layer
│   └── logging_setup.py       console + daily UTC log file for every run
├── reports/
│   ├── backtest_report.py     one command, one self-contained HTML report
│   └── charts.py              inline SVG; no CDN, no fonts, no fetch
├── docs/                      design decisions
├── tests/                     pytest suite and offline fixtures
├── logs/                      runtime output (git-ignored)
├── scripts/
│   ├── check_alpaca.py        account connection check
│   └── legacy/                old first scripts, reference only (not maintained)
├── config.toml                all tunable settings
├── pytest.ini                 test settings
├── requirements-dev.txt       test tools, pinned
├── requirements.txt           direct dependencies, pinned
├── requirements-lock.txt      full pinned environment
└── .env.example               template for secrets
```

## Known issues

Found in the 2026-09-15 code review; they are scheduled on the plan
(phase 2 and phase 10) and **make current signals unreliable**:

1. ~~VWAP accumulates over the whole history~~ Fixed 2026-09-17: session VWAP resets at every open.
2. ~~Market-structure swings never register on the latest bar~~ Fixed 2026-09-17: confirmed swings, persistent structure score.
3. ~~Historical volatility uses √252 on every timeframe~~ Fixed 2026-09-17: annualised with the
   bars-per-year of each timeframe, and intraday HV skips the overnight return, so HV20 on 5Min
   and on 1D are comparable.
   ~~"Previous day" and 52-week levels are wrong intraday~~ Fixed 2026-09-18: day-based levels are
   read from daily sessions and broadcast onto the timeframe being analysed.
4. ~~Intraday RVOL ignores the time-of-day volume profile~~ Fixed 2026-09-18: RVOL is measured
   against the median volume of the same slot of the session. On SPY 5-minute bars the old
   code called the 15:55 bar a "volume spike" in 99.8% of sessions; now the flag rate is flat
   across the day and the median RVOL spread from open to midday fell from 9.2x to 1.1x.
5. ~~No indicator was checked against a published reference~~ Fixed 2026-09-18: RSI now
   reproduces Wilder's own worked example (it was off by up to 19.8 points), the trend score
   runs -100..+100 instead of 0..100, and Bollinger uses the population deviation.
6. Fundamentals may compare the wrong fiscal periods; debt uses only the current portion.
7. ~~The backtest covers 10 days and 4 trades~~ Fixed 2026-09-28: a full sweep ran —
   31 symbols, 2024-09-11 to 2026-09-25, **10,152 signals and 7,898 trades**. See
   "What the first real backtest said" below. The sample is no longer the problem;
   what it says is.
8. **The entry rules have no measurable edge.** Mean gross R over 7,898 trades is
   −0.012 (t = −1.0), i.e. indistinguishable from zero before costs. Nothing downstream
   — sizing, regime, risk — can rescue an entry with no edge, so this is the thing to
   fix, and phase 7's remaining tasks exist to find out where the edge should come from.

## What a brain may say

Every brain — technical today; regime, fundamental, macro, news, quant and the
local LLM later — answers in one shape, `core.signal.BrainSignal`, so the Meta
Brain can combine answers it did not have to understand individually. The shape
is enforced by the contract, not described in a comment:

- **direction is the sign of the score.** Above zero is LONG, below is SHORT,
  exactly zero is NEUTRAL. They cannot disagree, because direction is not a
  second opinion. Conviction lives in `confidence`: a weak bullish read is LONG
  with a low confidence, never NEUTRAL with a score of +5.
- **abstain means "I don't know".** Then the score is exactly 0, the direction
  is NEUTRAL, and `weighted_score` is 0 — an abstaining brain cannot still pull
  the weighted sum. Its measured confidence is reported anyway, since a low
  confidence is usually what caused it. NEUTRAL *without* abstain is a
  different answer: "I looked, and there is no edge here."
- **every signal says why**, with at least one reason carrying a stable code,
  so reports can count which reasons keep appearing. A signal with a view also
  says **where from**, with at least one source. An abstention may have no
  sources: missing data is a common reason to abstain.
- **nothing is newer than the signal.** `data_as_of` and every source's `as_of`
  are at or before `created_at`.
- the horizon comes from `[brains].horizons`, a closed vocabulary — the Meta
  Brain cannot compare `5d` with `one week`.

```python
BrainSignal(brain="technical", symbol="AAPL", score=42.0, confidence=0.61,
            horizon="intraday", version="technical/1.0", data_as_of=last_complete_bar,
            reasons=[("htf_aligned", "Daily and 1H are both bullish.")],
            sources=[Source(kind="bars", ref="AAPL 5Min bars", as_of=last_complete_bar)])
```

The fields are exactly the columns of the `brain_signals` table, so
`journal.record_signal` stores a signal without translation and it comes back
equal. The tests put real signals through the real schema in both directions,
so the contract and the table cannot drift apart.

### The technical brain

`brains/technical.py` is the first brain to answer in it. Its score **is** the
MTF alignment score — no second formula is layered on top, because those
weights have never been validated out-of-sample (phases 4 and 7) and another
layer would only hide that. What the brain adds is the contract: a direction
that cannot disagree with the score, the horizon the view applies to (derived
from `[backtest].max_holding_bars`, not written down next to it), one reason
per timeframe plus the structural ones, and one source per timeframe dated
when that bar **closed** rather than when it opened. Every decision the signal
logger records now stores the brain's own signal beside it, so the record keeps
what each brain said and not only what was decided.

Its confidence answers a different question from its score. The score says how
strongly the evidence leans; confidence says how much of the evidence there
was, how much of it agreed, how fresh it was, and whether the timeframes
contradict each other. It is deliberately **not** a function of the score — the
MTF `confidence_score` mixes `|score|` in, which is why the brain does not use
it. The doubts multiply rather than average, because a contradiction destroys
certainty instead of being averaged away:

```
confidence = net_agreement x coverage x freshness x structure x volume
```

- **net_agreement** — the share of the timeframe weight leaning one way, minus
  the share leaning against
- **coverage** — the share of the weight that could actually be analysed;
  evidence you did not have cannot make you sure
- **freshness** — during a session, a bar older than `[validation].stale_after_minutes`
  for the fastest timeframe read costs proportionally (at twice the limit the
  brain is half as sure). Between sessions the last bar of the day *is* the
  newest thing there is, so age costs nothing then
- **structure** — what a contradiction between the timeframe groups costs
  (`[brains].structure_penalty`), since the weighted net score can hide one
- **volume** — a small trim when volume does not confirm

Below `[brains].min_confidence` the brain names **no side at all**: it abstains,
and keeps the read it was about to give in a `low_confidence` reason, so nothing
is lost. An abstention costs nothing; a weak direction costs a trade.

That threshold was measured, not chosen. Over the cached universe (31 symbols
at the 2026-09-16 close) the confidence came out bimodal — seven symbols
between 0.02 and 0.28, the other twenty-four between 0.48 and 0.94, and nothing
in between. Any threshold in that gap produces the same split; 0.35 sits inside
it. Whether those abstentions were *right* is a different question, and it
needs outcomes: phase 7.

## The real account

The risk engine used to size every trade against a made-up $100,000 with no
open positions. That made three of its rules decorative: portfolio exposure,
sector exposure and "you already hold this" can only bite when there is a real
book to bite on. `data/account.py` reads the real one — equity, cash, buying
power, `last_equity`, the account's blocks and flags, open positions and open
orders.

A fourth rule is new: **an open order in the symbol blocks a second trade**,
because an unfilled order is a position waiting to happen. A blocked account is
refused outright.

**There is no fallback to a pretend account.** If Alpaca cannot be reached,
`snapshot()` raises — a risk engine that silently sizes against an imaginary
balance is worse than one that stops. The pretend account survives only behind
`--demo`, for offline demonstration.

A short position's market value is negative at the broker; its **exposure is
not**, so it is read as an absolute value. Positions come back with
`sector: UNKNOWN` until there is a real sector map (later in phase 6).

## The day's loss counts what is still open

The daily-loss limit used to see closed trades only. On the pretend account that
was invisible; against a real book it is a hole you could drive a truck through
— three positions open and bleeding read as a *flat day*, so the fourth trade
was waved through. Worse, once the real account was wired in, nothing supplied
`daily_realized_pnl` at all, so the rule could not fire even on closed losses.

The day is now read in two ways, and the rule uses the **worse** of them:

| reading | what it is | why it alone is wrong |
|---|---|---|
| `realized_pnl` | only what was closed today | blind to open losses |
| `equity_change` | equity now vs. the previous close | open **profit** would unlock more trading |

Taking the worse of the two makes open losses bite without letting unrealized
gains buy anything — profit that has not been taken can evaporate in a minute.
This can therefore only reject more often than before, never less, which is why
it needed no backtest to be safe; `test_daily_loss.py` pins that property.

The split comes from each position's `unrealized_intraday_pl` — P&L since the
**previous close**, not since entry. For a position held overnight the two are
different numbers, and only the first one belongs in today's loss.

The limit is a share of equity at the **open** (`last_equity`), not equity now.
A limit measured against equity that is itself falling is one nobody can state
in advance: at 2% it would actually trigger at 1.96% of the opening balance.

## Which rules earn their keep

`risk_vetoes` existed from the first migration and was never written to. The
engine can refuse a trade for seventeen different reasons and none of them were
recorded — so the question the plan asks, *how often and why did Risk stop
the AI*, had no answer. Without it there is no way to tell the rules that earn
their keep from the ones that are decoration.

Every refusal now carries a **rule code as well as a sentence**. The sentence is
for a person and may be reworded freely; the code is for the report and may not.
Keeping them apart is the only reason the report can be grouped at all — and the
vocabulary is closed, enforced both in `RULES` and by a trigger in migration
0005, for the same reason setups' vocabulary is: a report that groups by rule
must not split one rule across three spellings.

Where several caps could have bound, the report says **which one did**.
"Risk, position, portfolio, sector, correlation, participation or intraday
margin limits allow no shares" is true and useless; `binding: sector_exposure`
is an answer.

**A refused plan is written down as a trade not taken, not as a trade.** The
gate runs *before* the record. The first version ran it after, and the record
then held a real LONG on AAPL and, three rows later, a veto saying the market
was shut — both cannot be true, and the damage reached past the report: the
labeller would judge it as filled, `trading_history` would count it as today's
entry and refuse the next trade on a 60-minute spacing rule, and the veto report
would never see its outcome, because that report joins on hypothetical
predictions and this one was marked taken. Phase 3 built the machinery for
exactly this: a refused plan becomes a `NO_TRADE` that keeps its candidate
direction and levels, so the labeller still answers *what would it have done* —
which is the whole point of recording a refusal.

`risk_vetoes.decision_id` is `NOT NULL`, so a veto is recorded *after* the
decision it belongs to. That constraint is worth keeping rather than relaxing: a
refusal with nothing to point at cannot be judged by an outcome later, and
forcing the order means every recorded veto has a decision whose result will
eventually argue with it. `python db/reports.py vetoes` shows that argument —
per rule, how often it fired and how the trades it blocked turned out. A rule
whose blocked trades would mostly have reached their target is a rule to argue
with; a rule that has never fired is not wrong, it is **untested against the
market**, and the report names those too.

`gather_inputs()` is the single place that assembles what the gate reads, used
by both the live command and the recording path. The gate itself never fetches
(a test pins that), but somebody must, and it has to be one somebody: two
callers assembling their own inputs is how a live path and a recorded path
drift until a rule fires in one and not the other.

## Shorting, and the rule that replaced the pattern day trader test

The plan asked for the PDT rule and noted that FINRA's recent changes should
be checked. They should have been: **the day-trade count and the $25,000
pattern-day-trader minimum were eliminated on 2026-06-04** (FINRA Rule 4210 as
amended, [Regulatory Notice 26-10](https://www.finra.org/rules-guidance/notices/26-10)),
replaced by intraday margin standards. Implementing the old rule as law would
have meant writing a repealed statute into a risk engine.

What replaced it is a real, checkable number: equity must cover the maintenance
requirement on open positions **throughout the day** — 25% of long market
value, 30% for short equity. That is now a size cap like any other. Worth
saying with a number rather than letting the rule look busy: with the 50% gross
exposure cap, required margin is about **an eighth of equity**, so this account
is nowhere near it.

The old test survives only as **respect for the broker's own flag**. Firms have
until 2027-10-20 to phase the new standards in and may keep applying the old
provisions meanwhile, and what rejects an order is the broker rather than the
rule book. So the refusal fires on `account.pattern_day_trader`, never on a
day-trade count of our own — asserting a repealed rule would be as wrong as
ignoring a broker that still enforces it — and the reason says the rule is gone
and why the guard is still there.

**Shorting asks the broker, because only the broker knows.** `shortable` is a
property of the listing; `easy_to_borrow` is a property of this morning, and it
is the one that decides whether the order is accepted. An asset we could not
read **refuses the short**: "I could not ask" must never be stored as "yes, go
ahead". That is a different answer from the correlation and liquidity rules,
which stand aside when their input is missing — because there, absence leaves
other caps in force, while here absence is the whole question.

## Days when the market stops being about the chart

Two kinds of event, and they are not variations of one thing. **An earnings
report belongs to one symbol** and blacks out that name. **FOMC and CPI belong
to the whole book**: at 14:00 on a Fed day every position is the same trade,
including the ones the correlation matrix calls unrelated — because that
matrix was measured over sixty-three *ordinary* days, and an ordinary day is
precisely what a Fed day is not.

Where the dates come from, and how sure we are:

| | source | window |
|---|---|---|
| `KNOWN` | the Fed's and BLS's own published schedules | narrow |
| `ESTIMATED` | the company's own SEC filing cadence | **wider** — the width *is* the uncertainty |
| `UNKNOWN` | nothing at all | — |

There is no free, reliable calendar of *future* earnings dates. There is a
free and reliable record of *past* ones: SEC's submissions feed, which this
project already trusts for fundamentals. A company reports on a rhythm, so the
next date is projected from the dates it has actually filed on — and four
filings are required, because two are a coincidence. The estimate's own
scatter widens the blackout window, so not knowing is paid for in caution
rather than hidden.

**Two ways a calendar fails, and both refuse.** It can be *expired* — past
`valid_until`. It can also be *incomplete*: holding one date while claiming to
cover six months, so its silence reads as "nothing ahead" for every week it has
no row for. That is the same failure arrived at from the other side, and it is
how a hand-added row can quietly disarm the guard. **A calendar may only vouch
as far as its last event**, checked when it is read, so `--add` and `--fetch`
are held to the same rule.

**And the rule that makes this a safeguard rather than decoration: a calendar
expires.** The sector map can be six months old and still be roughly true; a
calendar six months old is dangerous, because its silence reads as "nothing
ahead" when it means "nobody has looked". Past `valid_until` the module
reports `STALE` and entries are refused until someone refills it — never
treated as an empty calendar. The horizon is the **earliest** `valid_until` in
the file, not the latest, so one far-future row cannot vouch for a file nobody
has touched in a year. And a refilled calendar never vouches past its own last
date.

`data/events.csv` **ships expired on purpose.** No dates were written into it,
because they could not be verified from where the code was written, and
plausible-looking wrong dates in a safety file are worse than an empty one
that says so. The first `--fetch` fills it; until then the system refuses and
says exactly which command fixes it.

The FOMC parser reads **only two-day ranges**, after stripping every
parenthesis. Beside each past meeting the page carries `Minutes: PDF | HTML
(Released February 18, 2026)`, and reading those as meetings nearly doubled
the count — a minutes release is not a Fed day. A meeting that straddles a
month (`April 30-May 1`) keeps its second month, and one that straddles
December lands in the next year. An unscheduled one-day meeting is therefore
missed, which is the right way round: those are announced days ahead rather
than scheduled a year out, and a pattern loose enough to catch them is exactly
what let the minutes dates in. Two dates a day apart are then collapsed into the later one: the Committee
never meets on consecutive days as two meetings, so a pair like that is one
meeting seen twice — its first day picked up from somewhere else on the page,
which is what the 2027 block did with "January 26-27". That rule does not
depend on the page's wording, which is the point: every fix before it did, and
each one cost another look at the page.

`tests/fixtures/fomc_page.txt` is text captured from a live `--diagnose`, so
the parser is tested against the real page.

Both pages are parsed **after the tags are stripped**, not through them: the
Fed lays a meeting out as separate cells — `<td>January</td><td>27-28</td>` —
so a pattern matching "January 27-28" never sees it while the markup is still
there. The first live run failed for exactly that reason, and `--diagnose`
exists so the next such failure is fixed by looking at the page rather than
guessing at it twice.

The fetchers **refuse rather than cope**, and the test is the **spacing** of
consecutive dates, not how many there are in a year. A yearly rate is fragile
exactly where it matters: BLS publishes about a year ahead, so by September only
three future CPI dates remain and any rate over their 57-day span is nonsense.
Spacing belongs to the schedule itself. It also catches what a count would miss
by luck — a minutes release three weeks after a meeting, or one meeting read
twice a day apart, both break the rhythm whatever the total. Either every source
works or the file is untouched; a half-filled calendar is a file that looks
fresh.

BLS writes its dates as `Dec. 18, 2025` and `Sep. 11, 2026`. Only May is never
shortened, which is why it was the single date the first parser found — and a
three-letter prefix is accepted only for a short word, or "Marketing 15, 2026"
would become March. `tests/fixtures/cpi_page.txt` is that page's real text too.

**The horizon stops where the thinnest source does.** The Fed publishes more
than a year ahead and BLS about a year, so taking the last date overall would
have the calendar vouching for months in which it knows every Fed day and no
CPI day — which reads as "no CPI ahead" on the morning of a CPI release. A
calendar may only speak for a period it knows *every kind* of event in, checked
the same way when it is written and when it is read.

Dates are read as **New York days**. At 20:00 in Central Time it is already
tomorrow in UTC, and a blackout that slipped a day would open exactly the
session it meant to close.

## The sector of a symbol

Every position used to come back labelled `"Technology"`, because that was the
demo account's one setting. So the 25% sector cap either never bound or put
every holding in one bucket — and the second is worse, because it looks like
it is working.

`data/sectors.csv` is a checked-in fact, not a lookup. Alpaca publishes no
sector. SEC publishes SIC codes, which are an older and different taxonomy
from the GICS scheme our sector ETFs track, and silently mixing the two would
file a stock in a bucket its own sector ETF is not in. A file we maintain is
the honest version of a fact we cannot fetch — and it must be replaced by
something automatic before phase 16 widens the universe to hundreds of names.

Three decisions inside it:

**The names are exactly `[sectors.etfs]`'s names.** A second spelling of
"Technology" would split a risk bucket in half without anyone noticing, so the
loader refuses any sector it does not recognise.

**A broad index is not a sector.** SPY is about a third technology; filing it
under Technology would count a diversified index against one sector's cap and
let two broad indices sit outside each other's. `BROAD_MARKET` is its own kind
of exposure.

**An unmapped symbol has no sector, and no sector means no trade.** That is
not caution about the market — it is caution about ourselves: an unmapped
symbol means the file is out of date, which is an operational mistake and
should be loud. A test asserts the whole configured universe is mapped, so the
refusal can only fire on something genuinely new. A *held* position with no
sector is different: it cannot be refused, it is already owned, so it counts
against whichever sector is being tested — the reading that constrains most.

Every row carries the date it was checked, because GICS reclassifies:
Communication Services was created in 2018, and payment processors moved to
Financials in 2023.

## Liquidity — correct, tested, and inert until phase 16

Said first, because it is the honest state of this filter: **none of these
thresholds can bind on today's universe.** Over the 32 cached symbols the
thinnest name turns over $212M a day and the cheapest trades at $39, so every
floor below excludes exactly zero of them. They are written from principle
rather than measured, and they start to matter when the universe widens.

| rule | value | where it comes from |
|---|---|---|
| `min_price` | $5 | the Reg T marginability line, below which borrow, increments and spreads all change character — a rule of the market, not a taste |
| `min_dollar_volume` | $20M | a convention from practice; it says so |
| `max_participation_pct` | 1% | the rule that actually scales — a position should be a small slice of a normal day |
| `max_spread_r_fraction` | 10% of 1R | **provisional** |

**The spread is judged against the risk, not in cents.** A $0.15 quote is
cheap against $2.00 of risk per share and ruinous against $0.20, because the
spread is a toll paid out of the same budget. Reusing `[entry].min_reward_risk`
alone would allow *half* of 1R — at a 2R target, `(2−x)/(1+x) ≥ 1.0` gives
`x ≤ 0.5` — which is absurd in practice and says more about `min_reward_risk =
1.0` being low than it does about spreads. Both bounds apply and the tighter
wins.

**Participation caps size; it does not refuse.** Being 2% of the tape is a
reason to trade less, not a reason the name is untradable. It also cannot bind
on this account: with a $20M floor and a 10% position cap, the position cap is
tighter until equity passes **$2M**. A test states that crossing point rather
than letting the rule look busy.

Outside regular hours IEX often carries only one side of the book — a bid and
no ask — for everything but the most liquid names. That is the clock, not bad
data, so it is reported as "no spread to read" rather than as a warning about
the quote. A genuinely **crossed** quote (ask below bid) still warns.

Volume comes from the **median** of recent daily dollar volume, never the
mean: one earnings day can triple a mean and keep a thin name looking tradable
for a month. And volume and the quote are kept apart, so a missing quote can
never make a liquid stock look illiquid — each missing piece silences only its
own rule.

## What the clock allows

Two rules are structural and one deliberately is not.

**Outside regular hours, nothing.** Every number here is built from RTH bars —
VWAP resets at 09:30, the opening range is the first hour, the volume baseline
is a time-of-day profile. A decision taken at 04:00 would be made from
instruments that do not describe 04:00.

**Near the bell, no new entry.** A position opened in the last minutes cannot
be managed: it is either flattened at the close or carried overnight, and
there is no overnight policy. `no_entry_minutes_before_close = 30` is the
10-minute flatten window plus 20 minutes of working room, and a test pins that
it can never be shorter than the flatten window — an entry must never be
opened into its own forced exit. Both are measured backwards from **the day's
real close**, read from the calendar, never from the number 16:00: about three
days a year the bell is at 13:00, and a rule measured from the wrong one would
let trades through exactly on the thin days.

**At the open, no ban — half size.** This was measured rather than assumed.
Over two sessions *every* entry signal the engine produced was already on
within two minutes of the open, because the score comes from daily and 4H
structure that does not change when the bell rings. A time ban would not
filter a bad signal; it would postpone a decision already made, and the real
opening risk — the spread — is filtered directly by the liquidity rules.

The session whose shape is read is the one `at` falls in, taken from `at`
itself and not from the last completed bar. That distinction was a live bug:
before the first bar of a session closes, the last completed bar belongs to
the *previous* session, so at 09:31 on Monday the reading came back as Friday's
shape with 390 minutes elapsed. "The day has not shown itself yet" therefore
never fired in the minutes it exists for, and the engine sized as though the
day were known — the guard below was quietly disarmed exactly where it matters.
A day with no bars of its own is now an honest `UNKNOWN`.

What *is* missing at the open is the day type: `analysis/intraday_regime`
cannot say what kind of day it is for the first `min_minutes`, and a trend day
and a range day punish opposite behaviour. So the rule is tied to **"the day
type is unknown"**, not to the clock — which is true for the first hour, and
stays right on a day when the reading is missing for some other reason.
Unknown day ⇒ `unknown_day = 0.50`, the same justification as `unknown_regime`:
sizing down on "I don't know" can only reduce risk.

Two doubts take the **smaller cut, not their product**. Every multiplier here
already means "half size because of X"; multiplying them would quietly
redefine each number as a factor rather than a size.

A caller that passes no `day_type` is a caller that does not know it, so it
gets the reduced size and a reason saying so.

The checks run **world first, then account, then this plan**. A shut market
refuses every plan, so answering "no qualified trade plan" would name a reason
that was never the binding one — the same failure as a report that confuses
missing data with a missing question.

## Overtrading, and why the reason is the opposite of the obvious one

Before choosing any number, the engine was walked bar by bar over cached data
to see how often it changes its mind. Over 85 five-minute closes on two
symbols it changed it **zero times**: AAPL read LONG for 47 bars straight,
NVDA WAIT for 38.

So the signal is not jumpy — it is persistent, and that inverts the motive.
A minimum spacing between entries is not a noise filter; there is no noise to
filter. It is there because the moment a position closes at a loss, the same
signal that just failed is still on, and without a pause the system re-opens
the trade it was just stopped out of. That is revenge trading arrived at by
discipline rather than by emotion, which makes it no cheaper.

| limit | value | where it comes from |
|---|---|---|
| `max_trades_per_day` | 4 | **derived**: four full losses at 0.5% exhaust the 2% daily loss limit, so past four the count is no longer what binds on a losing day |
| `cooldown_minutes_after_loss` | 30 | **provisional judgement** — no record of losses exists to measure against |
| `min_minutes_between_entries` | 60 | **provisional**: a second entry in one name waits for a new 1H bar |

The cooldown applies to every symbol, not only the one that lost: a tilt is
not symbol-specific. The spacing applies per name. And throughout,
**hypothetical predictions are excluded** — a trade that was not taken did not
use up the day's count, cannot have lost money, and did not enter a symbol.

## Names that are really one trade

NVDA + AMD + SMH is one position wearing three tickers, and neither the
per-name cap (10%) nor the per-sector cap (25%) catches it — SMH is an ETF and
may not even carry the same sector. So the engine caps the **combined risk** of
a candidate and everything it piles onto.

The cap is derived, not chosen. For n equal positions at correlation ρ, the
size whose risk equals one full position is `C·√(n/(1+(n−1)ρ))`. Over the
cached universe the pairs that clear `pair_high` run 0.75–0.95, and across
n = 2…∞ that formula gives 10.26%–11.55% of equity. `max_correlated_risk_pct
= 0.11` sits inside the band for every n and ρ in that range.

Three judgements make this useful rather than dangerous:

**The group is direct, not transitive.** `correlation.clusters()` chains A–B–C
into one group, which is right for a report and wrong for a cap: over the
cached universe it put CAT and XLK in one seven-name cluster, and their own
correlation is −0.07. A holding joins the group only when it is *directly*
correlated with the candidate.

**An unmeasured pair counts as the same trade** (`unmeasured_correlation =
1.0`), never as an unrelated one. Assuming zero would take the most risk
exactly where we can see the least.

**Direction decides whether it concentrates.** The effective correlation is
ρ × direction × direction, so a short in a name that moves with your long is a
hedge, not a pile-on. A negative effective correlation is then clamped to zero
inside the sum: an estimated hedge removes a restriction but never buys extra
size — the same reason open profit does not unlock trading.

If no correlation measurements are supplied the rule does not silently
restrict everything; it stays out of the way and says so in the decision's
reasons, because a risk control that is quietly off and one that is quietly
absolute are equally bad.

## Circuit breakers

A breaker is not one thing, and collapsing them into one boolean gives you
either a system that shrugs off a month of losses or one that sulks after a
dropped packet. Each declares a **tier**:

| tier | lasts | breakers |
|---|---|---|
| `condition` | while it is true; clears itself | stale data, API error burst, extreme volatility |
| `session` | the rest of today; tomorrow is clean | N consecutive losses |
| `kill` | until a person clears it | weekly / monthly drawdown |

The mapping follows one rule: **the longer the evidence window, the harder the
lock.** A burst of API errors is seconds of evidence and means the network
hiccuped. A monthly drawdown is a month of evidence and probably means the
strategy is wrong — which code running that strategy must not forgive by
itself.

Nothing latches in memory. A `session` breaker reads the record, so it clears
at the next session with nobody resetting anything and a restart cannot lose
it. The only state that outlives a process is the kill switch file.

Three details worth the words:

**Consecutive losses asks "did it happen today", not "is it true now".** A win
after the third loss does not un-happen the third loss; a breaker that can be
talked out of itself by one lucky exit is not a breaker. Only trades that were
actually taken count — a hypothetical prediction never lost money.
`[breakers.consecutive_losses].count = 3` is **guessed, not measured**: two
labelled outcomes exist in the whole record. Phase 7 revisits it.

**Extreme volatility needs a high percentile *and* a high level.** Over 9,028
sessions of VIX (1990–2026) the 95th percentile alone fired on 7.40% of days —
but VIX at those moments ranged 14.6 to 82.7, because half of them were calm
markets that had merely stopped being *very* calm, and refusing to trade in a
calm market is not risk control. 28 is the median VIX among 95th-percentile
days, so requiring both removes exactly those 336 impostors and leaves 3.68% of
sessions: 1998, 2001–02, 2008, 2011, 2020, 2022. `HIGH_VOLATILITY` already cuts
size to 25%; this is the level that stops entry altogether.

**The drawdown breaker has no opinion without history.** Fewer than
`min_sessions` equity points and it does not trip. Throwing a permanent switch
on an absence of evidence is the wrong kind of caution.

Every trip is recorded in `breaker_events` (append-only, migration 0004),
including the ones that clear by themselves — a condition that blocked trading
for ten minutes and then vanished is exactly what nobody remembers and
everybody needs later.

## The kill switch

    python risk/kill_switch.py status
    python risk/kill_switch.py engage --reason "the regime data looks stale"
    python risk/kill_switch.py release --confirm

Three properties are the whole device:

**It lives in a file, not in memory.** `[kill_switch].file` is read fresh on
every check, so `touch data/store/KILL_SWITCH` from any terminal stops a system
that is already running, and a restart does not forget. A cached boolean would
miss a switch thrown in another shell, which is the only way it will ever
actually be thrown.

**The file is written before the broker is touched.** Cancelling orders can
fail — the network is exactly what tends to be broken when somebody reaches for
this switch. Blocking new entries cannot fail, so it happens first, and the
report says plainly what did *not* get done. A switch that cancels orders and
then dies without blocking entries is worse than none.

**Nothing releases it but a person.** No expiry, no clearing at the next open,
and `release()` refuses anything but an explicit confirmation. A test scans the
codebase to make sure no module ever calls it. A switch that resets itself is
not a kill switch, it is a pause.

An unreadable or hand-made file counts as **engaged**: in doubt, a safety
device stops.

Open positions are **kept** by default (`[kill_switch].position_policy`).
Liquidating is itself a trade, at market, at the worst possible moment, and
this switch exists to stop the system from trading. `"flatten"` opts in.

The risk engine checks the switch first — before the account, before the plan,
before the market analysis — so "stopped" means now, not in thirty seconds when
the data finally arrives.

Unit tests cannot prove the *broker* goes quiet, so `scripts/kill_switch_drill.py`
does it for real on the paper account: one limit buy of a single share at $1.00
(no such print exists, so it cannot fill), then the switch, then a check that no
open order remains and the risk engine refuses. It deliberately leaves the
switch engaged and tells you to release it yourself.

## The fear gauge

The regime report carries the market's own volatility reading, not only one
inferred from price. VIX is not on Alpaca, so it comes from FRED (`VIXCLS`, the
daily close). The tradable VIX ETFs were rejected for this: VIXY and VXX roll
futures and drift away from the index, which would make a historical percentile
meaningless. If an intraday fear reading is ever needed it belongs *beside* VIX
under its own name, not in place of it.

One rule governs the whole thing: **a value dated D is that day's close, and it
does not exist until that session has closed.** `fred.as_of(series, moment)`
returns the last value whose session close is at or before `moment`, so a
regime built at 11:00 reads yesterday's VIX. Without that, every backtest
touching a daily series reads the future.

The reading is **reported, not acted on**: the regime label still comes from
what SPY, QQQ and XLK are doing. Letting VIX move that label changes live
decisions and has no evidence behind it yet. What it does give us now is a
report that can say the two disagree.

```
VIX : 16.28 (NORMAL, 43rd percentile of 252 sessions, close of 2026-09-23)
```

## Which parts of the market are being bought

Eleven SPDR sector ETFs, each measured **against the market it is part of**,
never on its own. Absolute return says almost nothing: in a selloff the sector
that falls least is the one being bought, and in a rally the sector that rises
least is the one being sold. So every number in `analysis/sectors.py` is a
ratio to SPY.

Two of them per sector, the pair a Relative Rotation Graph is built from:

- **ratio** — where the sector's strength against SPY sits compared with its
  own recent average, as a percentage. 100 means "exactly as strong against SPY
  as it has been this quarter".
- **momentum** — how many points of that ratio it gained or lost over the last
  month. A sector can be strong and fading, or weak and turning.

Together they name the phase: `LEADING`, `WEAKENING`, `LAGGING`, `IMPROVING`.
That is what sector rotation actually refers to — money moving around the
market, rather than one sector going up.

```
  # | ETF  | Sector                 | Ratio | 1M chg | vs SPY | Phase
  1 | XLE  | Energy                 | 108.16 |  +2.17 |  +4.73% | LEADING
  2 | XLC  | Communication Services | 102.44 |  +5.74 |  +4.38% | LEADING
 ...
 11 | XLU  | Utilities              |  93.50 |  -2.31 |  -4.06% | LAGGING
```

Like the VIX, this is reported with the regime and does not move the regime
label. A sector that cannot be measured — too little shared history — is left
out of the ranking rather than ranked with a blank.

## How many names are doing well

An index can rise while most of its members fall. Neither the index nor the
sector table can see that, and for the same reason: SPY is cap-weighted and
Technology is roughly a third of it, so when Technology leads hard the weighted
excess returns must sum to about zero and almost every other sector is
"lagging" *by arithmetic*. Ten sectors lagging is one signal seen ten times.
Breadth is a different signal, because it **counts members instead of weighting
them**.

- the share of members above their own 50- and 200-session averages
- how many rose and how many fell on the last closed session, and the running
  total of that difference
- whether the index rose while that share fell — `NARROWING`, the reading that
  actually matters

A member without enough history is left out of the count rather than counted as
a "no": absent from the question, not evidence for one side of it.

**The honest limit**: this project has no S&P 500 member list yet (phase 16
builds one). Breadth is measured over the individual stocks of the research
universe — the ETFs are excluded, since an index fund is not a member of the
market but a slice of it — and every reading carries `breadth_universe` and
`breadth_members`, so a sixteen-name figure can never be read as the
five-hundred-name one.

The whole market picture — regime, VIX, sector ranking and breadth — is written
to the `regimes` table each time `market_regime.py` runs: one append-only row
for the market with everything in its `inputs`, and one row per sector. So
"what did the world look like when this decision was made" is answerable from
the record alone.

## What the rest of the world is doing

Four things move underneath every equity decision: the price of money (the 2-
and 10-year Treasury yields and the shape between them), the currency stocks
are priced in, and the two commodities that feed through into everything else.
None of it is a trading signal — it is context, stored with the regime so that
later work can ask whether the context mattered.

Sources are mixed deliberately. Rates, the dollar index and crude come from
FRED because they are *published series*, not tradable funds; a fund that rolls
futures drifts away from the thing it is named after, which is exactly why VIXY
was rejected for the VIX. Gold is the one exception — FRED's LBMA gold series
were discontinued — and GLD is a physically backed trust rather than a futures
roll, so it tracks spot closely enough to stand in. A test pins that gold is
the *only* series allowed to come from a fund.

A yield moves in **basis points** and a price moves in **percent**, so each
series declares which it is: a 2-year going from 3.50 to 3.75 moved 25 bps, not
7%. The two legs of the curve are read only on the dates they share, so the
spread is never the difference between two different days. Everything obeys the
same point-in-time rule as the VIX.

```
2-year Treasury       :      3.19 %        -0.3 bps over 21 sessions (FALLING, 9th pct)
10-year Treasury      :      4.25 %       -10.9 bps over 21 sessions (FALLING, 47th pct)
10y - 2y curve        :     105.3 bps     (STEEP, -10.6 bps)
```

## Which names are really the same trade

Two positions in names that move together are not two positions. The risk
engine needs this: the scan of 2026-09-16 wanted twenty-two short positions at
once, and nearly all of them were the same short.

Measured on daily **log returns**, not prices — correlating price levels would
mostly measure that both went up over the year, which is not the question.

- the **matrix** of every pair over the last `window_sessions` returns
- **clusters**: groups joined by any link at or above `pair_high`. A chain
  counts — if A moves with B and B with C, all three are one group even when A
  and C are not directly linked. For sizing that is the conservative reading,
  and conservative is the point.
- the **average pairwise correlation** for the whole universe. When it rises,
  diversification is failing everywhere at once, which is itself a market state.

A pair without enough overlapping history is left **unmeasured rather than
assumed uncorrelated** — that assumption is the one that understates risk.

On the cached universe the closest pairs are exactly the ones you would expect
— QQQ/XLK 0.95, SPY/QQQ 0.89, XLE/XOM 0.87 — and the average pair sits at 0.14,
which is `LOW`: a dispersed market where names are moving on their own, not a
risk-off market where everything moves together.

The matrix is stored with the regime each run, and each name also gets its own
`regimes` row saying whether it is `GROUPED` or `ALONE` and how correlated it is
with everything else — so phase 6 can ask the question without parsing JSON.

## The market's state, as one output

Phase 5 built five instruments that look at the market from different angles.
`brains/regime.py` turns all of it into one `BrainSignal`, so the Meta Brain and
the Risk Engine read the market from **one output** instead of each forming its
own opinion. The score is the regime's own `market_score` — no second formula.

Confidence is where the honest part is. It is **not** the agreement of SPY, QQQ
and XLK: all three are tech-heavy, roughly half the weighted exposure being
Technology, so their agreement is the same evidence counted three times. What
raises confidence is corroboration from instruments that are *not* the score:

```
confidence = coverage x corroborators x calm x (0.5 + 0.5 x corroboration)
```

`corroboration` averages the evidence from breadth and the sector ranking, each
mapped to −1…+1. **The scale matters**: a share of one half is not
half-confidence, it is *no information* — half the members on each side says
nothing about which way the market is going. So shares become evidence, `2s−1`,
where +1 agrees, −1 disagrees and 0 is silence. An instrument that is missing
says nothing *and* costs, through `corroborators`: having less to go on is a
reason to be less sure.

Below `[regime.brain].min_confidence` the brain abstains, and the Risk Engine
cuts the size on that. **That rule needs no backtest**: sizing down on "I don't
know" can only lower risk, never raise it.

The threshold is this brain's own, because the technical brain's was measured
from a different distribution. Measured here over 48 readings from March to
September 2026, confidence ran 0.27 to 0.67 and was unimodal — no gap to cut at.
The *principled* cut would be 0.50, the point where the independent evidence on
net **disagrees** with the score — but that fires on two days in three, because
a cap-weighted score and a count of members structurally disagree in a
mega-cap-led market, and penalising that every day would be a strategy change
dressed up as a signal. So the threshold sits at the bottom of the distribution
instead: it abstains on the clearest contradictions and stays quiet otherwise.
Provisional, and revisited in phase 7.

## What kind of day this is

A trend day and a range day punish opposite behaviour: on a trend day price
leaves the opening range and keeps going, so fading the break loses; on a range
day it returns to the middle all session, so chasing the break loses. The weekly
regime cannot tell them apart — both happen inside a BULL market.

The shape of the day is read from the first hour's high and low, then:

| | |
|---|---|
| `TREND_UP` / `TREND_DOWN` | price left the opening range and is still outside it |
| `REVERSAL` | price broke **both** sides |
| `RANGE` | it never held a break — including a break that came back, which is a failed break |
| `UNKNOWN` | less than `min_minutes` of the session has passed |

A break only counts once price is `trend_excursion` opening-range widths beyond
the range, so one bar poking out is not a trend day. Before the first hour is
over the answer is `UNKNOWN`, and that is not a failure — the day genuinely has
not shown itself, and a label invented at 09:35 would be noise sold as
information.

Intraday breadth (how many members are up on the day) is **optional**: the shape
of the day is legible from the proxy alone, and a single-symbol scan should not
have to fetch a whole universe to know it.

The reading is recorded on its own clock — `record_intraday_regime`, separate
from the daily snapshot, because the shape of the day changes as the day goes
on — and every decision points at the row that was true when it was made
(`decisions.regime_id`). So "what kind of day was that decision made in?" is
answerable for every intraday decision without guessing.

The same session, read twice on 2026-09-16: a `TREND_UP` at noon with 75% of
members up, and a `REVERSAL` by the close with 44% up. That is why it is read
point-in-time.

## What kind of trade this is

Every candidate trade used to be planned the same way: enter at the break of
the 20-bar resistance, stop under the 20-bar support or 1.5 ATR, targets at 1R
and 2R. That is a *breakout* plan, and it was being applied to trades that were
not breakouts — most visibly to a pullback inside a higher-timeframe trend,
where chasing the break is exactly the wrong entry.

So a trade now has a name, and the name decides the geometry
(`strategies/setups.py`):

| setup | what it is | entry | stop | target |
|---|---|---|---|---|
| `breakout` | price leaves its range in the candidate direction | on the break | under the base it broke from | 1R / 2R |
| `pullback` | the higher timeframes lean one way, the faster ones lean back | where the move is pausing — no chasing | under the swing that would deny the trend | 1R / 2R |
| `reversal` | market structure changed character | same as a pullback | **wider** — counter-trend is noisier | 1R / 2R |
| `range` | nobody is in control | at the edge | just *outside* the edge | the **other edge**, since the reward in a range is its width |

The more specific claim wins, so a change of character is a reversal even if it
also broke a level, and a break the fast timeframes are fighting is a pullback
rather than a breakout. When none of the four fits, the setup is `NULL` and the
old geometry is used unchanged — an unnamed trade is planned exactly as before.

The name is written with the decision (`decisions.setup`), the schema refuses a
name nobody defined, and `setup_performance` groups labelled outcomes by setup
and by whether the trade was actually taken. That view is the point of naming
trades at all: later, the record can say which kinds worked.

Whether these rules are *better* is a question only outcomes can answer. On the
cached universe they changed 12 of 20 plans, all pullbacks, cutting risk per
share by 21–81% — the entries became fillable, where the old rule put a short's
limit *below* the market, which is part of why half the labelled sample never
filled.

### When the stop is too far away

A stop at the structural level is sometimes a very long way from the entry, and
then the trade is not worth taking at this price. Such a plan is **refused, not
tightened**: a stop moved off the level that would actually prove the idea
wrong no longer marks anything, and only guarantees the loss. Two bounds apply
and the tighter one wins — `[entry].max_stop_pct` (as a share of the entry
price) and `[entry].max_stop_atr_multiple` (in ATR14 of the level timeframe) —
plus `min_reward_risk`, because a plan that risks more than it can win is not a
plan. The blocked trade becomes a WAIT that still carries the levels it would
have used, so the labeller can later say whether refusing was right, and
`db/reports.py not-taken` counts how often each bound fired.

There is no matching lower bound, because one already exists by construction:
the stop is the *further* of the structural level and `stop_atr_multiple` ATR,
so it can never be closer than that multiple. Measured over the cached universe,
every stop came out between 1.5 and 10.4 ATR.

The bounds themselves were measured, not chosen: over that universe the body of
the distribution runs 0.24%–2.21% of price and 1.5–10.4 ATR, and the defaults
cut the tail (three of seventeen trades) without touching the body. Whether
those three deserved to be refused is, again, phase 7.

## The trading record (database)

Everything the system sees, decides, predicts, sends and receives goes into one
SQLite file, `data/store/trading.db` (backtests use `data/store/backtest.db`, so
they never mix with the trading record).

```bash
python db/database.py              # create or upgrade the database
python db/database.py --backtest   # the same for the backtest database
python db/database.py --dump       # regenerate db/schema.sql after adding a migration
```

The schema is built by numbered migrations in `db/migrations/`; `db/schema.sql`
is a generated copy to read. The database enforces its own guarantees:

- decisions, predictions, vetoes, orders, fills and the rest are **append-only**
  — an edit or a delete is refused; a correction is a new row
- an order is refused unless a prediction for its decision was written before it
- a WAIT / NO_TRADE / ABSTAIN decision can never place an order
- fills can never add up to more than the order; a client order id is used once
- timestamps must be UTC ISO-8601, JSON must be valid, values must be in range

`db/journal.py` is how the system writes into it. `record_plan` stores an Entry &
Risk plan as a decision and, for LONG or SHORT, its prediction — reference price,
target, stop, confidence, rationale and a horizon of `[backtest].max_holding_bars`
bars counted in trading minutes — in one transaction, stamped at the moment of
decision. A trade decision therefore never exists without its prediction, and
the schema refuses any order placed before it.

```bash
python db/journal.py --audit              # every trade predicted before its order and fills?
python db/journal.py --audit --backtest
```

Both entry points write there, and the CSV files are only a report of what was
written. `analysis/signal_logger.py` opens a `scan` run, records the decision and
its prediction, and then appends the same line to `logs/signals.csv`.
`analysis/backtester.py` opens a `backtest` run against `data/store/backtest.db`
and records every replayed trade as a decision, a prediction, an order and its
fill, so a backtest can be audited and labelled exactly like a live decision —
and a test proves a backtest can never reach the live trading record.

A WAIT is recorded with the trade it did not take: a hypothetical prediction in
the candidate direction with the levels it would have used, or, when there was
no direction at all, a NEUTRAL marker from the last close. Each WAIT carries the
codes of the rules that blocked it (`low_confidence`, `high_conflict`,
`few_confirmations`, ...). Hypothetical predictions can never back an order.

```bash
python db/reports.py not-taken                    # which rules block trades, and were they right?
python db/reports.py not-taken --since 2026-09-01 --csv not_taken.csv
```

Every run records exactly what it executed: the git commit, and if the tree had
uncommitted changes, the patch (tracked changes and untracked files — never
ignored files such as `.env` or `data/`); the exact bytes of the config it
parsed; and the Python, SQLite and library versions. The git state is pinned
when the process starts, so a `git pull` under a running loop cannot rewrite its
record. Paper and live runs refuse to start from uncommitted code.

```bash
python db/provenance.py show --decision 42            # which code and config made decision 42
python db/provenance.py show --run 7 --config --patch
python db/provenance.py rebuild --run 7 --into /tmp/run7   # the exact source tree, byte for byte
```

Once a prediction's horizon has passed — and only then — the labeler attaches
what really happened, from the bars: `target`, `stop`, `horizon`, or `no_fill`
when the market never traded at the entry, with R, return and the furthest move
each way. A bar that covers the stop counts as a stop even if it also covers the
target: inside one bar the order is unknowable, so the loss is assumed.

```bash
python db/labeler.py            # label every prediction that is due
python db/labeler.py --dry-run
```

## What happened to a trade, defined once

The backtester and the outcome labeller were asking the same question of the same
bars and answering it differently. The labeller required a bar whose range
contained the entry price and watched for the stop from that bar onwards. The
backtester assumed every entry filled — at a price the market may never have
traded — and started watching one bar later, so a trade could not be stopped on
the bar it entered on. A backtest that counts trades the market never gave you
measures a strategy nobody could have run, and comparing it afterwards with a
live record scored by different rules compares nothing.

`analysis/fills.py` is now the only answer, and both callers ask it there. Three
rules, each the pessimistic reading:

* **A fill needs a bar whose range contains the entry.** An entry price is a
  price, not a wish. A signal the market never filled is reported as `NO_FILL`
  with no profit, no loss and no R — counted, because how often the market
  refuses you your own price is a property of the strategy, but never averaged
  in with trades that happened.
* **Watching starts on the filling bar.** Price was inside that bar's range, and
  so was everything else the bar did. Skipping it hands back a free bar of
  protection nobody had.
* **A bar that could be either is a stop.** Intrabar order is unknown.

The decision is taken at the *close* of the signal bar, so the first bar that can
fill it is the next one — the old code checked the fill against a bar that had
already finished, which is reading the past. `_trade_metrics` reports `signals`,
`trades`, `never_filled` and `fill_rate_pct` side by side so the two can never be
confused again. The labeller's 23 tests pass unchanged: its behaviour was already
the right one, it was simply the only place that had it.

## Enough trades to argue with

Four trades in ten days is not evidence (known issue 7). `analysis/backtest_sweep.py`
runs the same entry rules across every symbol in the local cache — 31 names, two
years of 5Min bars — writing one file per symbol to `logs/backtests/sweep/`. Each
symbol is skipped if its file exists, so a run can be interrupted and resumed, and
`--estimate` measures the cost and prints it before anything long starts, because a
batch whose length nobody knows is a batch nobody starts.

A file means "this symbol was swept", and that has two consequences. A symbol with
no usable cache writes **no file**, because a resumed run skips whatever has one and
a hole in the evidence recorded as done is worse than no evidence. A symbol that was
swept and found nothing writes a **row-less file with the real columns** —
`SIGNAL_COLUMNS`, pinned by a test against the row `signal_row()` actually builds —
so "nothing found" is a positive statement that still concatenates. And a trial run
(`--limit`) should be pointed elsewhere with `--out`: a truncated `AAPL.parquet` in
the real folder is indistinguishable from a finished one.

Three things decide whether that is even possible, and all three were measured
rather than assumed:

* **One evaluation costs about 0.6 seconds**, and the two halves of that answer
  to different things. The analysis itself is roughly 219 column assignments into
  a DataFrame per timeframe, so it scales with the number of indicators and not
  the number of bars — a 500-bar window and a 2,000-bar window cost the same, and
  rewriting seven engines that G1 already validated is not a price worth paying.
  Selecting the bars was the other half, and it *did* scale with history: the
  filter timed every bar in the frame, which cost nothing on two years and 1.6 s
  on five, 1.2 s of it in the 1Min frame alone. Completion times rise with the
  index, so the complete bars are a prefix and a binary search finds the boundary
  in a handful of probes — 1.639 s to 0.013 s, checked against the old filter at
  528 real timestamps and pinned by a test. Beyond that the lever is parallelism.
* **A bounded warmup is numerically safe.** Over a 2,000-bar tail every indicator
  matched its full-history value to eleven significant figures; EMA200 differed by
  7e-9. An EMA's memory of the distant past is not measurable at that distance.
* **The bars come from the local cache, not from Alpaca.** The history is already
  on disk; asking for it again would be slow, rate-limited and no more true.

The timeframes are built the way the live engine builds them — 1H aggregated from
15Min at the session open, 4H from 1H at the 13:30 split — rather than a second
way that happens to agree. (The second way was checked: 1,007 4H blocks of AAPL
matched to the cent. Agreeing today is not the same as being the same code.)

### The sampling trap, and the wrong version of the guard

Evaluating every bar of two years across 31 symbols is not affordable, so the
sweep samples every *n*th 5Min bar. That invites a specific error: a regular
session is 78 five-minute bars, so a stride of 78 evaluates once a day and always
at 09:30, and whatever it measures is a fact about the open rather than about the
strategy.

The first version of this guard refused any stride that divided 78 evenly. That
was wrong in both directions, and the test written for it is what showed it. The
sampled offsets 0, *s*, 2*s* … are, modulo the session length, exactly the
multiples of `gcd(s, 78)`. So the clock times a stride visits are always evenly
spaced, that gcd is the gap between them, and their count is the session divided
by it:

| stride | gcd with 78 | times of day | spacing |
|---|---|---|---|
| 1 | 1 | 78 | 5 min |
| 6 | 6 | 13 | 30 min |
| 12 | 6 | 13 | 30 min |
| 13 | 13 | 6 | 65 min |
| 36 | 6 | 13 | 30 min |
| 39 | 39 | 2 | 195 min |
| 78 | 78 | 1 | one a day, at the open |

A stride of 6 covers the session perfectly well and the old guard refused it; a
stride of 12 was cleared as "drifting" when in fact it lands on exactly the same
thirteen half-hourly times. Only the gcd answers the question. `clock_times()`
returns it and `aliasing()` refuses a spacing wider than
`[backtest].max_clock_gap_bars` — one hour, written from principle because the
system's own intraday model separates the opening hour, the middle of the day and
the close, and a sampler that cannot place a point inside each of those cannot
describe them. It is labelled PROVISIONAL in `config.toml`: no distribution
settles it.

The useful consequence: because coverage depends on the gcd and not on the size of
the stride, a stride of 36 visits the same thirteen clock times as a stride of 12
at a third of the cost.

## What the first real backtest said

Run 2026-09-28: 31 symbols, 2024-09-11 → 2026-09-25, every 36th 5Min bar, one position
at a time per symbol, 24-bar holding limit. **10,152 signals, 7,898 of them filled
(77.8%), 2,254 the market never gave.** That is the sample known issue 7 was waiting for.

| | |
|---|---|
| mean net R | **−0.109** (t = −9.1) |
| mean **gross** R | **−0.012** (t = −1.0) |
| mean cost | **0.098 R per trade** |
| win rate | 40.5% |
| outcomes | 39.4% stop (−1.13 R), 14.3% target (+1.86 R), 46.3% horizon (+0.15 R) |

**The headline is the gross number, not the net one.** Before costs the entry rules are
indistinguishable from a coin — −0.012 R with a standard error of 0.012, and the same
answer when the 31 symbol means are treated as the sample (−0.015, t = −1.2; 13 of 31
positive). There is no edge here to size, filter or time. Anything downstream inherits
that.

The net loss is then arithmetic: **zero edge minus any cost is negative.** The cost
model is an assumption (1 bps slippage a leg, $0.005 a share, two legs — the phase-7
the realistic-slippage task exists to replace it with something measured), but the sign
of the conclusion does not depend on it.

What the costs *do* explain is where the loss is concentrated, because they are charged
per share while R is measured against the stop — so the tighter the stop, the more of R
they eat:

| risk per share, as % of price | trades | gross R | cost R | net R |
|---|---|---|---|---|
| < 0.1% | 224 | +0.097 | 0.327 | −0.225 |
| 0.1–0.2% | 1,578 | −0.039 | 0.198 | −0.233 |
| 0.2–0.35% | 2,087 | −0.045 | 0.108 | −0.151 |
| 0.35–0.6% | 1,663 | −0.029 | 0.061 | −0.089 |
| 0.6–1% | 1,142 | +0.052 | 0.037 | **+0.016** |
| > 1% | 1,204 | +0.021 | 0.018 | **+0.003** |

Gross R is flat and near zero across every band; `cost R` is monotone and spans an order
of magnitude. Two thirds of trades pay more than 0.05 R in costs and a ninth pay more
than 0.20 R. The median stop is $0.78 on a $280 average price — 0.28%. The tightest
observed was **three cents**, where the modelled costs alone are about 2 R.

**A minimum stop width would take net R from −0.11 to roughly zero. It would not create
an edge**, and it is not being applied: a change that alters live decisions is reported
until there is evidence for it, and "removes a loss caused by an assumed cost model" is
not yet that. It is recorded here as the first thing to test once slippage is measured.

Two structural notes for the remaining phase-7 tasks: 46% of trades end at the horizon
rather than at a level, so a 2 h limit and a 2R target are not compatible geometry; and
`pullback` (−0.165 R, 4,736 trades) is both the most common setup and the worst, while
`breakout` (−0.014 R, 2,511) is nearly flat.

**What this does not prove.** Nothing was tuned on this data, so these numbers are not
overfit — but they are also not a portfolio: trades overlap across 31 correlated names
(sector ETFs and their own members), so the effective sample is smaller than 7,898 and
the t-statistics above are optimistic. There is no out-of-sample split, no walk-forward,
no drawdown path and no position sizing here. Those are the next tasks, and none of them
changes the gross-edge finding.

## Does anything separate the winners from the losers?

Mean gross R is a coin. That leaves one question worth asking before any weight or
threshold is touched: is there **any** variable already recorded that tells the good
trades from the bad? If nothing does, the entry engine is noise and no tuning will
fix it. `analysis/sweep_report.py` asks it.

Looking for a pattern in 7,898 trades is also exactly how a losing system gets built,
so the module is mostly guards:

* **Gross R, never net.** Costs are per share while R is measured against the stop, so
  cost-in-R is mechanically larger when the stop is tighter. Any variable correlated
  with stop width would look predictive of *net* R while predicting only the cost. Net
  is printed beside it and never tested.
* **Two-way clustered, and it has to clear two different bars.** The first version
  clustered on symbol alone. That allows any correlation inside one name over time but
  assumes the names are independent, and they are not: this universe holds eleven
  sector ETFs beside their own members, and on a bad day most trades are bad together.
  Clustering by *day* gives a larger standard error, so symbol clustering was
  understating it — and manufacturing findings. The test is now two-way
  (Cameron–Gelbach–Miller), and a finding must **also** clear the unweighted mean of
  the per-symbol means, so that no claim is one name's story. Each bar is blind to what
  the other catches: 400 trades in one symbol can carry the aggregate, and one vote each
  can bury an effect that only lives in the liquid names. Two tests pin both directions.
* **Every comparison is counted**, and the report prints how many "significant"
  results pure noise would be expected to hand back at that many looks.
* **Two names for the same trades are one finding.** `overlapping()` names any pair of
  levels sharing 90% of their rows, because counting them twice flatters the harvest.
* **Each survivor is re-measured on the first and second half of the history.** An
  effect that changes sign between them was never an effect. This is not the
  out-of-sample test — that is a separate task, run once, on data the analysis has
  never seen — it is the cheapest possible way to avoid wasting the real test.
* **A two-way cut is not a different kind of analysis**, so it does not get one: it is
  another column, tested and counted like the rest.

### What it found (2026-09-28) — almost nothing

First pass, clustering on symbol alone: 56 comparisons, 12 clearing |t| ≥ 2 against a
noise floor of about 2.8. That looked like a harvest. Then the standard error was
corrected, and it was not.

| claim | symbol-clustered t | two-way clustered t |
|---|---|---|
| pullback while the timeframes disagree (\|MTF\| < 43.5) | −3.60 | **−3.15** |
| the 12:00 ET hour, with strong signals | −2.03 | −1.14 |
| breakout while the timeframes agree | +1.35 | +0.99 |
| the widest quintile of stop widths | +2.40 | +0.97 |

Under the correct error, **3 of 55 comparisons clear the bar where noise alone would
supply about 2.8.** The harvest is not distinguishable from noise. One claim is
materially stronger than the rest — pullbacks taken while the timeframes disagree,
−0.127 gross R over 660 trades at t = −3.15, stable in both halves — and it is a
mechanism rather than a number, which is the kind of thing that sometimes survives:
a pullback entry taken when the timeframes contradict each other is a falling knife.

**The uncomfortable finding stands and did not depend on the error.** The engine's own
`confidence` label separates nothing, while `abs(mtf_score)` does some of the work. The
engine has a number that predicts weakly and a label that does not, and it acts on the
label -- the deferred phase-4 confidence-calibration task arriving on its own.

Nothing here has been acted on, and only the first claim goes forward to the
out-of-sample test. The others are withdrawn in `docs/hypotheses.md`.

## What five years said, and what it cost the hypotheses

The sweep was re-run on 2026-09-29 over 47 symbols and five years: 38,412 signals, of
which 22,145 are in sample (31 symbols, 2021-09-22 → 2025-12-31, 1,073 trading days,
17,734 filled trades). The held-out window took 16,267 rows without being read.

**All four pre-registered claims are refuted — by history, not by the holdout.**

| claim | on two years | on five |
|---|---|---|
| H1 pullback while the timeframes disagree | −0.127, t −3.15 | **+0.018, t +0.61** |
| H2 the 12:00 ET hour with strong signals | −0.058, t −1.14 | −0.011, t −0.32 |
| H3 breakout while the timeframes agree | +0.035, t +0.99 | −0.015, t −0.79 |
| H4 the widest stops | +0.037, t +0.97 | −0.023, t −1.31 |

H1 was the survivor: the one claim that had held through a window change, a corrected
standard error and both halves of its own sample, and the one with a story attached — a
pullback entry taken while the timeframes contradict each other is a falling knife. Year
by year that cell reads **−0.008, +0.024, +0.045, +0.105, −0.093**. It is a number
wandering around zero, and the two-year window caught one end of the wander.

**That is the apparatus working.** The claim was pre-registered, it was tested against
data it had never seen, and it died — for the price of a download and a five-hour sweep,
without spending the sealed window, which is still intact. Acting on H1 would have felt
justified: mechanism, stability, t = −3.15.

### The edge is now bounded, and the bound is below the cost

With 17,734 trades the baseline is no longer just "indistinguishable from zero". It is
**+0.009 gross R with a two-way standard error of 0.014**, a 95% interval of
**[−0.019, +0.037]** — against a mean cost of **0.101 R**.

**Even the most optimistic end of that interval is 2.7× smaller than what a trade costs.**
So this is no longer only "no edge found". Within these entry rules, an edge large
enough to pay for its own execution is now ruled out — and it follows that the strategy
cannot be rescued by cutting costs either, because there is not enough left underneath
them to rescue.

The report's own harvest says the same: 5 levels clear the bar out of 56 comparisons,
where noise alone would supply about 2.8. Those five are recorded, and after watching
the previous list evaporate they deserve more scepticism than the last set, not less.

## The window nobody is allowed to look at yet

A backtest can always be made to look good on data you have already seen. The defence
is a slice of history no decision was ever tuned against — and the only way that slice
keeps its power is if the honesty is mechanical rather than a promise.
`analysis/out_of_sample.py` holds two seals, and `config.toml [backtest.out_of_sample]`
holds their definition, fixed before any result from them is known.

* **A date window.** Everything from `starts` (2026-01-01) onwards: 3,625 of the 10,152
  swept signals, and it grows on its own as new data arrives.
* **A set of symbols**, held out entirely whatever their dates. Empty for now, and the
  more important of the two — see below.

`analysis/sweep_report.load()` returns in-sample only **by default**, because a loader
that quietly handed back the holdout would spend it within a week and nobody would
notice. Getting at the held-out rows needs a different function, an explicit
confirmation and a reason, and the opening is appended to
`docs/out-of-sample-ledger.md` *before* any rows come back — a holdout is a one-shot
resource, and you cannot claim to have looked once unless looking is written down. A
test scans `analysis/` for any module reading the sweep files around the seal.

`python analysis/out_of_sample.py status` prints the count. An empty ledger is the
healthy state.

### The seal came one step too late, and that has to be said

The four claims in `docs/hypotheses.md` were formed while looking at **the whole cached
range, 2024-09-11 to 2026-09-25 — including the dates now sealed.** The window should
have been sealed before the looking. It was not, and sealing it afterwards does not undo
that: **the date window is not a valid out-of-sample test of those four claims.** It
protects claims made from now on.

What is still clean for them is a symbol that has never been analysed. That is why the
symbol seal exists, and it happens to be the same thing the test needed anyway.

### The test cannot be run yet, and the reason is not patience

Bootstrapping per-symbol means from the in-sample rows (the holdout was not read — only
row counts and timestamps, which carry no outcomes), 80% power needs the true effect to
be about 2.8 standard errors:

| trades per symbol per cell | symbols | SE of the clustered mean |
|---|---|---|
| 5 | 31 | 0.100 |
| 20 | 31 | 0.064 |
| 40 | 31 | 0.056 |
| 80 | 31 | 0.050 |

That table was computed under the symbol-clustered error and is superseded. Under the
correct two-way error the binding correlation is **within a day**, so the lever is the
number of independent days — which is history. H1's day-clustered SE over the 327
in-sample days is 0.049 and it needs about 0.045; three years of history would reach it
and five would leave room. `config.toml [cache].years` asks for two years of 5Min today,
which is a choice rather than a limit. More symbols still helps — it lowers the noise
inside each day's mean, and unseen symbols are the only clean holdout left for claims
formed on the whole range — but days are the lever.

### And the claims are already visibly fragile

Removing the held-out third changes the answer, which is what fragile findings look like:

| claim | full range (how it was formed) | in-sample only |
|---|---|---|
| H1 pullback while timeframes disagree | −0.123, t −3.53 | −0.146, t −3.60 |
| H2 the 12:00 ET hour | −0.063, t −3.25 | −0.057, t **−1.89** |
| H3 breakout while timeframes agree | +0.039, t +2.24 | +0.035, t **+1.35** |
| H4 widest stops | +0.034, t +2.37 | +0.048, t +2.40 |

H3 and the plain form of H2 stop clearing the bar on the window change alone. The
standard-error correction above then removes H4 as well. Only H1 is steady across both
the window change and the correct error.

**So the window stays sealed.** It can be spent once. Spending it on an underpowered test
of claims it is contaminated for would spend it for nothing.

### The data that would make the test capable (set 2026-09-28)

`config.toml` now asks for **five years** of intraday instead of two, and the research
universe grew from 31 symbols to 47. Sixteen of them are held out:

    BAC WFC GS CVX PFE ABBV MRK WMT KO PEP VZ NEE LIN UNP AMD INTC

They were chosen and written into `[backtest.out_of_sample] symbols` **before a single
one of their bars was read**, which is the only thing that makes them a clean test of
claims formed on the whole of the first 31. They were also picked to thin out what the
first block over-weights — it holds seven mega-cap technology and consumer names and
exactly one bank — so the second adds banks, pharmaceuticals, staples, utilities,
materials and transport. Every one has a sector in `data/sectors.csv`, and a test
refuses a held-out symbol that is missing from the download universe, because *held out*
means unread, not absent: the sweep still has to produce its trades, or the holdout is
quietly empty and nothing says so until the test comes back with no rows.

The download is `python data/history.py`, which resumes where it stopped. Five years
across 47 symbols is roughly 1.1 GB of intraday bars against the 315 MB held before.

It ran on 2026-09-28: all 47 symbols, 1D complete from 2016, intraday from 2021-09-22,
7.5M five-minute bars and 31M one-minute bars. Every one of the sixteen new tickers
exists and delivered a full history. Two things came out of it that were not about the
data we asked for:

**A day the vendor does not have.** On 2022-03-08 — an ordinary trading day — 26 of the
47 symbols have all 78 five-minute bars (every ETF, every Nasdaq-listed name) while 21
NYSE-listed common stocks have one bar or none. A search for a market-wide problem that
day turns up nothing, so it is most likely a hole in the vendor's own history. The five
with nothing at all are named in `[validation].known_gaps`, per symbol and per date, and
a gap listed there warns instead of failing. That list is deliberately not a tolerance
for missing sessions in general: a missing session is exactly what the check exists to
catch, and the only thing that makes an exception safe is that it names what it excuses.

**A quality verdict is not a retryable error.** The downloader treated it like a
timeout, so those five series were each fetched five times, four minutes apart, and
failed at the same date every time — about an hour of the run spent re-downloading data
that was already on disk and already correct apart from one day. Transport errors are
still retried; a verdict about what the vendor published is not.

## How high a bar has the searching raised?

Fifty-six comparisons over two years produced twelve levels clearing |t| = 2 against a
noise floor of about 2.8. Three more years of history killed all four of the claims
carried forward, three of them changing sign. Nothing about that was careless — it is
the ordinary arithmetic of looking at a lot of things at once, and `analysis/robustness.py`
makes that arithmetic explicit.

**Every search is written down, and the count is cumulative across sessions.**
`docs/trials-ledger.md` is append-only, like the out-of-sample ledger. The number that
matters is not how many combinations one script tried this afternoon; it is how many have
ever been tried against this data. A per-run count resets whenever somebody opens a
terminal, which is precisely the accounting a hopeful person would choose — and a search
that found nothing belongs in the ledger too, because leaving it out is how twenty trials
get reported as one.

**The bar rises with the count.**

| trials | Šidák bar for \|t\| | what luck alone gives |
|---|---|---|
| 1 | 1.96 | 0.52 |
| 20 | 3.02 | 1.90 |
| 56 | 3.32 | 2.32 |
| 124 | 3.53 | 2.61 |
| 1000 | 4.05 | 3.26 |

Both are **floors**. Šidák is exact when the looks are independent, and ours overlap —
different cuts of the same trades — so the real bar is higher than the table says. The
second column is what an entirely empty search returns: the luckiest of *k* draws.

**And the guard immediately earns its place.** Backfilling the ledger with the searches
actually run — 56 comparisons on the two-year cache, 12 ad-hoc interaction cuts, 56 on
the five-year cache — gives 124 trials and a bar of 3.53. H1, the claim that survived
everything else, scored **3.15**. It beat what luck alone gives (2.61) and it did not
clear the bar. It sat in the gap, and the gap is where things die. The guard would have
rejected it in advance, three days before five years of data did.

Applied to the current report, all five of its surviving levels are now marked **below
the bar** — which is the honest reading of five hits from fifty-six looks when noise
alone supplies about three.

**A result that only exists at one setting is not a result.** `sensitivity()` asks
whether the best setting's neighbours are also good: a real effect degrades gently either
side of its peak, while an artefact stands alone with ordinary neighbours. A spike is
what a grid search returns when it is fitting noise, and the structural search coming
next is a grid search.

`deflated_sharpe()` is the same idea in the form Bailey and López de Prado state it — a
Sharpe discounted for how many strategies were tried, how much they varied, and how
non-normal the returns were. It is here for when there is a Sharpe to deflate; there is
not one yet, because the portfolio simulation has not been built and the per-trade mean
is what we measure. It needs the spread of Sharpes *across* the trials, and refuses to
answer without it rather than inventing one.

## No look-ahead

`tests/test_no_look_ahead.py` finds every `calculate_*` engine in `technical/`
automatically and checks it, and the whole `analyze_timeframe` pipeline, two ways:
truncating the frame and scrambling every bar after a cut. Nothing before the
cut may change. The harness is tested against deliberately leaky engines —
`shift(-1)`, centred windows, whole-series statistics, whole-session highs — so
a green run means something. A new engine is covered the moment it exists.

## Plan

`docs/candidates.md` holds tools spotted before the phase that would use them, with the
measurement that will decide whether they are used. Noticing something early is not a
reason to adopt it early.

Work is done strictly in order, against a written list kept outside this repository.

**The plan is amended, not worked around.** When the evidence says a task is missing or
in the wrong place — as it did on 2026-09-28, when the first real backtest turned the
question from "is the sample big enough" into "is there an edge at all" — the list changes
and the change is visible. Doing work that is not on the list quietly is what makes the list
stop being true.

## Safety rules

- No order is ever sent without passing the Risk Engine.
- Paper trading only until every go-live gate is passed.
- This is research software, not financial advice.
