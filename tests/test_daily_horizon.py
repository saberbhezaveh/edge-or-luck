"""The daily holding horizon: one code path, the right cost, and a real horizon.

The test that matters most here is `test_a_wide_stop_reaches_the_horizon_and_a
_narrow_one_does_not`. The first version of this feature "worked" -- it produced
rows, the columns were right, the costs were charged -- and the median holding
was ONE session out of twenty, because the stop was still 0.2% away and a daily
bar's range swallows it. A horizon that does not bind is not a horizon, and
nothing in the output said so. These tests pin both halves: that the geometry
has to travel with the horizon, and what happens when it does not.
"""
import numpy as np
import pandas as pd
import pytest

from analysis import costs
from analysis.backtest_sweep import (DAILY, INTRADAY, RESOLUTIONS, decision_moment,
                                     resolution_dir)
from analysis.backtester import measured_cost, simulate_trade
from analysis.entry_risk import max_stop_pct, stop_rule_violations
from analysis.sweep_report import mirror, reads_as_beta


def daily_bars(closes, span=0.01):
    """A daily frame whose bars reach `span` either side of the close."""
    index = pd.date_range("2024-01-02 05:00", periods=len(closes), freq="B", tz="UTC")
    close = np.asarray(closes, float)
    return pd.DataFrame({"open": close, "high": close * (1 + span), "low": close * (1 - span),
                         "close": close, "volume": 1e6, "vwap": close,
                         "trade_count": 100.0}, index=index)


FREE = lambda *a, **k: 0.0          # noqa: E731 -- a test about holding is not about cost


# --- the horizon has to bind, and the geometry is what makes it bind ----------

def test_a_wide_stop_reaches_the_horizon_and_a_narrow_one_does_not():
    """The finding of phase 8 task 2, pinned so it cannot regress silently."""
    bars = daily_bars([100.0] * 25)
    plan_wide = {"entry": 100.0, "stop_loss": 91.0, "target_2": 118.0, "risk_per_share": 9.0}
    plan_tight = {"entry": 100.0, "stop_loss": 99.8, "target_2": 100.4, "risk_per_share": 0.2}
    wide = simulate_trade(bars, 0, "LONG", plan_wide, 20, cost=FREE)
    tight = simulate_trade(bars, 0, "LONG", plan_tight, 20, cost=FREE)
    assert wide["outcome"] == "TIME_EXIT" and wide["bars_held"] == 20
    assert tight["bars_held"] == 1, "an intraday-sized stop resolves inside the first daily bar"
    assert tight["outcome"] in ("STOP", "TARGET_2")


def test_the_holding_limit_is_counted_in_the_bars_it_is_given():
    bars = daily_bars([100.0] * 25)
    plan = {"entry": 100.0, "stop_loss": 91.0, "target_2": 118.0, "risk_per_share": 9.0}
    assert simulate_trade(bars, 0, "LONG", plan, 5, cost=FREE)["bars_held"] == 5
    assert simulate_trade(bars, 0, "LONG", plan, 20, cost=FREE)["bars_held"] == 20


# --- when the decision is taken ----------------------------------------------

def test_a_daily_decision_is_taken_at_the_session_close():
    bars = daily_bars([100.0] * 3)
    moment = decision_moment(bars.index, 0, DAILY)
    assert moment.tz_convert("America/New_York").strftime("%H:%M") == "16:00"
    assert moment.date() == bars.index[0].date()


def test_an_intraday_decision_keeps_its_one_bar_of_slack():
    """Pinned, not endorsed: the intraday sweep decides at the signal bar's OWN
    stamp, so its history ends one bar earlier than the bar it is attributed to.
    Every number in phases 7 and 8 was produced that way. It is conservative, and
    changing it re-dates all of them, so it is a task of its own."""
    index = pd.date_range("2024-01-02 14:30", periods=5, freq="5min", tz="UTC")
    assert decision_moment(index, 2, INTRADAY) == index[2]


# --- the horizons must not be mixed ------------------------------------------

def test_each_horizon_writes_somewhere_of_its_own():
    assert resolution_dir(INTRADAY) != resolution_dir(DAILY)
    assert len({rules["folder"] for rules in RESOLUTIONS.values()}) == len(RESOLUTIONS)


def test_a_folder_holding_two_horizons_is_refused(tmp_path):
    from analysis.sweep_report import load
    shared = {"symbol": "AAPL", "outcome": "TIME_EXIT", "signal_entry": 100.0,
              "stop_loss": 99.0, "gross_pnl_per_share": 1.0,
              "estimated_costs_per_share": 0.01,
              "entry_timestamp": pd.Timestamp("2024-01-02 15:00", tz="UTC")}
    pd.DataFrame([{**shared, "resolution": INTRADAY}]).to_parquet(tmp_path / "a.parquet")
    pd.DataFrame([{**shared, "resolution": DAILY}]).to_parquet(tmp_path / "b.parquet")
    with pytest.raises(ValueError, match="more than one holding horizon"):
        load(tmp_path, include_held_out=True)


def test_files_written_before_the_column_existed_read_as_intraday(tmp_path):
    from analysis.sweep_report import load
    pd.DataFrame([{"symbol": "AAPL", "outcome": "STOP", "signal_entry": 100.0,
                   "stop_loss": 99.0, "gross_pnl_per_share": -1.0,
                   "estimated_costs_per_share": 0.01,
                   "entry_timestamp": pd.Timestamp("2024-01-02 15:00", tz="UTC")}]
                 ).to_parquet(tmp_path / "old.parquet")
    frame = load(tmp_path, include_held_out=True)
    assert list(frame["resolution"].unique()) == [INTRADAY]


# --- the cost of a leg that no stamp can place -------------------------------

def test_a_daily_stamp_is_not_read_as_an_early_session_trade():
    """A daily bar is stamped at midnight Eastern, and "00:00" < "10:00". The
    first version of this priced every daily leg at the 1.78x early multiple."""
    midnight = pd.Timestamp("2024-01-02 05:00", tz="UTC")       # 00:00 New York
    assert costs.opening_bucket(midnight) == costs.REST
    assert costs.opening_bucket(pd.Timestamp("2024-01-02 14:30", tz="UTC")) == costs.FIRST
    assert costs.opening_bucket(pd.Timestamp("2024-01-02 14:45", tz="UTC")) == costs.EARLY
    assert costs.opening_bucket(pd.Timestamp("2024-01-02 16:00", tz="UTC")) == costs.REST


def test_an_explicit_bucket_overrides_the_stamp():
    midnight = pd.Timestamp("2024-01-02 05:00", tz="UTC")
    plain = costs.measured_spread("SPY", 500.0, midnight)
    opening = costs.measured_spread("SPY", 500.0, midnight, bucket=costs.FIRST)
    assert opening > plain
    table = costs.measured_table()
    assert opening / plain == pytest.approx(table["opening"][costs.FIRST]["multiple"], rel=1e-9)


def test_an_unknown_bucket_raises_rather_than_costing_nothing():
    with pytest.raises(ValueError, match="unknown session bucket"):
        costs.measured_spread("SPY", 500.0, bucket="lunchtime")


def test_the_daily_round_trip_pays_the_opening_on_its_entry_leg():
    """A decision at one session's close fills at the next session's OPEN."""
    rules = RESOLUTIONS[DAILY]
    daily = measured_cost("COST", rules["entry_bucket"], rules["exit_bucket"])
    plain = measured_cost("COST", costs.REST, costs.REST)
    stamp = pd.Timestamp("2024-01-02 05:00", tz="UTC")
    arguments = (900.0, 940.0, "LONG", "TIME_EXIT", stamp, stamp, 900.0)
    assert daily(*arguments) > plain(*arguments)


def test_the_tick_floor_can_hide_the_opening_multiple_entirely():
    """Worth a test of its own because it bounds the finding: the multiple only
    bites where the measured RATE clears the penny. SPY quotes 0.22bps, so at
    $100 both the plain and the opening spread are one tick and the daily entry
    leg costs exactly what an intraday one does. It bites on the wide names and
    the expensive ones -- COST and LIN quote 6.35bps -- and on SPY only above
    about $450."""
    stamp = pd.Timestamp("2024-01-02 05:00", tz="UTC")
    cheap = costs.measured_spread("SPY", 100.0, stamp, bucket=costs.FIRST)
    assert cheap == pytest.approx(costs.measured_spread("SPY", 100.0, stamp, bucket=costs.REST))
    assert cheap == pytest.approx(costs.tick_floor(100.0))
    wide = costs.measured_spread("COST", 100.0, stamp, bucket=costs.FIRST)
    assert wide > costs.measured_spread("COST", 100.0, stamp, bucket=costs.REST)


# --- the percentage cap is not horizon-neutral -------------------------------

def test_the_stop_cap_is_measured_per_level_timeframe():
    assert max_stop_pct(INTRADAY) == pytest.approx(3.0)
    assert max_stop_pct(DAILY) > max_stop_pct(INTRADAY)
    assert max_stop_pct() == max_stop_pct(INTRADAY), "the default is what live trades on"


def test_a_timeframe_with_no_measurement_raises_rather_than_borrowing_one():
    with pytest.raises(KeyError, match="do not borrow it"):
        max_stop_pct("15Min")


def test_a_nine_percent_stop_passes_on_daily_levels_and_fails_on_intraday_ones():
    levels = {"entry": 100.0, "risk_per_share": 9.0, "reward_risk_target_2": 2.0}
    codes = lambda tf: {code for code, _ in stop_rule_violations(levels, atr=1.5, level_timeframe=tf)}
    assert "stop_too_wide_pct" in codes(INTRADAY)
    assert "stop_too_wide_pct" not in codes(DAILY)


def test_a_stop_past_the_daily_cap_still_fails():
    levels = {"entry": 100.0, "risk_per_share": 35.0, "reward_risk_target_2": 2.0}
    codes = {code for code, _ in stop_rule_violations(levels, atr=10.0, level_timeframe=DAILY)}
    assert "stop_too_wide_pct" in codes


def test_the_atr_cap_needs_no_split_because_it_is_already_relative():
    """8 ATR is 8 ATR on any timeframe; that is the point of expressing it so."""
    wide = {"entry": 100.0, "risk_per_share": 9.0, "reward_risk_target_2": 2.0}
    codes = {code for code, _ in stop_rule_violations(wide, atr=1.0, level_timeframe=DAILY)}
    assert "stop_too_wide_atr" in codes, "9 ATR is past the 8-ATR cap whatever the horizon"


# --- the mirror ---------------------------------------------------------------

def side_frame(long_mean, short_mean, rows=40):
    data = []
    for side, mean in (("LONG", long_mean), ("SHORT", short_mean)):
        for i in range(rows):
            data.append({"direction": side, "level": "x", "gross_r": mean + (0.001 if i % 2 else -0.001),
                         "symbol": f"S{i % 5}", "date": pd.Timestamp("2024-01-02").date()})
    return pd.DataFrame(data)


def test_the_mirror_flags_opposite_signs_as_beta():
    pair = mirror(side_frame(+0.3, -0.2), "level", "x")
    assert reads_as_beta(pair) is True
    assert pair["LONG"]["mean"] > 0 > pair["SHORT"]["mean"]


def test_the_mirror_passes_an_effect_that_works_on_both_sides():
    assert reads_as_beta(mirror(side_frame(+0.3, +0.2), "level", "x")) is False


def test_a_side_too_thin_to_read_says_so_rather_than_guessing():
    frame = side_frame(+0.3, -0.2)
    frame = frame[(frame["direction"] == "LONG") | (frame.index < 1)]
    pair = mirror(frame, "level", "x")
    assert pair["SHORT"] is None
    assert reads_as_beta(pair) is None


def test_the_mirror_reads_the_whole_book_when_no_level_is_named():
    pair = mirror(side_frame(+0.3, -0.2), None, None)
    assert pair["LONG"]["n"] == 40 and pair["SHORT"]["n"] == 40


# --- one code path ------------------------------------------------------------

def test_an_unknown_resolution_is_refused():
    from analysis.backtest_sweep import sweep_symbol
    with pytest.raises(ValueError, match="unknown resolution"):
        sweep_symbol("AAPL", resolution="1W")


def test_the_level_timeframe_travels_through_decide_rather_than_around_it():
    """`decide` takes it; nothing re-implements the plan to get a daily stop."""
    import inspect
    from core.decide import decide
    from analysis.entry_risk import build_entry_risk_plan
    assert "level_timeframe" in inspect.signature(decide).parameters
    assert "level_timeframe" in inspect.signature(build_entry_risk_plan).parameters


# --- a comparison needs two things to compare ---------------------------------

def test_a_single_level_table_is_not_a_comparison():
    """It charged the family a trial for a restatement of the baseline: the daily
    sweep's `hour` cut holds one level, because every daily bar is stamped at its
    session date, and counting it raised the bar for every other look."""
    from analysis.sweep_report import counted
    one = pd.DataFrame({"gross_r": [0.1]}, index=["only"])
    two = pd.DataFrame({"gross_r": [0.1, -0.1]}, index=["a", "b"])
    assert counted([one])["comparisons"] == 0
    assert counted([two])["comparisons"] == 2
    assert counted([one, two, None])["comparisons"] == 2


def test_time_of_day_is_not_asked_at_a_daily_horizon(caplog):
    """Pinned because the degenerate cut was invisible: it printed a number."""
    import logging as _logging

    from analysis.sweep_report import report
    rows = []
    for i in range(80):
        rows.append({
            "symbol": f"S{i % 4}", "resolution": DAILY, "filled": True,
            "direction": "LONG" if i % 2 else "SHORT", "setup": "breakout",
            "confidence": "HIGH", "outcome": "TIME_EXIT", "bars_held": 20,
            "mtf_score": 40.0 + i % 7, "risk_pct": 9.0, "gross_r": 0.01 * (-1) ** i,
            "r_multiple": 0.01 * (-1) ** i, "cost_r": 0.003,
            "hour": 0, "date": pd.Timestamp("2024-01-02").date() + pd.Timedelta(days=i),
            "entry_timestamp": pd.Timestamp("2024-01-02 05:00", tz="UTC") + pd.Timedelta(days=i),
        })
    frame = pd.DataFrame(rows)
    with caplog.at_level(_logging.INFO, logger="analysis.sweep_report"):
        report(frame)
    assert "Time of day is not asked at a 1D horizon" in caplog.text
    assert "time of day, ET" not in caplog.text
