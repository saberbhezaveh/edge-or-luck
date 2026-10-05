# One code path for backtest and execution — 2026-10-05

> **RESULT.** The decision logic was already shared — `build_entry_risk_plan`,
> `build_mtf_alignment` and `risk_engine.evaluate_trade` were the same functions in the
> backtest and in the live chain. What had drifted was the **plumbing around them**: four
> different answers to "which bars were complete at this moment" and **two different answers
> to "what if a timeframe has no complete bar"**. The live path skipped the missing timeframe
> and decided on the rest; both backtest paths refused the moment. That is the difference
> between a backtest and paper trading being **in the logic**, which is exactly what this
> task exists to remove.
>
> There is now one path, `core/decide.py`, and `tests/test_call_sites.py` refuses to let
> anything go around it. **The refactor was proven inert**: 93 sampled moments across three
> symbols produce byte-identical plans before and after, same SHA-256 (`d0e9de59633c78ac`)
> — 25 LONG, 9 SHORT, 56 WAIT, 3 undecidable.

## What the criterion asked and what was actually wrong

The same decision functions in the backtest, in Paper and live; the difference
between a backtest and Paper is not in the logic, only in the execution.

The easy half was already true. Six entry points existed, and all of them already called the
same plan builder:

| entry point | what it is | how it built the results |
|---|---|---|
| `analysis/entry_risk.py::analyze_symbol` | **the live decision** (`risk_engine`, `signal_logger`) | `analyze_timeframes`, no slice, **skips** an empty timeframe |
| `brains/technical.py::analyze_symbol` | the technical brain, live | same |
| `analysis/universe_scan.py::scan` | live, many symbols | same |
| `analysis/mtf_alignment.py::analyze_symbol` | the alignment CLI | same |
| `analysis/backtester.py::_results_as_of` | the 10-day backtester | own slice, own 1D rule, **refuses**, no history bound |
| `analysis/backtest_sweep.py::results_as_of` | the five-year sweep | a copy of that, plus a warmup bound |

And a fourth slice existed besides: `data/multi_timeframe.py::completed_bars`, used by the
market-context engines (breadth, sectors, correlation, intermarket), with a **different 1D
rule** — a daily bar is complete at its session close rather than at midnight.

### The difference that could change a live trade

`build_mtf_alignment` renormalises by the weight actually present (`used_weight`). So a
missing 1Min frame does not weaken the score, it **reweights** it — and the live path would
then take a trade whose basis no backtest number describes. Measured over the cache: **5 of
1,225 evaluation points** across five symbols had an empty timeframe, and all five were the
**first bar of the symbol's history**, where no intraday bar had completed yet. So on cached
history the permissive policy almost never bites.

**That measurement does not cover the case it exists for.** A live fetch that returns an empty
frame for one timeframe — a rate limit, an outage, a thin symbol — is not something cached
history can show. The strict policy is kept because refusing to decide **can only reduce
risk**, which under this project's working rule needs no backtest to justify.

### The difference that could not

The two 1D rules can only disagree **after the close**, and nothing in this system decides
after the close. Checked rather than asserted: over **245 regular-session moments** on six
symbols the two rules returned the same daily history **every time**. Unified onto the
session-close rule, which is the more correct one — and which was already what every
market-context engine used, so the backtester had been reading a daily bar one session staler
than the regime engine did, after hours.

## What exists now

- **`core/decide.py`** — `results_at(data, at=None, …)`, `decide(…)`, `for_symbol(symbol)`
  and `why_not(…)`. **`at=None` means now**, which is what makes the live call and the
  historical call *the same call* rather than two that resemble each other. One
  missing-timeframe policy (refuse, and name what was missing), one history bound.
  Its docstring records the import-direction oddity: it lives in `core/` as the plan asks,
  but unlike the rest of `core/` it sits **on top of** `analysis/` and `data/`.
- **`data/multi_timeframe.py::completed_bars`** — THE point-in-time slice, now with the
  binary search that used to live in the backtester (the scan was 74% of an evaluation on
  five years of history) and a `tail=` bound. `completed_bars_by_scan` is kept beside it as
  the definition it must match, which `tests/test_pipeline.py` checks at every bar boundary.
- **Every entry point rewired**: the backtester, the sweep, the universe scan, the alignment
  CLI, the technical brain, `risk_engine` and `signal_logger`. `analyze_symbol` is gone from
  `analysis/entry_risk.py`; that module now only builds a plan from results and never fetches
  anything.
- **The decision path has one call to `analyze_timeframe`.** `results_at` slices strictly and
  then hands the sliced frames to `analyze_timeframes`, so the skip inside it is unreachable
  from the decision path. Two calls elsewhere are not on it and are listed as exemptions with
  reasons: `market_regime` asks a different question of a single daily frame, and
  `mtf_technical`'s own CLI prints one.

### What the callers do when there is no decision

A refusal is not a WAIT. A WAIT is a judgement; this is the absence of one, and writing it as
a WAIT would put a judgement nobody made into the trading record. So:

- `signal_logger` **records nothing** and says why.
- `risk_engine` refuses to judge a plan that was never built.
- `universe_scan` prints **NO DECISION** with the missing timeframes named, rather than
  letting the symbol read as one that was judged and found uninteresting.
- the technical brain **abstains**, through the contract in `core/signal.py` that exists for
  exactly this.

## The tests, because the criterion is a claim about code

`tests/test_one_code_path.py` (11 tests) and three in `tests/test_call_sites.py`:

- **The one thing that really differs live** is that a live frame carries the bar still
  forming. So: the same bars decide the same way with an unfinished bar appended to the
  execution timeframe, with one appended to *every* timeframe, and with a bar that closed
  *after* the moment being judged. And `decide(bars)` — "now" — equals
  `decide(bars, a moment after every bar)`.
- **The strict policy is pinned**, and proven to be a *choice*: the test shows a decision
  **was** available on the remaining timeframes and is declined anyway.
- **Every timeframe is analysed against the same daily history**, and the history bound is
  the same for all of them. That bug has already happened once (the whole reason
  `test_call_sites.py` exists) and it came back NaN without telling anyone.
- **The guard**: nothing but `core/decide.py` may call `build_entry_risk_plan`, and the
  exemption list for the other three functions is short, written down, and each entry carries
  its reason. Plus a test that the guard's own names are still called by something, because a
  guard that passes because its subject was renamed away is worse than no guard.

## What this does not do, and one thing found on the way

- **There is no Paper or Live execution yet** — no `execution/` package; that is phase 8. So
  the criterion is met for the *decision*, which is what phases 7 and 8 can be built on: the
  order path, when it exists, has one function to call. What cannot yet be tested is the
  thing itself: that a paper fill and a simulated fill agree. The plan already books that
  measurement for phase 9, from real paper fills.
- **No new statistical trial.** Nothing here searched the data for an effect: the three
  measurements (5/1,225, 245/245, 93/93) are verifications of code equivalence. The trials
  ledger is unchanged at **302** and the Šidák bar stays **3.76**.
- **Found, not fixed:** `analysis/market_regime.py::analyze_market_regime(at)` applies `at` to
  VIX, sectors, breadth and intermarket but **fetches the asset daily bars unsliced**, so a
  regime reading for a past moment would mix today's trend with that moment's VIX. Nothing in
  production passes a past `at` (only a test does), so this is latent rather than live — but
  it is the same class as the three stamp-versus-date bugs, and it belongs to the regime
  engine's own task rather than to this one.
- **A sharp edge worth knowing:** a bar stamped exactly at the session close reads as complete
  *at* the close, because bar ends are clipped to their session. Real frames never contain one
  (`filter_regular_session` is left-inclusive), and a test comment records it so the next
  person who writes such a bar by hand is not surprised.
- A comment in the old backtester claimed `tests/test_no_look_ahead.py` checked the fast slice
  against the scan. It does not; `tests/test_pipeline.py` does. The claim is now true of the
  file it names.
