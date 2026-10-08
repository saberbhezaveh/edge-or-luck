"""Does this system know when it knows?

The question the plan asks is: was a signal said to be 70% right, right 70%
of the time? Taken
literally it cannot be asked of this system, and saying why is half the task:

**The confidence here is not a probability.** It is a 0-100 score,

    confidence_score = 0.55*|MTF score| + 35*agreement + 10*volume_confirmation

clamped to [0, 100], and then cut into LOW / MODERATE / HIGH at 50 and 75. A 70
on that scale was never a claim that seven trades in ten would work; it is a
weighted sum of how aligned the timeframes were. So "is a 70% signal right 70%
of the time" has no referent. Two questions DO have one, and they are what this
module measures:

1. **Discrimination** -- does a higher score go with a better outcome at all?
   That is the question worth answering first, because if the answer is no then
   calibrating the score is calibrating noise.
2. **Reliability** -- band the score, and plot the outcome actually observed in
   each band, with the count in it. That is the curve the plan wants drawn.
   It is a reliability curve of a SCORE, not of a probability, and the chart
   says so.

### What history can and cannot answer, and why

- **LOW is never traded.** `analysis/entry_risk.py` refuses it outright, so the
  end of the scale the question is most about has no outcomes and never will.
  This is not a gap more history fills; it is the shape of the system. Any
  calibration from this record describes the top half of the scale only.
- **`confidence_score` itself is not in the five-year sweep** -- the column was
  added 2026-09-30 and the files predate it. But it is not lost either: its
  largest term, `|MTF score|`, IS recorded for every signal, and it alone can
  reach 55 of the 100 points. So the continuous curve below is drawn on that
  term, over all 22,145 in-sample signals, instead of on nothing.
- **And the label bounds the rest.** Given the label and |MTF score|, the true
  confidence_score is PARTIALLY IDENTIFIED: it must lie in

      [ max(0.55|mtf|, the label's floor), min(0.55|mtf| + 45, the label's ceiling) ]

  because agreement and volume can contribute at most 45 together. CHECKED
  AGAINST THE DATA, as a prediction made before looking: a HIGH label is
  arithmetically impossible below |mtf| = 54.55, and of 5,452 HIGH rows exactly
  **zero** sit below it (the observed minimum is 57.09). The reconstruction is
  sound; what it is not is tight, and `band_width` reports how loose it is.
- **There are TWO confidences in this project and they are not the same number.**
  This one, from `analysis/mtf_alignment.py`, is what the sweep labels. The other
  lives in `brains/technical.py`, runs 0 to 1, and is a product of factors. The
  sweep never executes that path, so the brain's confidence cannot be measured
  here at all. They must never be averaged, compared, or plotted on one axis.
"""
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.robustness import CONFIDENCE, sidak_threshold, total_trials   # noqa: E402
from analysis.survivorship import difference                                # noqa: E402
from analysis.sweep_report import (FEWEST_FOR_A_SHAPE, QUANTILES,  # noqa: E402
                                   bands, cluster_test)
from core.config import CONFIG                                              # noqa: E402

log = logging.getLogger("analysis.calibration")

ALIGN = CONFIG["alignment"]
SCORE_WEIGHT = ALIGN["confidence_score_weight"]
AGREEMENT_WEIGHT = ALIGN["confidence_agreement_weight"]
VOLUME_WEIGHT = ALIGN["confidence_volume_weight"]
HIGH, MODERATE = ALIGN["high_confidence"], ALIGN["moderate_confidence"]
FULL_SCALE = 100.0
NEVER_TRADED = "LOW"
# The two ends of the scale, named rather than written as strings in four places.
LABELS = ("MODERATE", "HIGH")
MIN_BAND = CONFIG["sweep_report"]["min_trades_per_level"]
# Two bands are the fewest a difference can be taken between; a DIRECTION needs
# three, which is `FEWEST_FOR_A_SHAPE` and is borrowed rather than restated.
FEWEST_FOR_A_DIFFERENCE = 2
# `mtf_score` is recorded rounded to two places, so a reconstruction compared
# against it has to allow one unit in the last place before calling it a breach.
ROUNDED_TO = 0.01


def floor_and_ceiling(label):
    """The confidence_score range a label implies, from the thresholds in config."""
    if label == "HIGH":
        return HIGH, FULL_SCALE
    if label == "MODERATE":
        return MODERATE, HIGH
    return 0.0, MODERATE


def impossible_below():
    """The |MTF score| under which a HIGH label cannot arise. A testable claim."""
    return (HIGH - AGREEMENT_WEIGHT - VOLUME_WEIGHT) / SCORE_WEIGHT


def feasible(frame):
    """Per signal, the interval the unrecorded confidence_score must lie in.

    Partial identification, not a guess: the recorded |MTF score| fixes one term
    exactly and the other two are bounded by their own weights, while the label
    says which side of a threshold the sum fell. Both facts are used.
    """
    frame = frame.copy()
    known = SCORE_WEIGHT * frame["mtf_score"].abs()
    floors = frame["confidence"].map(lambda label: floor_and_ceiling(label)[0])
    ceilings = frame["confidence"].map(lambda label: floor_and_ceiling(label)[1])
    frame["confidence_low"] = np.maximum(known, floors)
    frame["confidence_high"] = np.minimum(known + AGREEMENT_WEIGHT + VOLUME_WEIGHT, ceilings)
    frame["band_width"] = frame["confidence_high"] - frame["confidence_low"]
    return frame


def hits(frame, value="gross_r"):
    """Was it right, as a share -- the outcome the word "calibration" implies.

    Gross, never net: cost is a property of the stop width and the symbol, not
    of how sure the system was, so scoring confidence against net R would mostly
    be scoring confidence against the spread.
    """
    outcomes = frame[value].dropna()
    return None if outcomes.empty else float((outcomes > 0).mean())


def reliability(frame, column, value="gross_r", quantiles=QUANTILES, min_band=MIN_BAND):
    """The curve: one row per band of `column`, with the count in it.

    The count is not decoration. A reliability curve whose buckets are not shown
    is a curve that can be drawn out of six trades.
    """
    frame = frame[frame[value].notna()].copy()
    if frame.empty:
        return None
    # The guard is on what `bands` RETURNED, not on the column after assigning
    # it. The first version asked `if frame["band"] is None`, which is a Series
    # and so is never None -- a guard written against the wrong object, which
    # never fired and could not. It surfaced on 2026-10-08 when `bands` started
    # refusing a degenerate column, and then `.cat` on a column of None raised
    # from three frames away.
    banded = bands(frame, column, quantiles)
    if banded is None:
        return None
    frame["band"] = banded
    rows = []
    for band, part in frame.groupby("band", observed=True):
        if len(part) < min_band:
            continue
        test = cluster_test(part, value=value)
        if test is None:
            continue
        rows.append({"band": str(band), "low": float(part[column].min()),
                     "high": float(part[column].max()), "n": len(part),
                     "symbols": int(part["symbol"].nunique()),
                     "days": int(part["date"].nunique()),
                     "hit_rate": hits(part, value),
                     "mean": test["mean"], "cluster_t": test["cluster_t"],
                     "symbol_t": test["symbol_t"], "se": test["se"]})
    return pd.DataFrame(rows) if rows else None


def by_label(frame, value="gross_r"):
    """The two-point version: the only reading the five-year record supports directly."""
    frame = frame[frame[value].notna()]
    rows = []
    for label in LABELS:
        part = frame[frame["confidence"] == label]
        test = cluster_test(part, value=value) if len(part) >= MIN_BAND else None
        if test is None:
            continue
        rows.append({"label": label, "n": len(part), "hit_rate": hits(part, value),
                     "mean": test["mean"], "cluster_t": test["cluster_t"],
                     "symbol_t": test["symbol_t"], "se": test["se"]})
    return pd.DataFrame(rows) if rows else None


def ends(frame, column, value="gross_r", quantiles=QUANTILES):
    """Top band minus bottom band, through the same clustered estimator.

    Reuses the difference-as-a-mean trick from `analysis/survivorship.py` rather
    than comparing two means by eye: an eye has no standard error.
    """
    frame = frame[frame[value].notna()].copy()
    banded = bands(frame, column, quantiles)       # see `reliability`: guard the RETURN
    if banded is None:
        return None
    frame["band"] = banded
    order = list(banded.cat.categories)
    if len(order) < FEWEST_FOR_A_DIFFERENCE:
        return None
    frame["band"] = frame["band"].astype(str)
    return difference(frame, "band", str(order[-1]), str(order[0]), value)


def mirror(frame, column, value="gross_r", quantiles=QUANTILES):
    """The same difference on each side, because a score can be reading beta.

    A real "the system knows when it knows" effect improves LONG and SHORT
    alike. One side improving while the other does not is market direction
    wearing a confidence label -- which is exactly what killed the structural
    wall and the high-VIX window.
    """
    return {side: ends(frame[frame["direction"] == side], column, value, quantiles)
            for side in ("LONG", "SHORT")}


def measure(frame, column="abs_mtf", value="gross_r", trials=10):
    """Everything above, once, with the bar it would have to clear.

    Ten trials, counted the same way the walk-forward and survivorship entries
    were: the five band means, the difference between the ends, that difference
    again on each side of the mirror, and the two label means. The HIT RATES are
    not counted, because they are reported without a standard error -- they are
    descriptions, like the dollar rows in the stress table, and nothing here
    claims one of them. Say so if that accounting is wrong.
    """
    frame = feasible(frame)
    frame["abs_mtf"] = frame["mtf_score"].abs()
    curve = reliability(frame, column, value)
    looked = total_trials() + trials
    return {"column": column, "curve": curve, "labels": by_label(frame, value),
            "ends": ends(frame, column, value), "mirror": mirror(frame, column, value),
            "monotone": None if curve is None or len(curve) < FEWEST_FOR_A_SHAPE else
            bool(np.all(np.diff(curve["mean"].to_numpy()) > 0)
                 or np.all(np.diff(curve["mean"].to_numpy()) < 0)),
            "hit_monotone": None if curve is None or len(curve) < FEWEST_FOR_A_SHAPE else
            bool(np.all(np.diff(curve["hit_rate"].to_numpy()) > 0)
                 or np.all(np.diff(curve["hit_rate"].to_numpy()) < 0)),
            "width": {"median": float(frame["band_width"].median()),
                      "min": float(frame["band_width"].min()),
                      "max": float(frame["band_width"].max())},
            "impossible_below": impossible_below(),
            "violations": int((frame["confidence"].eq("HIGH")
                               & (frame["mtf_score"].abs() < impossible_below() - ROUNDED_TO)).sum()),
            "trials": looked, "bar": sidak_threshold(looked)}


def lines(found):
    """The report, with what it is NOT able to say kept beside what it is."""
    out = []
    curve = found["curve"]
    if curve is None:
        out.append("  no band had enough trades to measure")
    else:
        out.append(f"  {'band of |MTF score|':26}{'n':>7}{'symbols':>9}{'days':>7}"
                   f"{'hit rate':>10}{'gross R':>10}{'two-way t':>11}{'per-sym t':>11}")
        for row in curve.itertuples():
            out.append(f"  {row.band[:26]:26}{row.n:>7,}{row.symbols:>9}{row.days:>7,}"
                       f"{100 * row.hit_rate:>9.1f}%{row.mean:>+10.4f}"
                       f"{row.cluster_t:>+11.2f}{row.symbol_t:>+11.2f}")
        out.append(f"  gross R rises or falls in order: "
                   f"{'YES' if found['monotone'] else 'NO'}   "
                   f"hit rate in order: {'YES' if found['hit_monotone'] else 'NO'}")
    gap = found["ends"]
    if gap:
        low = gap["mean"] - CONFIDENCE * gap["se"]
        high = gap["mean"] + CONFIDENCE * gap["se"]
        out.append(f"  most-confident band minus least: {gap['mean']:+.4f} gross R, "
                   f"two-way t {gap['cluster_t']:+.2f}, per-symbol t {gap['symbol_t']:+.2f}, "
                   f"95% [{low:+.4f}, {high:+.4f}]")
        clears = abs(gap["cluster_t"]) >= found["bar"] and abs(gap["symbol_t"]) >= found["bar"]
        out.append(f"      against a Sidak bar of {found['bar']:.2f} at {found['trials']:,} "
                   f"trials -- {'CLEARS' if clears else 'BELOW THE BAR'}")
    for side, test in found["mirror"].items():
        if test:
            out.append(f"      {side:6} {test['mean']:+.4f} (t {test['cluster_t']:+.2f})")
    labels = found["labels"]
    if labels is not None:
        out.append("")
        out.append(f"  {'the label itself':26}{'n':>7}{'hit rate':>19}{'gross R':>10}"
                   f"{'two-way t':>11}")
        for row in labels.itertuples():
            out.append(f"  {row.label:26}{row.n:>7,}{100 * row.hit_rate:>18.1f}%"
                       f"{row.mean:>+10.4f}{row.cluster_t:>+11.2f}")
    width = found["width"]
    out.append("")
    out.append(f"  The unrecorded confidence_score is pinned to a band "
               f"{width['median']:.1f} points wide at the median "
               f"({width['min']:.1f} to {width['max']:.1f}) by the label and |MTF score| "
               f"together. A HIGH label is arithmetically impossible below |MTF| "
               f"{found['impossible_below']:.2f}, and {found['violations']} rows break that.")
    out.append(f"  {NEVER_TRADED} is REFUSED by the entry engine, so the bottom of the scale "
               f"has no outcomes and never will. Everything above describes the top half "
               f"only, and no amount of further history changes that.")
    out.append("  This is a reliability curve of a SCORE, not of a probability. The score was "
               "never a claim about how often a trade works, so a band sitting at 45% is not "
               "the score being 'wrong by 25 points' -- there is no number it was promising.")
    out.append("  The OTHER confidence -- brains/technical.py, 0 to 1, a product of factors -- "
               "is a different quantity and the sweep never runs that path. It is not "
               "measured here and must not be averaged with this one.")
    return out


def main():
    from core.logging_setup import setup_logging

    from analysis.sweep_report import load

    setup_logging()
    frame = load()
    if frame is None:
        log.error("no sweep on disk; run analysis/backtest_sweep.py first")
        return 1
    log.info("=" * 96)
    log.info("DOES THIS SYSTEM KNOW WHEN IT KNOWS?")
    log.info("=" * 96)
    log.info(f"  {len(frame):,} in-sample signals, "
             f"{int(frame['gross_r'].notna().sum()):,} of them filled")
    for line in lines(measure(frame)):
        log.info(line)
    return 0


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "calibration")
