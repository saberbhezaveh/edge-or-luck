# Walk-forward: pre-registered, 2026-10-01

> **RESULT, 2026-10-01.** Ten windows, two geometries, in-sample only, seal intact.
> **P1 held** — 0 of 10 windows clear the Šidák bar, as the arithmetic below said they could
> not. **P4 held** — the go-live rule fired 0 times. **P2 failed** (0 of 7 and 0 of 3 windows
> positive, where at least one was predicted) but says little alone, since 0-of-7 has about a
> 32% probability on noise; what it does say is that **net R is negative in every one of the
> ten windows, including the one where gross R was at its best** (+0.0614 gross, −0.0038 net).
> **There is no half-year or year in four years where these rules paid for their own
> execution.** **P3 failed in both directions and therefore says nothing**: the fitted grid
> winner carried **+0.0381 R** against the window average at 126 days (t +1.33) and
> **−0.0105** at 252 days (t −0.57) — the two geometries disagreeing in *sign*, both intervals
> covering zero. The pre-registration's promise to report both is the only reason that reads
> as noise rather than as a result.
>
> Gross R by half-year: −0.046, −0.026, +0.043, +0.061, +0.038, +0.050, −0.044. Four
> consecutive positive windows from 2023-03 to 2025-03, and the most recent in-sample
> half-year is the worst of all: gross −0.044, net −0.0997, t −2.96.
>
> One bug found, because five of seven folds came back blank: the grid's open-ended target is
> None going in and NaN coming out, `nan == nan` is False, and matching the winner by identity
> dropped every fold whose winner had no target — leaving P3 answered on two folds and looking
> perfectly reasonable. Fixed in `same_cell`, with a test on that case.
>
> The rest of this file stands as written, as the record of what was predicted before the run.

Written and committed **before** `analysis/walk_forward.py` existed and before any window's
result was seen. The grid, the window geometry and the four predictions below are frozen by
this commit; `git log` is the evidence of the ordering. Nothing here was chosen after seeing
which choice flattered the answer.

## The task's own criterion had to be amended first

The plan said: optimise on the previous window, test on the next one. **We have nothing
fitted to optimise.** Every number the strategy uses was chosen from principle and written in
config; none was tuned to this data. So "optimise on the previous window" would mean *adding*
an optimisation step in order to have something to walk forward — manufacturing the
curve-fitting that the rest of phase 7 exists to avoid.

What walk-forward is actually for, here, is three things, and they are what is tested below:

1. **Is the result stable through time**, or is −0.0444 R an average over periods that differ?
2. **Would our own decision procedure ever have been fooled** into declaring an edge on a
   window, had we been running it live and re-deciding each half-year?
3. **How much would our own search have fooled us** — fit the pre-registered structural grid
   on each train window, carry the winner to the next window, and see whether it holds.

The third is the honest version of "optimise then test": the grid is the only search we have,
it was pre-registered in `docs/structure-search.md`, and rolling it costs no new dimension.

## What walk-forward cannot do here, by arithmetic, before any data is looked at

In-sample: **17,734 filled trades over 1,073 trading days**, whole-sample gross R +0.0093 with
a two-way clustered standard error of **0.0144**. The clustering showed the binding unit is the
**day**, so a window's error scales as 1/√days:

| test window | expected se | folds at train = test |
|---|---|---|
| 63 days | 0.0593 | 16 |
| **126 days** | **0.0420** | **7** |
| 252 days | 0.0297 | 3 |
| 378 days | 0.0242 | 1 |

Net R is −0.0444. To clear the Šidák bar (|t| ≥ 3.74 at the current cumulative trial count) a
window would need se ≤ 0.0119 — **tighter than the whole 1,073-day sample achieves**. Even at
a conventional 1.96 it needs se ≤ 0.0227, which means ~390 days and one fold.

**So no window can be significant, and that is settled before the run.** Stating it first
matters: if a window comes back significant, that is luck or a bug, not a discovery, and this
paragraph is what stops it being written up as one.

## Window geometry (frozen)

- **Primary: train 126 trading days, test the next 126, stepping 126** — rolling, not
  anchored, so test windows do not overlap. 7 folds.
- **Robustness: train 252 / test 252, stepping 252.** 3 folds.
- 126 is the only length with both enough folds to show wander and enough days that each
  estimate is not pure noise. 63 gives se 0.059, which measures nothing; 252 gives 3 folds,
  which cannot show wander. **Chosen from the table above, not from any window's result.**
- Both lengths are reported. Neither is allowed to be dropped afterwards for disagreeing.

## The four predictions

**P1. No test window's net R will clear the Šidák bar.** Guaranteed by the arithmetic above,
written down so a significant window is read as an error rather than a finding.

**P2. The sign of net R will change between windows at least once.** With se ≈ 0.042 at 126
days against a mean of −0.044, roughly one window in six should land positive on noise alone.
If every window is negative, the effect is steadier than the error suggests and that is itself
worth knowing.

**P3. The train-window best cell of the structural grid will not beat that window's grid
average out of sample.** Metric: for each fold, (the best-by-t cell's gross R on the test
window) minus (the mean gross R across all 150 cells on the same test window). Predicted mean
across folds: **zero**. A clearly positive mean would contradict the structural-search result
and would be the first evidence that the grid holds real structure.

**P4. The decision rule will fire zero times.** The rule is the project's own: declare an edge
only when net R > 0 **and** both the two-way clustered t and the per-symbol t clear the Šidák
bar. Run it on every train window as if deciding at that moment.

## What is not claimed

- This runs **in-sample only**, through the same loader that withholds the sealed window and
  the 16 held-out symbols. It is not the out-of-sample test and does not spend it.
- A rolling re-measurement is not evidence of an edge whichever way it comes out. At best it
  shows the result is stable; it cannot make a negative result positive.
- Trials are recorded in `docs/trials-ledger.md` before the result is interpreted.
