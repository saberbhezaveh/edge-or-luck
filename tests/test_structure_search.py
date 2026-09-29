"""The pre-registered grid, and the control that killed its first result.

Three cells cleared the bar on 2026-09-29 and none of them survived the drift
control: LONG improved with the horizon and SHORT deteriorated, in mirror,
which is what holding exposure looks like and not what an edge looks like.
"""
import numpy as np
import pandas as pd
import pytest

from analysis.robustness import sensitivity
from analysis.structure_search import HORIZONS, STOPS, TARGETS, combinations, resolve_all
from tests.conftest import rth_index


def book(rows):
    """One symbol's bars as the search consumes them: plain numpy arrays."""
    index = rth_index(3, "5min")[:len(rows)]
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float)
    return {"AAPL": {"index": index, "high": frame["high"].to_numpy(),
                     "low": frame["low"].to_numpy(), "close": frame["close"].to_numpy()}}, index


def signal(index, direction="LONG", entry=100.0, stop=98.0):
    return pd.DataFrame([{"symbol": "AAPL", "entry_timestamp": index[0], "direction": direction,
                          "signal_entry": entry, "stop_loss": stop,
                          "estimated_costs_per_share": 0.05, "date": index[0].date()}])


# ---------------------------------------------------------------- the grid is the document's

def test_the_grid_is_exactly_what_was_pre_registered():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "docs" / "structure-search.md").read_text()
    assert "`12, 24, 48, 78, 156, 390`" in text
    assert "`1.0, 1.5, 2.0, 3.0, None`" in text
    assert "`0.75, 1.0, 1.5, 2.0, 3.0`" in text
    assert HORIZONS == (12, 24, 48, 78, 156, 390)
    assert TARGETS == (1.0, 1.5, 2.0, 3.0, None)
    assert STOPS == (0.75, 1.0, 1.5, 2.0, 3.0)
    assert len(combinations()) == 150


# ---------------------------------------------------------------- the same three fill rules

def test_a_signal_the_market_never_filled_scores_nothing():
    frames, index = book([(102.0, 102.5, 101.5, 102.0)] * 6)
    scores = resolve_all(frames, signal(index), np.array([0]), 4, 2.0, 1.0)
    assert np.isnan(scores[0])


def test_a_bar_that_could_be_either_is_a_stop():
    frames, index = book([(100.0, 100.2, 99.8, 100.0), (100.0, 104.5, 97.5, 101.0)])
    scores = resolve_all(frames, signal(index), np.array([0]), 4, 2.0, 1.0)
    assert scores[0] == pytest.approx(-1.0)


def test_the_stop_multiple_widens_the_stop_and_rescales_r():
    # The same bar that stops a x1.0 trade leaves a x2.0 one alive to the horizon.
    frames, index = book([(100.0, 100.2, 99.8, 100.0), (100.0, 100.5, 97.5, 100.0),
                          (100.0, 100.2, 99.9, 100.0)])
    tight = resolve_all(frames, signal(index), np.array([0]), 4, None, 1.0)
    wide = resolve_all(frames, signal(index), np.array([0]), 4, None, 2.0)
    assert tight[0] == pytest.approx(-1.0)          # stopped at 98
    assert wide[0] > -1.0                           # stop is at 96, never touched


def test_no_target_lets_a_trade_run_to_the_horizon():
    rows = [(100.0, 100.2, 99.8, 100.0), (100.0, 104.5, 100.0, 104.0),
            (104.0, 110.0, 104.0, 109.0)]
    frames, index = book(rows)
    capped = resolve_all(frames, signal(index), np.array([0]), 4, 2.0, 1.0)
    free = resolve_all(frames, signal(index), np.array([0]), 4, None, 1.0)
    assert capped[0] == pytest.approx(2.0)          # taken at the 2R target
    assert free[0] > capped[0]                      # left alone it kept going


def test_a_shorter_horizon_cuts_the_trade_off():
    rows = [(100.0, 100.2, 99.8, 100.0)] * 3 + [(100.0, 104.5, 100.0, 104.2)]
    frames, index = book(rows)
    short = resolve_all(frames, signal(index), np.array([0]), 2, 2.0, 1.0)
    long_enough = resolve_all(frames, signal(index), np.array([0]), 6, 2.0, 1.0)
    assert short[0] != pytest.approx(2.0)
    assert long_enough[0] == pytest.approx(2.0)


def test_a_short_is_measured_in_its_own_direction():
    rows = [(100.0, 100.2, 99.8, 100.0), (100.0, 100.0, 95.5, 96.0)]
    frames, index = book(rows)
    scores = resolve_all(frames, signal(index, direction="SHORT", stop=102.0),
                         np.array([0]), 4, 2.0, 1.0)
    assert scores[0] == pytest.approx(2.0)          # 4 points gained on 2 risked


# ---------------------------------------------------------------- judging the right cell

def test_sensitivity_judges_the_cell_it_was_asked_about():
    """The first version always answered about the line's maximum instead.

    A caller asking "is MY cell a spike" was told about a different cell, which
    reads as an answer and is not one.
    """
    scores = {12: 0.05, 24: 0.06, 48: 0.10, 78: 0.09, 156: 0.12, 390: 0.16}
    about_best = sensitivity(scores)
    about_cell = sensitivity(scores, at=12)
    assert about_best["best_at"] == 390
    assert about_cell["best_at"] == 12
    assert about_cell["neighbours"] == pytest.approx(0.06)


def test_a_monotone_line_is_a_plateau_everywhere_not_a_spike():
    # What the real search found: a gradient, not a lone good cell.
    scores = {12: 0.05, 24: 0.06, 48: 0.10, 78: 0.09, 156: 0.12, 390: 0.16}
    assert not sensitivity(scores, at=48)["is_spike"]
    assert not sensitivity(scores, at=390)["is_spike"]
