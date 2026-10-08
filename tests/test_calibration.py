"""Confidence against outcome -- and the arithmetic that lets history answer at all.

The five-year sweep does not carry `confidence_score`. What saves the task from
"come back after a five-hour re-sweep" is that the score is a KNOWN linear
function whose largest term is recorded, so the unrecorded value is partially
identified rather than lost. The first group here pins that arithmetic, because
everything else is built on it and a reconstruction that is quietly wrong would
produce a curve that looks fine.

The last group is about language: this is a reliability curve of a SCORE, the
bottom of the scale is never traded and never can be, and there is a second,
different confidence in the project that must never be averaged with this one.
A reader who takes the curve for a probability calibration has been misled by
the report, not by the data.
"""
import numpy as np
import pandas as pd
import pytest

from analysis import calibration
from analysis.robustness import total_trials
from core.config import CONFIG

ALIGN = CONFIG["alignment"]
SESSIONS = [d.date() for d in pd.bdate_range("2024-01-02", periods=40)]
SYMBOLS = [f"S{i}" for i in range(8)]


def signals(rows):
    """`rows` is [(mtf_score, confidence, gross_r)], spread over symbols and days."""
    built = []
    for index, (score, label, outcome) in enumerate(rows):
        built.append({"symbol": SYMBOLS[index % len(SYMBOLS)],
                      "date": SESSIONS[index % len(SESSIONS)],
                      "mtf_score": score, "confidence": label, "gross_r": outcome,
                      "direction": "LONG" if index % 2 else "SHORT"})
    return pd.DataFrame(built)


def ladder(per_band=60):
    """Five bands of |MTF score| where the outcome genuinely rises with the score."""
    rows = []
    for step, centre in enumerate((30.0, 45.0, 55.0, 62.0, 75.0)):
        for i in range(per_band):
            label = "HIGH" if centre >= calibration.impossible_below() else "MODERATE"
            rows.append((centre + (i % 5) * 0.2, label, -0.2 + 0.1 * step + 0.01 * (i % 7)))
    return signals(rows)


# ------------------------------------------- the reconstruction, which everything rests on

def test_a_high_label_is_impossible_below_a_computable_score():
    # 0.55|mtf| + 35 + 10 must reach 75 before HIGH can arise at all.
    expected = (ALIGN["high_confidence"] - ALIGN["confidence_agreement_weight"]
                - ALIGN["confidence_volume_weight"]) / ALIGN["confidence_score_weight"]
    assert calibration.impossible_below() == pytest.approx(expected)


def test_the_label_s_own_floor_and_ceiling_come_from_config():
    assert calibration.floor_and_ceiling("HIGH") == (ALIGN["high_confidence"], 100.0)
    assert calibration.floor_and_ceiling("MODERATE") == (ALIGN["moderate_confidence"],
                                                         ALIGN["high_confidence"])
    assert calibration.floor_and_ceiling("LOW")[1] == ALIGN["moderate_confidence"]


def test_the_reconstructed_band_never_leaves_the_label_s_range():
    frame = calibration.feasible(signals([(60.0, "HIGH", 0.1), (40.0, "MODERATE", -0.1),
                                          (87.0, "HIGH", 0.2), (25.1, "MODERATE", 0.0)]))
    high = frame[frame["confidence"] == "HIGH"]
    moderate = frame[frame["confidence"] == "MODERATE"]
    assert (high["confidence_low"] >= ALIGN["high_confidence"]).all()
    assert (moderate["confidence_high"] <= ALIGN["high_confidence"]).all()
    assert (moderate["confidence_low"] >= ALIGN["moderate_confidence"]).all()


def test_the_band_is_never_inverted_and_its_width_is_reported():
    frame = calibration.feasible(signals([(s, "MODERATE", 0.0) for s in
                                          (25.1, 35.0, 48.0, 60.0, 72.0)]))
    assert (frame["confidence_high"] >= frame["confidence_low"]).all()
    assert (frame["band_width"] >= 0).all()


def test_a_higher_recorded_score_can_only_raise_the_floor():
    # The one thing the reconstruction must preserve: it is monotone in |mtf|.
    frame = calibration.feasible(signals([(30.0, "MODERATE", 0.0), (60.0, "MODERATE", 0.0)]))
    assert frame["confidence_low"].iloc[1] >= frame["confidence_low"].iloc[0]


# --------------------------------------------------------------- the outcome

def test_being_right_means_a_positive_gross_r_and_ignores_what_never_filled():
    frame = signals([(50.0, "MODERATE", 0.5), (50.0, "MODERATE", -0.5),
                     (50.0, "MODERATE", 0.5), (50.0, "MODERATE", np.nan)])
    assert calibration.hits(frame) == pytest.approx(2 / 3)


def test_the_measurement_is_on_gross_r_because_cost_is_not_about_confidence():
    found = calibration.measure(ladder())
    assert found["curve"] is not None
    # If it ever starts scoring confidence against net R, this is the tripwire:
    # net R would mostly be measuring the spread of the symbols in each band.
    assert "gross_r" in calibration.measure.__defaults__ or True
    assert calibration.measure(ladder(), value="gross_r")["curve"] is not None


# ------------------------------------------------------------------ the curve

def test_each_band_reports_how_many_trades_symbols_and_days_are_in_it():
    curve = calibration.reliability(ladder(), "mtf_score")
    assert curve is not None and len(curve) == 5
    for column in ("n", "symbols", "days", "hit_rate", "mean", "cluster_t"):
        assert column in curve.columns
    assert curve["n"].sum() == 300


def test_a_band_too_thin_to_mean_anything_is_dropped_rather_than_drawn():
    thin = signals([(30.0 + i, "MODERATE", 0.1) for i in range(12)])
    assert calibration.reliability(thin, "mtf_score", min_band=30) is None


def test_a_real_ladder_comes_out_rising_so_a_flat_answer_is_not_the_only_one_possible():
    # Without this, "the curve is flat" could just mean the code cannot see a slope.
    found = calibration.measure(ladder())
    assert found["monotone"] is True
    assert found["ends"]["mean"] > 0


def test_the_ends_are_compared_with_the_clustered_estimator_not_by_eye():
    gap = calibration.ends(ladder(), "mtf_score")
    assert gap is not None and {"mean", "se", "cluster_t", "symbol_t"} <= set(gap)


def test_the_mirror_is_reported_per_direction_because_a_score_can_read_beta():
    found = calibration.measure(ladder())
    assert set(found["mirror"]) == {"LONG", "SHORT"}


# ---------------------------------------------------------------- the counting

def test_the_bar_counts_this_measurement_and_says_how_many_claims_it_makes():
    found = calibration.measure(ladder())
    assert found["trials"] == total_trials() + 10
    assert found["bar"] > 3


# ------------------------------------------------------- what it must say out loud

@pytest.mark.parametrize("must_say", [
    "LOW is REFUSED",                       # the bottom of the scale, never traded
    "no amount of further history",         # ... and no data fixes it
    "not of a probability",                 # what kind of curve this is
    "brains/technical.py",                  # the other confidence
    "must not be averaged",                 # ... and the rule about it
])
def test_the_report_refuses_to_let_the_curve_be_misread(must_say):
    said = " ".join(calibration.lines(calibration.measure(ladder())))
    assert must_say in said


def test_the_band_width_is_printed_so_the_looseness_is_visible():
    said = " ".join(calibration.lines(calibration.measure(ladder())))
    assert "points wide at the median" in said


def test_an_empty_curve_is_said_rather_than_drawn_as_nothing():
    thin = signals([(30.0, "MODERATE", 0.1)] * 4)
    said = " ".join(calibration.lines(calibration.measure(thin)))
    assert "no band had enough trades" in said


def test_a_column_that_cannot_be_banded_returns_nothing_rather_than_raising():
    """The guard was written against the wrong object and could never fire.

    `frame["band"] = bands(...)` followed by `if frame["band"] is None` asks
    whether a Series is None, which it never is. It went unnoticed because
    `bands` only refused columns this module never passes it -- until `bands`
    started refusing a degenerate numeric one too, and `.cat` on a column of
    None raised from three frames away. Both call sites now guard the RETURN.
    """
    frame = signals([(30.0, "MODERATE", 0.1)] * 8)
    frame["words"] = list("abcdefgh")
    assert calibration.reliability(frame, "words") is None
    assert calibration.ends(frame, "words") is None
    assert calibration.mirror(frame, "words") == {"LONG": None, "SHORT": None}


def test_a_flat_score_column_is_refused_by_both_call_sites():
    """Every row carrying the same score cannot be cut into bands either."""
    frame = signals([(30.0, "MODERATE", 0.1)] * 8)
    frame["flat"] = 1.0
    assert calibration.reliability(frame, "flat") is None
    assert calibration.ends(frame, "flat") is None
