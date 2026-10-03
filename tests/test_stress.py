"""The worst stretches the data contains, picked by rule rather than by name.

Naming famous dates is choosing a window after knowing what happened in it, so
the windows here are definitions and the tests check that each one is the
definition it claims. The last test is the one that matters most: the table is
in dollars, which weight by position size, and a sign there is not a sign in R.
"""
import numpy as np
import pandas as pd
import pytest

from analysis.stress import (deepest_fall, frightened, gapped, during, lines,
                             sessions_of, worst_sessions)

SESSIONS = pd.bdate_range("2024-01-02", periods=30)
DATES = [d.date() for d in SESSIONS]


def daily(closes, opens=None):
    """Daily bars as the cache holds them: stamped at the close, in UTC."""
    index = pd.DatetimeIndex([f"{d.date()} 21:00" for d in SESSIONS[:len(closes)]]).tz_localize("UTC")
    return pd.DataFrame({"open": opens if opens is not None else closes,
                         "close": closes}, index=index)


def vix_cache(values):
    """VIX as FRED writes it: stamped at the publishing close, not at midnight."""
    index = pd.DatetimeIndex([f"{d.date()} 16:00" for d in SESSIONS[:len(values)]]).tz_localize("UTC")
    return pd.Series(values, index=index)


# ---------------------------------------------------------------- the sessions

def test_bars_are_trimmed_to_the_sessions_we_traded_and_indexed_by_date():
    trimmed = sessions_of(daily(list(range(100, 130))), DATES[:5])
    assert list(trimmed.index) == DATES[:5]


def test_a_stamped_series_matches_its_session_and_not_midnight():
    # Third time this bug appeared, hence core.timestamps.by_session. A window
    # defined by "VIX in its top 5%" matched no day at all and simply did not
    # appear in the report -- silently.
    climbing = [15.0 + i for i in range(30)]          # a quantile needs spread to mean anything
    window = frightened(vix_cache(climbing), DATES, share=0.1)
    assert window is not None
    assert set(window["days"]) <= set(DATES[26:])      # only the loudest few
    assert DATES[29] in window["days"] and DATES[0] not in window["days"]


# ---------------------------------------------------------------- the windows

def test_the_deepest_fall_runs_from_the_peak_to_the_trough():
    closes = [100.0, 120.0, 110.0, 90.0, 95.0, 130.0]
    fall = deepest_fall(sessions_of(daily(closes), DATES))
    assert fall["move_pct"] == pytest.approx(PERCENT_DROP := (90 - 120) / 120 * 100)
    assert fall["days"][0] == DATES[1] and fall["days"][-1] == DATES[3]


def test_the_biggest_gaps_are_measured_against_the_previous_close():
    closes = [100.0] * 10
    opens = [100.0] * 9 + [110.0]           # one 10% gap up on the last session
    window = gapped(sessions_of(daily(closes, opens), DATES), share=0.2)
    assert DATES[9] in window["days"]


def test_the_worst_sessions_are_the_worst_single_days():
    closes = [100.0, 99.0, 98.0, 80.0, 81.0]
    window = worst_sessions(sessions_of(daily(closes), DATES), count=1)
    assert window["days"] == [DATES[3]]


def test_a_window_needs_two_closes_before_a_move_exists():
    assert gapped(sessions_of(daily([100.0]), DATES)) is None
    assert worst_sessions(sessions_of(daily([100.0]), DATES)) is None


# ---------------------------------------------------------------- what the account did

def ledger(by_day):
    rows = []
    for day, profits in by_day.items():
        for profit in profits:
            rows.append({"profit": float(profit),
                         "closed": pd.Timestamp(f"{day} 18:00", tz="UTC")})
    return pd.DataFrame(rows)


def curve(dates, realized):
    return pd.DataFrame({"date": dates, "realized": realized})


def test_only_the_trades_that_closed_inside_the_window_are_counted():
    closed = ledger({DATES[0]: [10.0, -4.0], DATES[5]: [100.0]})
    inside = during(closed, curve(DATES[:6], [6.0, 0, 0, 0, 0, 100.0]), [DATES[0]], 100_000.0)
    assert inside["trades"] == 2 and inside["profit"] == pytest.approx(6.0)


def test_a_window_with_no_trades_reports_the_count_rather_than_a_zero_that_reads_well():
    empty = during(ledger({DATES[0]: [1.0]}), curve(DATES[:3], [1.0, 0, 0]),
                   [DATES[2]], 100_000.0)
    assert empty["trades"] == 0 and empty["expectancy"] is None


def test_too_few_trades_is_called_no_information_in_the_report():
    closed = ledger({DATES[0]: [5.0]})
    rows = [{"name": "a thin window", "days": [DATES[0]], "move_pct": None,
             "account": during(closed, curve(DATES[:1], [5.0]), [DATES[0]], 100_000.0)}]
    assert "NO INFORMATION" in "\n".join(lines(rows, 100_000.0))


def test_the_report_warns_that_a_sign_in_dollars_is_not_a_sign_in_r():
    # The warning exists because of a real near-miss: the high-VIX window showed
    # +1.2% of the account and gross R inside it was NEGATIVE.
    closed = ledger({DATES[0]: [5.0]})
    text = "\n".join(lines([{"name": "w", "days": [DATES[0]], "move_pct": None,
                             "account": during(closed, curve(DATES[:1], [5.0]),
                                               [DATES[0]], 100_000.0)}], 100_000.0))
    assert "NO ERROR BARS" in text and "not a sign in R" in text


def test_what_the_data_cannot_reach_is_named_rather_than_skipped():
    text = "\n".join(lines([], 100_000.0))
    assert "2020" in text
