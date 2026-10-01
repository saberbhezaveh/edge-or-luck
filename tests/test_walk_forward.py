"""Rolling the same measurement forward, and rolling our own search with it.

The predictions these windows test are frozen in `docs/walk-forward.md`,
committed before the module existed. What is held still here is the machinery:
that the windows do not overlap, that a window is judged on its own trades, that
the go-live rule needs both bars and a positive result, and that a grid cell is
matched by value rather than by identity -- the last one because matching by
identity quietly answered one of the four predictions on two folds out of seven.
"""
import pandas as pd
import pytest

from analysis.walk_forward import GEOMETRY, folds, measure, same_cell, would_declare

DAYS = [d.date() for d in pd.bdate_range("2024-01-01", periods=12)]


def trades(by_day):
    """One row per (day, symbol) with the net R the test wants it to have."""
    rows = []
    for day, (value, symbols) in by_day.items():
        for symbol in symbols:
            rows.append({"date": day, "symbol": symbol, "net_r_new": value,
                         "gross_r": value, "entry_timestamp": pd.Timestamp(day, tz="UTC")})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- the windows

def test_test_windows_do_not_overlap():
    # Two test windows sharing days share their errors, and the whole question
    # is whether independent stretches of time agree.
    cut = folds(DAYS, 3, 3)
    seen = [day for _, test in cut for day in test]
    assert len(seen) == len(set(seen))


def test_the_train_window_rolls_rather_than_anchoring():
    cut = folds(DAYS, 3, 3)
    assert cut[0][0] == DAYS[0:3] and cut[0][1] == DAYS[3:6]
    assert cut[1][0] == DAYS[3:6] and cut[1][1] == DAYS[6:9]
    assert len(cut) == 3


def test_a_part_window_at_the_end_is_dropped_rather_than_shortened():
    # A short last window would have a bigger error than the rest and would be
    # read beside them as though it did not.
    assert len(folds(DAYS[:8], 3, 3)) == 1
    assert folds(DAYS[:5], 3, 3) == []


def test_the_geometry_is_the_pre_registered_one():
    assert GEOMETRY == ((126, 126), (252, 252))


# ---------------------------------------------------------------- what a window is judged on

def test_a_window_is_measured_on_its_own_trades_only():
    frame = trades({DAYS[0]: (1.0, "ABCDE"), DAYS[5]: (-1.0, "ABCDE")})
    assert measure(frame, [DAYS[0]])["mean"] == pytest.approx(1.0)
    assert measure(frame, [DAYS[5]])["mean"] == pytest.approx(-1.0)


def test_a_window_with_no_trades_says_so_rather_than_returning_zero():
    assert measure(trades({DAYS[0]: (1.0, "ABCDE")}), [DAYS[9]]) is None


# ---------------------------------------------------------------- the go-live rule

def test_the_rule_will_not_declare_an_edge_on_a_losing_window():
    frame = trades({day: (-1.0, "ABCDEFGHIJ") for day in DAYS[:6]})
    assert would_declare(frame, DAYS[:6], bar=1.0)["declare"] is False


def test_the_rule_needs_both_bars_not_just_the_clustered_one():
    # One symbol carrying the whole result clears a clustered test and fails the
    # unweighted mean of per-symbol means, which is why both are required.
    loud = trades({day: (1.0, "A") for day in DAYS[:6]})
    quiet = trades({day: (0.0, "BCDEFGHIJ") for day in DAYS[:6]})
    frame = pd.concat([loud, quiet], ignore_index=True)
    verdict = would_declare(frame, DAYS[:6], bar=1.5)
    assert verdict["net_r"] > 0
    assert verdict["declare"] is False


# ---------------------------------------------------------------- matching a grid cell

def table():
    return pd.DataFrame([{"horizon": 12, "target": 2.0, "stop": 1.5, "gross_r": 0.1},
                         {"horizon": 12, "target": None, "stop": 1.5, "gross_r": 0.2},
                         {"horizon": 24, "target": None, "stop": 1.5, "gross_r": 0.3}])


def test_a_cell_with_no_target_is_matched_by_value_not_by_identity():
    # The grid's open-ended target is None going in and NaN coming out, and
    # `nan == nan` is False. Matching on identity lost five of seven folds and
    # answered a pre-registered prediction on the two that were left.
    found = same_cell(table(), {"horizon": 12, "target": float("nan"), "stop": 1.5})
    assert len(found) == 1 and found["gross_r"].iloc[0] == pytest.approx(0.2)


def test_a_cell_with_a_target_does_not_match_the_one_without():
    found = same_cell(table(), {"horizon": 12, "target": 2.0, "stop": 1.5})
    assert len(found) == 1 and found["gross_r"].iloc[0] == pytest.approx(0.1)


def test_a_cell_the_window_never_produced_matches_nothing():
    assert same_cell(table(), {"horizon": 78, "target": 2.0, "stop": 1.5}).empty
