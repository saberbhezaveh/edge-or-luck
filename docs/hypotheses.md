# Pre-registered hypotheses

Written 2026-09-28, **before** the held-out window was opened, and committed so the
date is checkable. A hypothesis written after seeing the answer is not a hypothesis;
this file exists so that the out-of-sample test, when it is finally run, is testing a
claim that already existed rather than a story told afterwards.

The claims come from `analysis/sweep_report.py`, measured on **gross R**, clustered by
symbol, each stable in sign across both halves of the period.

**They were formed while looking at all 31 symbols and the whole cached range,
2024-09-11 to 2026-09-25 — including the dates now sealed.** That is an error and it
is mine: the window should have been sealed before the looking, not after. It cannot
be undone by sealing the dates now, so the consequence has to be stated rather than
papered over:

> **The date window is contaminated for H1–H4.** It protects claims made from today
> onwards. It is not a valid out-of-sample test of the four below.

What is still clean for them is a **symbol that has never been analysed**. Nothing
about these claims was tuned to a name we do not have, so unseen symbols are the only
honest out-of-sample left here — and, as the power analysis below shows, more symbols
is exactly what the test needed anyway. `config.toml [backtest.out_of_sample] symbols`
holds that list; it is empty because those symbols have not been downloaded yet, and
it must be fixed at download time, before any of their bars are read.

Baseline they are measured against: **mean gross R = −0.012, clustered t = −1.0.**
The entry rules have no measurable edge overall (README known issue 8). These four
claims are about *where* that zero is made up of non-zeros.

## The claims

| # | claim | definition, exactly | in-sample gross R | clustered t | predicted sign out of sample |
|---|---|---|---|---|---|
| H1 | Pullbacks taken while the timeframes disagree lose | `setup == "pullback"` and `abs(mtf_score) < 43.5` | −0.123 | −3.53 | **negative** |
| H2 | The 12:00 ET hour loses, and not because of weak signals | `hour == 12` (ET), and separately `hour == 12 and abs(mtf_score) >= 43.5` | −0.063 / −0.077 | −3.25 / −3.27 | **negative** |
| H3 | Breakouts taken while the timeframes agree win | `setup == "breakout"` and `abs(mtf_score) >= 43.5` | +0.039 | +2.24 | **positive** |
| H4 | The widest stops do better, before costs | top quintile of `100 * abs(entry − stop) / entry` | +0.034 | +2.37 | **positive** |

**H1 and H3 are one mechanism, not two claims.** Which setup works depends on whether
the timeframes agree: pullback's entire loss lives in the weak band (with a strong
signal it is −0.016, clustered t −0.78, which is nothing), and breakout is the mirror
(+0.039 strong, +0.005 weak). The primary test is therefore the **contrast**,
H3 − H1 = **+0.162**, which is the largest effect available and uses both cells.

`43.5` is not a chosen number: it is the upper edge of the lowest quintile of
`abs(mtf_score)` across the swept trades. It lives in `config.toml [sweep_report]
weak_signal`, and if the alignment weights ever change it must be re-measured — at
which point these hypotheses are about a different variable and are void.

## What the held-out window can actually settle: nothing, yet

Measured 2026-09-28, using the **in-sample** rows only (the holdout was not read; only
row counts and timestamps were, which carry no outcomes).

For a clustered test across *k* symbols, 80% power needs the true effect to be about
2.8 standard errors. Bootstrapping per-symbol means from the in-sample data:

| trades per symbol per cell | symbols | SE of the clustered mean | detectable at \|t\|=2 |
|---|---|---|---|
| 5 | 31 | 0.100 | 0.199 |
| 10 | 31 | 0.077 | 0.154 |
| 20 | 31 | 0.064 | 0.127 |
| 40 | 31 | 0.056 | 0.111 |
| 80 | 31 | 0.050 | 0.100 |

H1 needs SE ≤ 0.044 and the contrast needs SE ≤ 0.058. **Neither is reachable.** The
standard error plateaus around 0.050 however many trades each symbol contributes,
because past roughly 20–40 trades per symbol the limit stops being sampling noise
within a symbol and becomes the spread *between* symbols. More history does not fix
that. More symbols does:

* H1 (spread between symbols ≈ 0.28) needs about **41 symbols** at SE 0.044.
* The contrast (spread ≈ 0.34) needs about **35 symbols** at SE 0.058.

We have 31, the low end of the plan's own "20 to 50 symbols". **About 45 symbols, each
with two years of 5Min bars and at least ~20 trades per cell, would make this test
capable of answering.** That is a data task, and it has to come first, because a
holdout can only be spent once and an underpowered test spends it for nothing.

The two problems have one solution. The symbols needed for power are the same symbols
that are clean of the contamination above: download roughly 15–20 names that have
never been analysed, name them in `[backtest.out_of_sample] symbols` before reading a
single bar of them, sweep them, and test H1–H4 there. Nothing else available settles
these claims.

## Rules for spending it

1. **This file is frozen.** Adding a claim after the window is opened makes the test
   worthless. A new claim goes in a new file with its own date, tested against a
   window sealed after it.
2. **One opening.** Both seals are enforced in code: `analysis/sweep_report.load()`
   returns in-sample only unless asked otherwise, and a test scans `analysis/` for any
   module reading the sweep files around it. `analysis/out_of_sample.py` records every opening in
   `docs/out-of-sample-ledger.md`, before handing over any rows. An empty ledger is
   the healthy state; `python analysis/out_of_sample.py status` prints the count.
3. **The direction is what is tested**, not the magnitude. An effect that comes back
   with the predicted sign and a clustered |t| ≥ 2 survives; one that comes back with
   the opposite sign is dead and must be said to be dead, not re-explained.
4. **Failing to confirm is a result**, and the most likely one. Twelve levels cleared
   the bar in-sample where noise alone would have supplied about 2.8. That leaves room
   for several of these to be nothing.
