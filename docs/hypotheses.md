# Pre-registered hypotheses

> **REFUTED 2026-09-29, and not by the sealed window.** Three years of extra history —
> data these claims were never formed on — put all four inside noise, and H1, H3 and H4
> changed sign. H1, the primary claim, went from −0.127 at t −3.15 to **+0.018 at
> t +0.61**. Year by year that cell reads −0.008, +0.024, +0.045, +0.105, −0.093: a
> number wandering around zero, and the two-year window happened to catch one end of the
> wander. The seal is still **INTACT** — none of this cost the holdout. The rest of the
> file stands as written, as the record of what was claimed and how it died.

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

## Correction, same day: the standard error was wrong, and three claims fell with it

The claims below were tested by clustering on **symbol alone**. That allows any
correlation inside one name over time but assumes the names are independent — and they
are not. This universe holds eleven sector ETFs beside their own members, and on a bad
day for the market most trades are bad together. Clustering by **day** instead gives a
larger standard error, which means symbol clustering was understating it and
manufacturing findings.

The reported test is now **two-way** (Cameron–Gelbach–Miller): correlation allowed
within a symbol *and* within a day. A finding must also clear a second, different bar —
the unweighted mean of the per-symbol means — so that no claim is one name's story.

| claim | symbol-clustered t (as claimed below) | two-way clustered t |
|---|---|---|
| H1 pullback while timeframes disagree | −3.60 | **−3.15** |
| H2 the 12:00 ET hour, with strong signals | −2.03 | **−1.14** |
| H3 breakout while timeframes agree | +1.35 | **+0.99** |
| H4 widest stops | +2.40 | **+0.97** |

**Only H1 survives.** Across the whole report 3 of 55 comparisons now clear the bar,
where noise alone would be expected to supply about 2.8 — the harvest is no longer
distinguishable from noise. H2, H3 and H4 are left below as they were claimed, and are
**withdrawn**: they must not be carried to the out-of-sample test.

This also changes what would fix the power problem. The binding correlation is *within
a day*, so the lever is the number of independent **days** — which means more history,
not more symbols, since symbols mostly add trades to days already in the sample.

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

**That table was computed under the wrong standard error** and is kept only because it
is what the first version claimed. Under two-way clustering both the arithmetic and the
conclusion about what would fix it change.

The binding correlation is **within a day**, not within a symbol. H1's day-clustered
standard error over 327 in-sample trading days is 0.049, and its two-way standard error
is 0.040. Adding symbols mostly adds trades to days already in the sample, and trades on
the same day move together — so symbols help far less than the first version claimed.
**Independent days are the lever, and days come from history:**

| history | in-sample trading days | H1 cell, day-clustered SE |
|---|---|---|
| 2 years (what we have) | 327 | 0.049 |
| 3 years | ~605 | 0.036 |
| 5 years | ~1,008 | 0.028 |
| 8 years | ~1,613 | 0.022 |

H1 needs SE ≤ 0.045 for 80% power against its own effect size. **Three years would do
it; five leaves room.** `config.toml [cache].years` asks for 2 years of 5Min today,
which is a choice and not a limit — SIP intraday history goes back to 2016.

More symbols still matters, for two reasons that are not this power calculation: it
lowers the noise inside each day's mean, and — the important one — **a symbol that has
never been analysed is the only clean out-of-sample left for claims formed on the whole
cached range**. So the data task is both: more years, *and* a set of never-read symbols
named before any of their bars are.

## Rules for spending it

1. **This file is frozen.** Adding a claim after the window is opened makes the test
   worthless. A new claim goes in a new file with its own date, tested against a
   window sealed after it.
2. **One opening.** Both seals are enforced in code: `analysis/sweep_report.load()`
   returns in-sample only unless asked otherwise, and a test scans `analysis/` for any
   module reading the sweep files around it. `analysis/out_of_sample.py` records every opening in
   `docs/out-of-sample-ledger.md`, before handing over any rows. An empty ledger is
   the healthy state; `python analysis/out_of_sample.py status` prints the count.
3. **Only H1 goes forward.** H2, H3 and H4 were withdrawn by the correction at the top
   of this file. Spending the window on a claim already known to be indistinguishable
   from noise spends it for nothing.
4. **The direction is what is tested**, not the magnitude. An effect that comes back
   with the predicted sign and a clustered |t| ≥ 2 survives; one that comes back with
   the opposite sign is dead and must be said to be dead, not re-explained.
5. **Failing to confirm is a result**, and the most likely one. Twelve levels cleared
   the bar in-sample where noise alone would have supplied about 2.8 — and after the
   correction above, three do.
