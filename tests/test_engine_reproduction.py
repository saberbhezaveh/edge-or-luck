"""The bridge from a research panel to a submitted trade record.

The real comparison runs on five years of cached bars and is committed in
`docs/engine-reproduction.md`. This file is what a test can hold: a small
synthetic panel put down BOTH paths -- `analysis.candidates.score`, which
produced phase 8's committed numbers, and the engine, from round trips at
prices -- with the assertion that every traded quantity agrees.

That assertion is not circular. The two paths compute the same quantity from
different inputs: the research multiplies a stored return by a side, and the
engine divides a price difference by a price. If the bridge's price algebra were
wrong by so much as a sign, the means would not meet.
"""
import datetime as dt

import numpy as np
import pandas as pd
import pytest

from analysis.candidates import FADE, FOLLOW, score
from analysis.reproduce_phase_8 import CLOSE_ENOUGH, one_form
from engine.cost_contract import CostModelContract
from engine.costs import BUY, SELL, Leg, OutOfRange, RoundTrip
from engine.record import ABSENT, LIVE
from engine.reproduction import SESSION_CLOSES, MeasuredBpsCost, as_record, trade_rows

SIGNAL, OUTCOME = "first_window", "last_half_hour"
FIRST = dt.date(2024, 1, 2)
WINDOW = (FIRST, FIRST + dt.timedelta(days=200))
COST_BPS = 1.76          # the plain bucket's measured round trip, as phase 8 charged it
CLAIMS = 40


def panel(symbols=6, days=40, seed=7, **columns):
    """A panel of the shape `analysis/power.session_rows` returns, in miniature."""
    rng = np.random.default_rng(seed)
    rows = []
    for which in range(symbols):
        base = 50.0 + 10.0 * which
        for day in range(days):
            rows.append({
                "symbol": "SYM{}".format(which),
                "date": FIRST + dt.timedelta(days=day),
                "close": base * (1.0 + rng.normal(0, 0.01)),
                SIGNAL: rng.normal(0, 0.004),
                OUTCOME: rng.normal(0, 0.003),
            })
    frame = pd.DataFrame(rows)
    for name, value in columns.items():
        frame[name] = value
    return frame


# --- the cost model the research's own figure is charged through ----------


class TestMeasuredBpsContract(CostModelContract):
    def model(self):
        return MeasuredBpsCost(COST_BPS, *WINDOW)

    def trip(self, **overrides):
        return RoundTrip(
            symbol="SYM0",
            entry=Leg(50.0, 1, BUY, dt.datetime.combine(FIRST, dt.time(15, 30))),
            exit=Leg(50.5, 1, SELL, dt.datetime.combine(FIRST, dt.time(16, 0))),
            extras=dict(overrides),
        )


def test_the_measured_rate_is_charged_as_basis_points_of_notional():
    model = MeasuredBpsCost(COST_BPS, *WINDOW)
    trip = RoundTrip(
        symbol="SYM0",
        entry=Leg(100.0, 20, BUY, dt.datetime.combine(FIRST, dt.time(15, 30))),
        exit=Leg(101.0, 20, SELL, dt.datetime.combine(FIRST, dt.time(16, 0))),
        extras={},
    )
    assert model.round_trip(trip).total == pytest.approx(2000.0 * COST_BPS / 10_000)


def test_a_trade_outside_the_window_the_rate_was_measured_on_is_refused():
    """The rate came off one panel. Charging it to another decade is the stale-rate
    mistake the cost interface exists to prevent."""
    model = MeasuredBpsCost(COST_BPS, *WINDOW)
    when = dt.datetime(2019, 6, 3, 15, 30)
    trip = RoundTrip("SYM0", Leg(50.0, 1, BUY, when),
                     Leg(50.5, 1, SELL, when.replace(hour=16)), extras={})
    with pytest.raises(OutOfRange, match="measured on"):
        model.round_trip(trip)


def test_a_negative_rate_is_refused_at_construction():
    with pytest.raises(ValueError, match="not a cost"):
        MeasuredBpsCost(-1.0, *WINDOW)


# --- the price algebra, which is the only thing the bridge invents --------


def test_the_entry_price_inverts_the_outcome_column_exactly():
    """`session_rows` built the outcome as close/entry - 1, so entry is
    close/(1+outcome). If that inversion drifts, every basis point drifts."""
    frame = panel(symbols=2, days=5)
    rows = trade_rows(frame, SIGNAL, OUTCOME, FOLLOW)
    assert len(rows) == 10
    for row, (_, source) in zip(rows, frame.iterrows()):
        moved = row["exit_price"] / row["entry_price"] - 1.0
        assert moved == pytest.approx(source[OUTCOME], rel=1e-12)


def test_the_side_follows_the_signal_and_the_fade_reverses_it():
    frame = panel(symbols=1, days=6)
    followed = trade_rows(frame, SIGNAL, OUTCOME, FOLLOW)
    faded = trade_rows(frame, SIGNAL, OUTCOME, FADE)
    assert [row["direction"] for row in followed] == \
        [("SHORT" if row["direction"] == "LONG" else "LONG") for row in faded]


def test_the_trade_is_held_between_the_hours_the_outcome_column_measures():
    rows = trade_rows(panel(symbols=1, days=1), SIGNAL, OUTCOME, FOLLOW)
    assert rows[0]["entry_at"].time() == dt.time(15, 30)
    assert rows[0]["exit_at"].time() == dt.time(SESSION_CLOSES // 60, 0)


def test_a_row_the_sign_rule_would_drop_is_dropped_here_too():
    frame = panel(symbols=1, days=6)
    frame.loc[0, SIGNAL] = 0.0           # names no side
    frame.loc[1, OUTCOME] = np.nan       # nothing to measure
    frame.loc[2, SIGNAL] = np.nan
    assert len(trade_rows(frame, SIGNAL, OUTCOME, FOLLOW)) == 3


def test_a_horizon_trade_has_no_stop_and_the_record_says_so():
    """The exit IS the horizon, so there is nothing to express in R. The engine
    must fall back to basis points rather than invent a stop."""
    record = as_record(panel(symbols=2, days=5), SIGNAL, OUTCOME, FOLLOW,
                       variants_tried=CLAIMS)
    assert record.stops == ABSENT
    assert record.provenance == LIVE
    assert not record.usable_in_r


# --- both paths, same numbers --------------------------------------------


@pytest.mark.parametrize("direction", [FOLLOW, FADE])
def test_every_traded_quantity_agrees_between_the_two_paths(direction):
    frame = panel()
    found = one_form(frame, False, SIGNAL, OUTCOME, direction, CLAIMS, COST_BPS, WINDOW)
    assert found is not None
    assert found["worst"] <= CLOSE_ENOUGH, found["pairs"]
    for quantity, (ours, theirs) in found["pairs"].items():
        assert ours == pytest.approx(theirs, rel=1e-9), quantity


def test_the_engine_scores_net_where_the_research_scored_gross():
    """Not a disagreement: a deliberate difference, and its size is arithmetic.
    Subtracting a constant moves the mean and leaves the error alone."""
    frame = panel()
    found = one_form(frame, False, SIGNAL, OUTCOME, FOLLOW, CLAIMS, COST_BPS, WINDOW)
    gross_t = found["pairs"]["gross t"][0]
    assert found["net_t"] == pytest.approx(gross_t - COST_BPS / found["se"], rel=1e-9)


def test_nothing_is_left_unpriced_when_the_rate_covers_the_window():
    frame = panel()
    found = one_form(frame, False, SIGNAL, OUTCOME, FOLLOW, CLAIMS, COST_BPS, WINDOW)
    assert found["trades_unpriced"] == 0


def test_the_correlation_is_not_claimed_to_reproduce():
    """The one phase-8 quantity the product has no counterpart for. A submitted
    file carries trades, not a signal column, so |r| is absent by design and the
    comparison must not quietly include it."""
    frame = panel()
    found = one_form(frame, False, SIGNAL, OUTCOME, FOLLOW, CLAIMS, COST_BPS, WINDOW)
    assert "r" not in found["pairs"]
    assert not any("two-way" in name for name in found["pairs"])
    # and the research path really does measure it, so its absence is a choice
    theirs = score(frame, "", CLAIMS, COST_BPS, SIGNAL, OUTCOME, FOLLOW)
    assert theirs["r"] is not None and np.isfinite(theirs["t_two_way"])
