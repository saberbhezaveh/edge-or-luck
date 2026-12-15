# Handover to a successor

Written 2026-10-09 for whoever continues this project. It is written to be read cold: no
prior conversation is assumed. Everything here is checkable against the repository.

**Repository:** `~/trading-ai` · 141 commits · ~39,700 lines of Python ·
1,637 tests passing · owner: Saber Badkoobeh Hezaveh.

---

## 0. The one-paragraph verdict

The project set out to build a multi-layer AI trading system for US equities, and reached
the question every such project must answer: **is there an edge this account can capture?**
Measured, with the bar written down before each test: **no.** Five candidate signals were
examined; none survived. Gate **G2** ("a real edge: beats Buy & Hold out-of-sample after
costs") **did not open**, and the plan's own gate rule therefore blocks phases 9–18. A
stopping rule — written as code, committed before the last candidate — fired **STOP** on
2026-10-09. The out-of-sample holdout was never opened and is still clean.

**What that means for you:** do not start by looking for a signal in this arena. That has
been done, carefully, and the negative result is documented with numbers. The valuable
inheritance is the measuring apparatus and the method. Section 9 lists the only route with
evidence behind it, and section 10 lists the traps.

---

## 1. How to run anything

```bash
cd ~/trading-ai && .venv/bin/python -m pytest -q      # 1,637 passed, 21 skipped (~100s)
cd ~/trading-ai && .venv/bin/python analysis/stopping.py          # the stopping rule, applied
cd ~/trading-ai && .venv/bin/python analysis/candidates.py --candidate 1
cd ~/trading-ai && .venv/bin/python data/arena_sample.py          # needs the network
```

- **Always `.venv/bin/python`, never bare `python`.** macOS has no bare `python` and a
  fresh login has no venv active.
- The Mac runs **Python 3.13, pandas 3.0.5, SQLite 3.53.4** and is the only machine with
  network access (Alpaca, SEC, FRED, BLS) and the real database.
- `config.toml` holds every tunable. `.env` holds Alpaca keys and `SEC_USER_AGENT`; it is
  git-ignored and **must never be committed or printed**.

### Commands that write to something real — know before you run

- **Real database:** `analysis/signal_logger.py`, `analysis/market_regime.py`,
  `db/labeler.py`, `risk/breakers.py --record`.
- **Paper brokerage account:** `scripts/kill_switch_drill.py` (submits and cancels one
  order), `risk/kill_switch.py engage` (cancels open orders).
- **Trials ledger (append-only, double-counts if run twice):** `analysis/power.py --record`,
  `analysis/candidates.py --record`.
- Everything else reads only.

---

## 2. What exists — the apparatus

This is the part that retains value regardless of the verdict.

| area | modules | what it does |
|---|---|---|
| **data** | `data/multi_timeframe.py`, `data/bar_cache.py`, `data/validate.py`, `data/quotes.py`, `data/stream.py` | six timeframes (1D/4H/1H/15Min/5Min/1Min) built from 5Min bars, RTH-filtered, market-calendar aware (half days close 13:00), split/dividend adjusted, Parquet cache, data-quality validation, live WebSocket |
| **indicators** | `technical/*.py` (12 modules) | 7 engines (trend, momentum, volatility, volume, price action, VWAP/S-R, market structure), each unit-tested against a reference library, with an automated **no-look-ahead** test per column |
| **signals** | `analysis/mtf_alignment.py`, `analysis/entry_risk.py`, `strategies/setups.py`, `brains/*.py` | multi-timeframe alignment, entry engine with an explicit WAIT, four setup types (breakout, pullback, reversal, range), `core/signal.py`'s `BrainSignal` contract with `abstain` |
| **regime** | `analysis/market_regime.py`, `analysis/sectors.py`, `analysis/breadth.py`, `analysis/intermarket.py`, `analysis/correlation.py` | VIX from FRED, 11 sector ETFs, breadth, yield curve / dollar / commodities, rolling correlations, intraday day-type |
| **risk** | `analysis/risk_engine.py`, `risk/kill_switch.py`, `risk/breakers.py`, `risk/session_rules.py`, `risk/event_blackout.py` | hard veto gate with 13 rule families, a file-based kill switch that only a person can release, tiered circuit breakers, correlation caps, overtrading limits, RTH rules, earnings/FOMC/CPI blackout, every veto recorded with a rule code |
| **memory** | `db/schema.sql`, `db/reports.py`, 5 migrations | SQLite; append-only `decisions` and `predictions`; outcome labeller; git commit + config hash on every record |
| **measurement** | `analysis/backtester.py`, `analysis/backtest_sweep.py`, `analysis/sweep_report.py`, `analysis/portfolio.py`, `analysis/metrics.py`, `analysis/benchmarks.py`, `analysis/monte_carlo.py`, `analysis/stress.py`, `analysis/walk_forward.py`, `analysis/robustness.py`, `reports/backtest_report.py` | the core inheritance — see section 4 |
| **cost model** | `analysis/costs.py`, `data/spread_sample.py`, `analysis/reprice.py` | spreads **measured** from 8,049 real quotes, per symbol, with session-bucket multiples and a legal tick floor |
| **phase 8** | `analysis/power.py`, `analysis/candidates.py`, `analysis/resting.py`, `analysis/stopping.py`, `data/arena_sample.py` | the edge search and the stopping rule |

**`docs/` holds the written record** — one document per investigation, each with its
pre-registration, its result and what it does not establish. Read `docs/stopping-rule.md`,
`docs/what-would-be-enough.md` and `docs/cost-model.md` first.

---

## 3. The environment, and the traps in it

- **Saber's Mac** (above) is the only networked machine with the real DB.
- **Claude Opus 5.5's shell** is a Linux VM over the same folder (`$HOME/mnt/trading-ai`):
  python 3.10, pandas 2.3.3, **no outbound network**, and **no `tomllib`** (needs a shim:
  `printf 'from tomli import *\nfrom tomli import load, loads, TOMLDecodeError\n' > shim/tomllib.py`
  and run with `PYTHONPATH=shim`).
- **A green offline suite is not a green suite.** pandas 2 and pandas 3 disagree about
  which exception a failure raises — `pd.qcut` on a string column raises `TypeError` under
  pandas 2 and pyarrow's `ArrowNotImplementedError` under pandas 3. A guard written as
  `except (ValueError, TypeError)` passed 1,532 offline tests and crashed on the Mac.
  **Run the full suite on the Mac before calling anything done.**
- **Do not create or open `data/store/trading.db` from the Linux VM** (WAL shared memory
  across the mount). Copy the db plus `-wal`/`-shm` to a temp dir and read the copy.
- **Never let a test write into the real `logs/` or `data/store/`.** A test that calls a
  `main()` must `monkeypatch.setattr(core.logging_setup, "setup_logging", lambda *a, **k: None)`.
- `CONFIG` is a frozen MappingProxy; in tests use
  `monkeypatch.setattr(module, "ENTRY", {**module.ENTRY, key: value})`, not item assignment.
- git on the mounted folder needs file-deletion permission for its own temp objects and
  locks; each new session must request it again. Clean up with
  `find .git -name 'tmp_obj_*' -delete; rm -f .git/*.lock`.

---

## 4. The method — these rules are the project's actual value

Every one of them was adopted because something went wrong without it. Do not quietly drop
any of them.

1. **Pre-register before writing code.** Each hypothesis gets a document with its exact
   prediction, its threshold and its falsification clause, **committed before the measuring
   code exists**. `git log` is the evidence. Nine predictions were scored this way; several
   failed and are recorded as failures.
2. **One quantity, one threshold, falsification clause written first.** Adopted after the
   fourth task in a row where the prediction's wording was looser than the code.
3. **The trials ledger is cumulative and append-only** (`docs/trials-ledger.md`,
   `analysis/robustness.py`). Every search ever run is recorded, including the ones that
   found nothing — "leaving it out is how twenty trials get reported as one". **353 trials
   so far**, so the Šidák bar is **|t| ≥ 3.799**, and it rises with every further look
   (3.884 at 500, 4.050 at 1,000). **Searching is not free.**
4. **A result below `expected_best_t(k)` is not weak evidence — it is not evidence.** That
   is the score the luckiest of k looks returns when nothing is there: **2.946** at 353
   trials. Every candidate measured in phase 8 came in below it.
5. **Two-way clustering (symbol × day), never by symbol alone.** Eleven sector ETFs sit
   beside their own members; on a bad day most trades are bad together. The naive standard
   error understates by **1.88× to 3.46×**. A finding must clear **both** the two-way and
   the per-symbol test — each is blind to what the other catches.
6. **The LONG/SHORT mirror on every result.** Not an extra trial — the same claim read on
   each half of the book. A real effect improves both sides; beta improves one and damages
   the other. **It killed four separate findings** (the structural wall, the high-VIX
   filter, the confidence score, candidate 1).
7. **Gross R, never net, for a hypothesis.** Cost is per share while R is against the stop,
   so a net figure confounds the signal with the stop width.
8. **Measure before choosing any threshold.** If the data cannot settle it, say so and
   label the number PROVISIONAL in config.
9. **Search the web before asserting a rule of the outside world.** This caught two real
   errors: the Pattern Day Trader rule was **repealed 2026-06-04** and would have been
   written into the risk engine; and `half_penny_from` said 2025-11-03 when the SEC had
   exempted the market from Rule 612's half-penny increment **until the first business day
   of November 2026**.
10. **One code path.** `core/decide.py` is the only route from bars to a plan. A change of
    resolution changes five named things and nothing else. See `docs/one-code-path.md`.
11. **The out-of-sample seal, enforced in code and not trusted.** Held out: **all dates
    from 2026-01-01** plus **16 symbols that have never been analysed**.
    `analysis/power.py::_assert_sealed` raises if either reaches a measurement.
    **It has never been opened. Do not open it to confirm a negative.**
12. **Report what the work does not prove**, and when your own first attempt was wrong.

### The bug families that recur here

- **Stamp versus date — six occurrences.** A daily bar is stamped at midnight ET, so
  `"00:00" < "10:00"` priced every daily cost leg at the opening multiple; FRED stamps
  values at the 16:00 release hour, so an exact reindex returned all-NaN; a daily close is
  stamped 21:00 UTC while the session date reads as midnight, so every benchmark was a
  session late. **Whenever a date is involved, check which end of the bar it refers to.**
- **A guard tied to a phrasing needs re-fixing; a guard tied to a fact does not.**
- **A guard can be written against the wrong object and never fire.**
  `frame["band"] = bands(...)` then `if frame["band"] is None` asks whether a Series is
  None. When a guard has never fired, ask whether it *can*.
- **Silence is not refusal.** `pd.qcut` on an all-equal column returns zero categories and
  all-NaN rather than raising.
- **`hash()` is salted per process.** A simulated calendar keyed on it moved a published
  number by 40bp between two runs.
- **A default turns an absent fact into a plausible word.** Three separate defaults let a
  missing `kind` column ship a whole measurement run labelled "stock". Prefer raising.

---

## 5. The findings, with numbers

### Phase 7 — is there an edge in the existing entry engine?

Measured on **17,734 filled in-sample trades**, 31 symbols, **1,064 sessions**
(2021-09-22 → 2025-12-31), 5Min bars.

- **Gross R: +0.009**, 95% interval **[−0.019, +0.037]**.
- **Cost: 0.0537 R per trade** (after three successive corrections: 0.101 → 0.068 →
  0.0537). The optimistic end of the gross interval is smaller than the cost.
- **Net R: −0.0444, t = −2.79**, interval [−0.076, −0.013].
- **Nothing separates winners from losers** on any recorded dimension — MTF score,
  confidence, setup type, direction, hour of day, regime, stop width. The confidence score
  moves the hit rate **1.9 points across its entire 62-point range, and not in order**.
- **Walk-forward, 10 windows on two geometries: net R negative in every one.** In four
  years there was no half-year and no year in which these rules earned their own execution
  cost.
- **Portfolio simulation of all 22,145 decisions** through the real risk gate:
  $100,000 → **$97,490** (−2.5%, CAGR −0.59%, max drawdown −2.62%, 3,006 closed positions,
  45.4% profitable). **Total cost paid $2,396 against a total loss of $2,510 — the entire
  four-year loss is the spread.** The gate refused **81%** of signals, almost all on
  overtrading; the risk caps never bound. **What limits this strategy is how often it is
  allowed to act, not how much risk it is allowed.**
- **Benchmarks** (same code, same days, same starting capital): the account −2.5% ·
  SPY buy-and-hold **+66.5%** · the 31 traded names equally weighted +86.9% (survivorship
  biased upward) · T-bills +17.7% · **SPY at this account's own 3.9% exposure with the rest
  in T-bills +19.8%**. That last row is the like-for-like verdict. Sharpe **−5.03 ± 0.50**
  as run, −0.87 ± 0.49 if idle cash had earned T-bills.
- **Monte Carlo** (block bootstrap over whole days): 72% of resampled paths drew down
  deeper than the realised −2.62%; the account finishes ahead in **7%** of paths. Losing a
  tenth of the account would take ~11,900 trades ≈ 16 years. **This strategy is not
  dangerous, it is useless** — two different findings.

### Phase 8 — where could an edge be? (six tasks)

**Task 1 — what size of effect would even be enough?** (`docs/what-would-be-enough.md`)
There is **no single required correlation**: measured per candidate it runs **0.060 to
0.179**, because the clustering unit and the effective n differ by candidate. Two
candidates died here for free: **conditional reversal** (the condition that makes it a
story cuts n from 32,000 to 2,500 and triples the requirement to 0.179) and **PEAD** (in an
event study the clusters are **names**, and the universe has 16 single names — more history
buys nothing, only more names would).

**Task 2 — a daily holding horizon instead of two hours.** Cost per trade falls from
**0.0537 R to 0.0031 R, a factor of 17**, because the daily stop is 25× wider. Median hold
19 of 20 sessions. The signal is still beta: the mirror reads LONG +0.0582 against SHORT
−0.3086. *An arena twenty times cheaper does not create a signal.*

**Task 3 — resting orders instead of crossing the spread.** The lever is worth **+0.0179 R**
— 40% of the 0.0444 R hole, 1.12 standard errors of it — and **does not flip the sign**. The
pessimistic end (every passive fill adversely selected) is **worse** than doing nothing. And
it cannot be selected on: `entry_style` is derived against the open of the bar *after* the
signal, which does not exist when the trade is decided.

**Task 4 — is a thinner universe payable?** (`docs/arena.md`) Three runs; the first two
measured the author's own bugs. Run 3: 77 names, 1,540 quotes.
- **At a two-hour horizon: no band of any instrument is payable.** The cheapest cell in a
  600-name random sample costs 0.020 R against a total gross R interval of [−0.019, +0.037].
- **At a daily horizon** break-even (48.4 bps) is cleared down to $5M/day and fails at $0M,
  where stocks cost **162 bps — 3.4× the entire required edge.**
- **"Affordable" (a tenth of the edge) is reached by no stock band at any dollar volume.**
- Boundary in price: **$2.07** to clear break-even on the tick alone, **$20.66** to keep the
  tick floor inside a tenth of the edge — against the config's `min_price = 5.0`.
- **The sharpest form: even the most liquid single stocks cost 11–13% of the entire required
  edge.** The cost problem is everywhere; the thin end is only where it becomes arithmetic.
- A thin **fund's** spread is held tight by arbitrage against its basket and a thin
  **stock's** is not: the stock/fund median ratio is 3.9× / 7.6× / 5.2× / 2.2× / 5.0× /
  12.9× across six volume bands, six of six the same direction.
- **19 of 77 names could not be quoted at a uniformly drawn moment at all** (9% of quotes
  unusable) — a cost the spread does not show.

**Task 5 — the candidates, one at a time.** All three testable candidates answered; see
section 6.

**Task 6 — the stopping rule.** `docs/stopping-rule.md`, `analysis/stopping.py`. Written as
code so it cannot be reinterpreted. **Not one threshold in it was chosen for the task** —
the three evidence states come from the trials ledger, the economic floor is the benchmark
G2 was already defined against (**+4.29%/yr**), the firing rate is each form's own n ÷ days,
the caps are the Risk Engine's config, and the obtainable history is the vendor's.

---

## 6. The five candidates

| candidate | outcome | the decisive number |
|---|---|---|
| conditional reversal | dead on paper (task 1) | needs \|r\| 0.179; the condition removes the power to test it |
| PEAD | dead on paper (task 1) | clusters are names, and there are 16 |
| **intraday momentum** (first half hour → last half hour) | **dead by measurement** | conditioned \|t\| **0.80** and **0.71**; the unconditional \|r\| is ≈ **0.011** while the sample is powered **3× over** to detect the published 0.126 (Gao/Han/Li/Zhou, JFE 2018, R² 1.6%). The sign is **negative** — mild reversal, not momentum |
| **gap fade** (overnight gap → session) | **no evidence**, power gap recorded | best form \|r\| 0.0557, **\|t\| 1.39** against a bar of 3.799 — and below the 2.946 an empty search returns. Net was **+3.02bp/trade and the mirror did not read beta**, the only such result in the project; proving it would take **7,833 sessions ≈ 31 years** against 1,045 held |
| **end of day** (day's run → last hour) | **dead on paper** | in all seven forms the smallest effect that is both provable and worth the benchmark is **1.75× to 6.26×** the largest published magnitude in its family; the paper's own conditioners make it **worse**, because a third of the sample is a third of the power |

**A finding that holds across all three tested candidates:** **48%** of a session's variance
is one common factor, **64%** of the last half hour, **67%** of the last hour. *The later in
the day an outcome sits, the more of it is simply the market.* This is why every
market-neutral form in phase 8 was unaffordable — demeaning removes most of the canvas and
none of the cost — and why the mirror said beta whenever something looked like an edge.

---

## 7. The decision, and the gate

`python analysis/stopping.py` → **STOP.** No form cleared the bar on both tests with the
mirror agreeing and a positive net, so there is nothing to continue on.

**G2 is explicitly closed.** The plan page inferred "gate open = every phase before it is
complete", which would have displayed G2 as **OPEN** at the exact moment the finding was the
opposite; the gate now carries `open: false` with its reason, and an explicit state beats the
inference. **Phases 9–18 are blocked by the project's own gate rule.** Do not route around
that: if you decide to proceed past a closed gate, amend the gate in the open and record why.

The plan is a living document kept outside this repository and not public. **A successor
must not set a task's status** — amend the text, keep the status, and say which one to
change.

---

## 8. Open items, known-bad data and latent bugs

- **KNOWN BAD ROW in the live database: decision #3 / prediction #3** (AAPL, 2026-09-26) is
  recorded as a real non-hypothetical LONG that the risk engine actually vetoed, because the
  gate ran after the record. The tables are append-only by design. **Exclude decision #3
  from any analysis of what was actually traded.** Saber was offered three options
  (document it / delete the db and restart the record / bypass the triggers); documenting
  was recommended and **his answer is still pending**.
- **A horizon trade has no stop, so `risk_per_trade_pct` cannot size it.** Three candidates
  exposed this; none filled it. A sizing rule for stop-less horizon trades does not exist.
- **`min_price = 5.0` against task 4's measured $20.66.** Reported, not acted on: it is a
  live-universe change and Saber's decision. Raising it can only reduce cost.
- **Latent, found and not fixed:** `analyze_market_regime(at)` applies `at` to VIX, sectors,
  breadth and intermarket but fetches the asset daily bars **unsliced** — the same family as
  the six stamp-versus-date bugs.
- **Pinned, not fixed:** the intraday sweep decides at the signal bar's own stamp, so its
  history ends one bar earlier than the bar the signal is attributed to — one bar more slack
  than `simulate_trade`'s docstring claims. **Every number in phases 7 and 8 was produced
  that way.** It is conservative; changing it re-dates all of them, so it is a task of its
  own. `tests/test_daily_horizon.py` pins both conventions.
- **The 5-year sweep predates the measured cost model and `market_at_order`**, and lacks the
  continuous `confidence_score` column. A re-sweep (~5 hours) would bring all three; it has
  not been bought for any single question.
- **`[regime].assets` = SPY .50 / QQQ .30 / XLK .20 are all tech-heavy** — the regime engine
  samples the same thing three times. And `breadth_trend` is change-based, so it read STEADY
  on a market that was flat-and-narrow for a month.
- **Provisional numbers still to revisit:** `[breakers.consecutive_losses].count`,
  `[risk.overtrading]` cooldown and spacing, `[risk.liquidity].max_spread_r_fraction`,
  `[regime.brain].min_confidence`, `[events]` windows, `min_reward_risk`, and
  `max_stop_pct["1D"] = 30.0`.
- **The sector map must become automatic before a wider universe** (`data/sectors.csv` is 31
  hand-mapped names; an unmapped symbol is refused, which is the right default).

---

## 9. The only reopening condition with evidence behind it

**Gap fade's market-neutral form is the one hypothesis in this project where more NAMES buy
power.** Cross-sectional demeaning removes the day-clustering that binds every intraday
candidate: its standard error is **0.0187** against the raw panel's **0.0264**. For every
intraday candidate the day binds, so more history buys power and more names buy almost
nothing; for a cross-sectional effect it is the other way round.

So **a universe wide enough to cluster on names** — the plan's phase 16, brought forward —
is a real route *for that form specifically*, where it was not for intraday momentum or for
PEAD's 8-K idea.

**It is not bought, and here is the factor so you do not have to rediscover it:** that form
needs **23× the current sample**. Only 2.45× of that can come from a longer history, so a
wider universe would have to supply the remaining **9.4× through names alone** — about
**292 usable symbol histories**, against the 31 measured. See
`docs/wider-universe-feasibility.md`.

**Correction (2026-10-12).** An earlier wording of this paragraph sized the data
requirement against *intraday* history (Alpaca's SIP 5Min, 2016 onward). That was the wrong
premise and it misled a reader into pricing minute data. **Gap fade's market-neutral form
needs the daily open and the daily close, nothing finer.** Daily history is far longer,
far cheaper, and the binding constraint is *names including delisted ones*, not resolution.
CRSP's Daily Stock File would satisfy Gate 1 of the feasibility note, which the current
vendor cannot. This does not reopen anything: the stopping decision stands, and the project
has since moved to the inspection product.

**Size that honestly before spending a month on it.**

The other legitimate option is **paper trading the existing system purely as instrument
validation** — phase 7 could not measure real fills against modelled fills, and paper would
buy exactly that. **It must not be dressed up as hope.** The system is measured negative.

---

## 10. Traps for a successor

1. **Do not look for another signal in this arena without pricing the search.** The bar
   rises with every look. A new candidate must clear the Šidák threshold computed *after*
   its own claims are counted — `analysis/power.py` and `analysis/candidates.py` already do
   this; copy the pattern, do not compute the bar before the test.
2. **Do not open the out-of-sample seal to confirm a negative.** It is the only clean test
   left and it is spent the first time it is read. It is for confirming a *positive*.
3. **Do not trade the attractive unprovable thing.** Gap fade's conditioned form has a
   positive net, an agreeing mirror and \|t\| 1.39. That combination is the single most
   dangerous object in this repository. Three facts keep the refusal honest: it is below
   what an empty search returns; its conditioner was chosen *after* the unconditional result
   failed; and conditioning raised the requirement by exactly the factor it raised the
   estimate, so the conditioned form is **no closer to its bar than the raw one**.
4. **"Closable power gap" is not "nearly proven".** A closable gap means that *if* an effect
   worth the benchmark existed, enough history would reveal it. The observed estimate can
   still be a fraction of the economic threshold — and for gap fade it is 0.42× of it.
5. **A power gap is a property of the sample, never evidence of an effect.** The author of
   this repository got that wrong once, in writing, and withdrew it the same day; the
   withdrawal is in `docs/candidate-2-gap-fade.md` and `docs/stopping-rule.md`.
6. **Do not re-count a look that is already in the ledger**, and do not fail to count a new
   one. Both directions are recorded mistakes.
7. **Run the full suite on the Mac**, not just offline, and not just the new test file.
8. **Do not put a pre-registered number in `config.toml`.** A pre-registered number that can
   be edited without a commit is not pre-registered. Those live in
   `tests/test_no_magic_numbers.py::DEFINITIONAL` with a reason. Real definitions do go in
   config.
9. **`test_no_magic_numbers.py` will reject new literals in `analysis/`, `technical/`,
   `brains/` and `strategies/`.** That guard caught genuine mistakes twice in phase 8 alone.
   Put measurement inputs in their own config section.
10. **Watch for your own prose outrunning your arithmetic.** This is the most frequent single
    fault in the project's history — five recorded instances, every one caught by a test
    written to pin the strong claim, or by reading output against a definition. The fix that
    works: write the falsification clause first, and let the code generate the prose (the
    ledger note is now built from the measured rows, not typed beside them).

---

## 11. Working with Saber

- **Reply in Persian**, and end every message with a short plain-language section: did the
  work move forward, is the situation good or bad, what was done and what comes next, and
  **what he himself has to do** — only things he must actually do, no optional commands.
- **He flips the plan checkboxes by hand.** Tell him exactly which one and to what. Do
  not set a status yourself.
- **Every go-ahead authorises the next task**, in order, one at a time.
- **Never hand him a command you have not run yourself** in some form, and make clear he
  still has to run it. Warn when a command writes to the real database or the paper account.
- **Never put a real-looking but unverified value in an example command** — an invented date
  was once run verbatim into a safety file.
- When a task cannot honestly be done yet, say so and lay out the options rather than
  producing something that merely looks finished.
- When he defers a design choice back to you, take the decision, state it plainly, and say
  what would change your mind.

---

## 12. What this project actually produced

A negative result, measured properly: **a small retail account trading US equities on this
data has no edge it can capture**, and the binding constraint is **cost**, everywhere, not
thin liquidity and not the signal's cleverness.

And the apparatus that makes that statement checkable rather than a mood: a risk engine with
a hard veto and a kill switch only a person can release, a portfolio simulator that runs the
real gate over every historical decision, a cost model built from 8,049 real quotes, an
out-of-sample seal enforced in code and still unopened, a cumulative trials ledger that
prices every look ever taken, four benchmarks fixed before the results were known, and 1,637
tests.

Most projects of this kind never reach the question. This one reached it and answered it.
