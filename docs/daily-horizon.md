# The daily holding horizon

Phase 8, task 2. The single biggest free lever in the phase, and `analysis/power.py`
is why: the median absolute 2-hour move is **37bps**, the median 20-session move is
**445bps**, and the round trip is paid per share either way. Cost eats 5.7% of the
opportunity at the current horizon and 0.47% at twenty sessions — **a factor of 12**.
The whole four-year loss in phase 7 was the spread.

This task does not test a signal. It makes the apparatus able to evaluate one at a
daily horizon, through the same `core.decide.decide` the live system calls, and
nothing else.

    python analysis/backtest_sweep.py --resolution 1D --estimate     # the cost first
    python analysis/backtest_sweep.py --resolution 1D
    python analysis/sweep_report.py --folder logs/backtests/sweep_daily

## What a resolution is, and what it is not

A resolution changes four things and nothing else. `RESOLUTIONS` in
`analysis/backtest_sweep.py` is the whole list:

1. **which frame the trade is resolved on** — 5Min bars, or daily ones;
2. **what the holding limit is counted in** — 24 bars, or 20 sessions;
3. **when the decision is taken** relative to the signal bar (`decision_moment`);
4. **where each leg of the cost lands in the session**, which a daily stamp cannot
   say — and a fifth that only became obvious once it was wrong:
5. **which timeframe the entry, stop and targets are read off.**

The decision itself does not fork. `decide` is called the same way on the same six
timeframes either way; a daily-horizon backtest with its own copy of the loop would
be measuring a strategy nobody runs, which is what `core/decide.py` exists to have
stopped.

## Three things found by building it, two of which were wrong first

**The first version produced a twenty-session horizon that resolved in one session.**
It looked finished: rows, columns, costs charged, a `bars_held` column. The median
holding was **1 session of 20** and the maximum was 2, because the stop was still
0.2% from the entry and a daily bar's range swallows it whole. A horizon that does
not bind is not a horizon — it is the same trade scored on coarser bars, and scored
slightly *worse*, since a daily bar's low triggers a stop the intraday path might
have walked past. **The geometry has to travel with the horizon**, which is why
`level_timeframe` is now a parameter of `decide` rather than a constant read inside
`build_entry_risk_plan`.

With daily levels the median holding is **19 sessions** and almost every trade ends
at the horizon. That is the arena change, and in R it is larger than the factor of
12 that motivated it: cost falls from **0.0537 R** per trade to about **0.0013 R**,
because the stop is twenty-five times wider and the cost is per share either way.

**`[entry].max_stop_pct` was a 5Min number wearing a general name.** A percentage of
price is not horizon-neutral. MEASURED over 204 level sets on AAPL, SPY, TSLA and XLF
across the in-sample range: with 5Min levels the stop runs 0.11%–1.82% of price
(median **0.36%**); with 1D levels it runs 3.56%–32.68% (median **9.21%**). The
single 3.0 refused **97%** of daily-level plans, so the daily horizon could not be
measured at all until the cap was split per level timeframe. The 1D value (30.0) cuts
the same tail the 3.0 cuts — the 95th percentile — and is **PROVISIONAL**: 204 level
sets on four symbols is a shape, not a distribution.

The twenty-five-fold width is **not a bug**. `strategies/setups.py` hides the stop
behind the 20-bar structure and takes the *further* of that and the ATR multiple, and
twenty daily bars reach much further than twenty 5Min bars. The rule is doing exactly
what it says. Note what did *not* need splitting: `max_stop_atr_multiple = 8.0` is
horizon-neutral **by construction**, and it refused 1.0% of 5Min-level plans against
4.9% of daily-level ones. The ATR cap is the principled guard; the percentage is the
crude second one.

**A daily bar is stamped at midnight Eastern, and "00:00" < "10:00".** So
`opening_bucket` called every daily leg an early-session trade and priced it at
1.78× the plain spread — silently, and in the direction that looks like diligence.
That is the stamp-versus-date family again, which has now cost this project five
bugs. A stamp outside regular hours now falls back to the plain spread **and says
so**, and the caller that knows where its legs land passes `bucket=`. The daily path
passes them: a decision at one session's close fills at the **next session's open**,
the widest book of the day, and exits wherever a stop, a target or the holding limit
puts it, which a daily bar cannot resolve.

One bound on that, worth stating because it narrows the finding: the opening multiple
only bites where the measured **rate** clears the penny. SPY quotes 0.22bps, so below
about $450 both its plain and its opening spread are one tick and the daily entry leg
costs exactly what an intraday one does. It bites on the wide names — COST and LIN
quote 6.35bps — and on the expensive ones.

## The mirror, on every result

`analysis/sweep_report.py` now prints the LONG/SHORT mirror on the baseline and on
**every** surviving result, and marks a result whose two sides disagree in sign as
**BETA** before anybody reads its t. This is not an extra cut to be counted as its
own trial — it is the same claim read on each half of the book. A real effect improves
both sides; market direction improves one and damages the other. It has killed three
findings from three different directions already (the structural wall, the high-VIX
window, the confidence score), and **at a daily horizon it is the single most likely
way for a result to be wrong**, because a longer hold is more market exposure and
nothing else.

## Pre-registered, before the sweep was run

Written and committed before any daily-horizon R number was looked at, because the
first thing anyone would do with a new horizon is run it and keep the reading they
liked. Four predictions, each with what would falsify it:

**P1 — most daily trades will end at the HORIZON, not at a stop or a target.**
The median 20-session absolute move is 445bps; the stop sits about 900bps away and
the 2R target about 1,800. Neither is usually reachable. *Falsified if stop and target
exits together outnumber horizon exits.*

**P2 — the LONG/SHORT mirror will DISAGREE IN SIGN on the baseline.** This is the
prediction that matters, and it predicts the result is **not** an edge.
`analysis/structure_search.py` already stretched this same signal to a 390-bar hold
and measured LONG **+0.287** against SHORT **−0.109** — beta. A longer hold is more
market exposure, and this engine has no mechanism that would survive the mirror.
*Falsified if both sides carry the same sign.* If P2 holds, the mirror machinery
works and the daily horizon has made the arena cheaper without making the signal
real — which is the honest expected outcome of a task that changed the arena only.

**P3 — gross R per trade will be small in magnitude, |mean| < 0.10.** A 900bps stop
against a 445bps typical move means a horizon exit lands well inside 1R either way.
*Falsified by a larger magnitude, which would mean the stop is being reached more
often than the move distribution allows and something is wrong with the resolution.*

**P4 — cost in R will fall by at least a factor of ten** against the intraday
horizon's 0.0537 R. *Falsified below a factor of ten.* Measured at 42 on one symbol
over one year; the prediction is that it holds across the universe.

## What this task does NOT prove

It does not prove the daily horizon has an edge. It makes one measurable. The signal
is unchanged — the same entry engine phase 7 showed does not separate winners from
losers on any recorded dimension — so a positive reading here would be suspect and a
negative one is expected. **The candidates are task 5**, each pre-registered on its
own, and this is the apparatus they will be measured with.

It also leaves one asymmetry in place and pinned rather than fixed: the intraday sweep
decides at the signal bar's **own** stamp, so its history ends one bar earlier than
the bar the signal is attributed to — one bar of slack more than `simulate_trade`'s
docstring claims. Every number in phases 7 and 8 was produced that way. It withholds
information we did have and never adds information we did not, so it is conservative;
changing it re-dates five years of results, which is a task of its own, not a side
effect of this one. `tests/test_daily_horizon.py` pins both conventions so neither
drifts.

## The predictions, answered on a smoke slice

**Not the evidence run.** Five symbols (SPY, AAPL, NVDA, XLF, JPM) at a stride of
twenty sessions, 113 in-sample signals and 90 trades, run only to prove the report
and the mirror render. At that size every t is meaningless and nothing below is a
result. It is recorded in the ledger as **5 claims (trials 319–323)** because the R
numbers were seen, and all four predictions came out as written:

| | prediction | measured | verdict |
|---|---|---|---|
| **P1** | horizon exits outnumber stop-or-target exits | **74 against 16**, median hold 18.5 of 20 sessions | **held** |
| **P2** | the mirror DISAGREES IN SIGN — beta, not edge | **LONG +0.0582** (t +0.64, n=71) against **SHORT −0.3086** (t −1.23, n=19) | **held** |
| **P3** | \|baseline gross R\| < 0.10 | **−0.0192**, two-way t **−0.22** | **held** |
| **P4** | cost in R falls by at least 10× | **0.0537 R → 0.00313 R, a factor of 17** | **held** |

Nothing cleared the bar: 0 of 2 comparisons, against a Šidák floor of 3.78 at 323
trials. **P2 is the one that matters and it says the right thing**: the arena is now
twenty times cheaper and the signal is still beta. That is the expected outcome of a
task that changed only the arena, and it is the mirror doing the job it was added for
— on the baseline, before any cut, printed without being asked.

One cut was removed as a result. Time of day holds a single level at a daily horizon,
because every daily bar is stamped at its session date, so the cut printed a
restatement of the baseline **and charged the family a trial for it**. `counted` now
ignores any table with one surviving level: a comparison needs two things to compare.
The smoke slice went from 9 comparisons to 2.

## What is still to run

The real sweep: 31 symbols, every session, 1,064 sessions each. About two seconds an
evaluation, so roughly **18 core-hours, or two to three hours on eight workers**. It
has not been run. `--estimate` prints the measurement before committing to it.
