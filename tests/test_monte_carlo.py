"""The same trades in a different order — and what assuming independence costs.

The design is one choice: resample blocks of whole DAYS, not single trades. It
is the same lesson the clustering taught, and the test below builds the case
where it matters and measures the difference, rather than asserting it.

The other thing held still here is that resampling cannot invent anything. The
mean of the resampled finishes is the original finish by construction, and that
is the oracle: if it drifts, the resampling is not resampling.
"""
import numpy as np
import pandas as pd
import pytest

from analysis.monte_carlo import bleed, daily_profit, lines, paths, report, worst_fall

START = 100_000.0
SESSIONS = pd.bdate_range("2024-01-02", periods=40)


def ledger(by_session):
    """One row per trade, stamped with the session it closed in."""
    rows = []
    for day, profits in zip(SESSIONS, by_session):
        for profit in profits:
            rows.append({"profit": float(profit),
                         "closed": pd.Timestamp(f"{day.date()} 18:00", tz="UTC")})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- the unit

def test_a_session_is_the_sum_of_what_closed_in_it():
    totals = daily_profit(ledger([[10.0, -4.0], [1.0], [-5.0, -5.0, 2.0]]))
    assert list(totals) == [6.0, 1.0, -8.0]


def test_an_empty_ledger_has_nothing_to_resample():
    assert daily_profit(pd.DataFrame({"profit": [], "closed": []})) is None
    assert daily_profit(None) is None


def test_the_deepest_fall_is_measured_from_the_peak_it_fell_from():
    # +10, then -20: the peak is 110,000 and the trough 90,000.
    assert worst_fall(np.array([10_000.0, -20_000.0]), START) == pytest.approx(
        (90_000 - 110_000) / 110_000)


def test_a_path_that_only_rises_never_falls():
    assert worst_fall(np.array([1.0, 2.0, 3.0]), START) == 0.0


# ---------------------------------------------------------------- the oracle

def test_resampling_cannot_change_the_average_outcome():
    # With replacement from the same population, the expected finish is the
    # original finish. If this drifts, the resampling is not resampling.
    profits = np.array([5.0, -3.0, 11.0, -20.0, 2.0] * 8)
    drawn = paths(profits, draws=4_000, seed=1, equity=START)
    assert float(np.mean(drawn["final"])) == pytest.approx(
        START + profits.sum(), rel=0.02)


def test_the_same_seed_gives_the_same_interval():
    profits = np.array([5.0, -3.0, 11.0, -20.0])
    first = paths(profits, draws=200, seed=3, equity=START)
    again = paths(profits, draws=200, seed=3, equity=START)
    assert np.allclose(first["drawdown"], again["drawdown"])


# ---------------------------------------------------------------- blocks against trades

def test_assuming_trades_are_independent_narrows_the_tail():
    # Days that are entirely good or entirely bad: exactly the clustering the
    # two-way test was built for. Resampling trades one at a time shuffles the
    # bad days apart and so cannot build the deep falls that really happen.
    good, bad = [40.0] * 5, [-40.0] * 5
    closed = ledger([good if n % 2 else bad for n in range(len(SESSIONS))])
    numbers = report(closed, equity=START, draws=2_000, seed=5)
    by_day = np.quantile(numbers["by_day"]["drawdown"], 0.05)
    by_trade = np.quantile(numbers["by_trade"]["drawdown"], 0.05)
    assert by_day < by_trade        # the honest one is deeper


def test_both_resamplings_are_reported_so_the_difference_is_visible():
    closed = ledger([[5.0, -3.0]] * len(SESSIONS))
    numbers = report(closed, equity=START, draws=200, seed=5)
    text = "\n".join(lines(numbers, observed=-1.0))
    assert "blocks of whole days" in text and "assumed independent" in text


# ---------------------------------------------------------------- the bleed

def test_a_winning_strategy_has_no_bleed_to_measure():
    assert bleed(+1.0, START) is None


def test_the_bleed_is_longer_for_a_bigger_slice_of_the_account():
    worn = bleed(-1.0, 1_000.0, levels=[0.1, 0.5])
    assert worn[0.1] == 100 and worn[0.5] == 500


def test_the_realised_drawdown_is_placed_in_the_distribution_the_right_way_round():
    # The first draft said the realised fall was "deeper than 72% of the paths"
    # when 72% of the paths were deeper than it -- an inverted sentence that
    # turns a warning into reassurance.
    closed = ledger([[-10.0]] * len(SESSIONS))
    numbers = report(closed, equity=START, draws=200, seed=5)
    shallow = "\n".join(lines(numbers, observed=-0.0001))
    assert "100% of the resampled paths fell FURTHER" in shallow
