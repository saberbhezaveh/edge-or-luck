# Does this system know when it knows? — 2026-10-05

> **RESULT. It does not.** Across five equal-count bands of `|MTF score|` spanning 25 to 87 —
> the whole range the entry engine is allowed to trade — the share of trades with a positive
> gross R is **42.9%, 43.4%, 42.6%, 44.5%, 42.7%**. A 62-point range of "confidence" moves the
> hit rate by **1.9 points**, and not in order. Mean gross R is **+0.0232, −0.0119, +0.0064,
> +0.0190, +0.0095** — the **least** confident band is the best one. Top band minus bottom:
> **−0.0137 R**, two-way t **−0.43**, per-symbol t **−0.60**, 95% **[−0.0763, +0.0489]**,
> against a Šidák bar of **3.77** at 312 trials. The mirror disagrees in sign (LONG +0.0148,
> SHORT −0.0827). The label separates nothing either: MODERATE 43.1% / +0.0079 against HIGH
> 43.5% / +0.0133.
>
> **So calibrating this score would be calibrating noise**, and the five-hour re-sweep that
> would carry the continuous column is not worth buying for this question alone.

## The question had to be re-asked before it could be answered

"Was a signal said to be 70% right, right 70% of the time?" cannot be asked of this system, and saying why is half
the task. **The confidence here is not a probability.** It is a 0–100 score:

```
confidence_score = clamp(0.55·|MTF score| + 35·agreement + 10·volume_confirmation, 0, 100)
LOW < 50 ≤ MODERATE < 75 ≤ HIGH
```

A 70 on that scale was never a claim that seven trades in ten would work; it is a weighted sum
of how aligned the timeframes were. Two questions do have a referent:

1. **Discrimination** — does a higher score go with a better outcome *at all*? Answer that
   first, because if it is no, calibration is pointless.
2. **Reliability** — band the score and plot the outcome observed in each band, with the count
   in it. That is the curve the plan asks for, and it is a reliability curve of a **score**,
   not of a probability.

## How history could answer at all, when the column is missing

The five-year sweep does **not** carry `confidence_score` — the column was added on 2026-09-30
(`7c88384`) and the 47 files predate it. It is not lost either:

- **The largest term is recorded.** `|MTF score|` is in every row and can reach 55 of the 100
  points on its own, so the continuous curve is drawn on it over all 17,734 filled in-sample
  trades — not on nothing, and not on two buckets.
- **The label bounds the rest.** Given the label and `|MTF score|`, the true `confidence_score`
  is **partially identified**: it must lie in
  `[max(0.55|mtf|, the label's floor), min(0.55|mtf| + 45, the label's ceiling)]`,
  because agreement and volume can contribute at most 45 together.
- **That arithmetic was checked as a prediction before it was used.** A HIGH label is
  arithmetically impossible below `|MTF| = 54.55`; of 5,452 HIGH rows, **zero** sit below it
  (the observed minimum is 57.09). The reconstruction is sound.
- **It is not tight**: the band is **20.2 points wide at the median** (1.4 to 25.0). That is
  the honest measure of how much the label leaves unsaid.

## What history can never answer

**LOW is refused outright** by `analysis/entry_risk.py`. The end of the scale the question is
most about has no outcomes and never will — not because the record is short, but because the
system never takes those trades. Every number here describes the **top half** of the scale, and
no amount of further history changes that. If the bottom of the scale ever needs calibrating,
the system has to be changed to trade it, which is a strategy decision and not a measurement.

**And there are two confidences in this project.** This one, from `analysis/mtf_alignment.py`,
is what the sweep labels. The other lives in `brains/technical.py`, runs 0 to 1, and is a
product of factors; the sweep never executes that path, so it is **not measured here at all**.
They are different quantities and must never be averaged, compared, or put on one axis.

## Is the re-sweep worth five hours?

**Not for this question.** The argument, with its weak point named:

- The biggest term of the score (55 of 100 points) is **flat against the outcome** over 17,734
  trades, across its whole traded range.
- The **label** embeds all three terms, and it separates nothing either — 0.4 percentage points
  of hit rate between MODERATE and HIGH.
- **The weak point:** thresholding destroys information, so a *continuous* version of the other
  two terms (agreement 35, volume 10) is not strictly proven flat by a flat *label*. That is the
  only residual the re-sweep would buy, and both measurements point the same way.

**The unparking condition:** a re-sweep is already owed for other reasons — the files predate
the measured cost model, `market_at_order` and `confidence_score` alike. When one is run for
any of those, the continuous column comes free and this curve should be redrawn on it. Do not
buy one for this alone.

## Where it lives

- `analysis/calibration.py` — the measurement; `python analysis/calibration.py` prints it.
- `reports/backtest_report.py` — the curve, the counts and this language are a section of the
  HTML report, which is where the plan asked for the chart.
- `tests/test_calibration.py` — the reconstruction arithmetic, the band counts, and a test
  that a genuinely rising ladder **does** come out rising, so "the curve is flat" cannot mean
  "the code cannot see a slope".
- `docs/trials-ledger.md` — recorded as **10 claims** (five band means, the gap, the gap on
  each mirror side, the two label means). The hit rates carry no standard error; they are
  descriptions, not claims, and are not counted. Say so if that accounting is wrong.

## What this changes

Nothing about the strategy, and that is the point. It closes a question rather than opening
one: the entry engine's own sense of how sure it is carries no information about whether the
trade works. Taken with the rest of phase 7 — gross R indistinguishable from zero, net R
negative, no window in four years that paid for its own execution — it is one more piece of
evidence that what needs changing is **what generates the signals**, not how they are weighted,
filtered or sized.
