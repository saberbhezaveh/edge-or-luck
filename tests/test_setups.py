"""A trade has a name, and the name decides where the entry and the stop belong."""
import pytest

import analysis.entry_risk as entry_risk
from core.config import CONFIG
from db import journal
from db.database import connect, migrate
from strategies.setups import (BREAKOUT, PULLBACK, RANGE, REVERSAL, SETUPS, SetupError,
                               classify, levels)

STRATEGIES = CONFIG["strategies"]
ENTRY = CONFIG["entry"]


def result(close=100.0, atr=1.0, support=96.0, resistance=104.0, swing_low=98.0, swing_high=102.0,
           breakout=False, breakdown=False, choch_up=False, choch_down=False,
           near_support=False, near_resistance=False, broke_up=False, broke_down=False,
           trending=True):
    return {
        "trend": {"close": close},
        "volatility": {"ATR14": atr},
        "momentum": {"ADX_trending": trending},
        "price_action": {"Breakout": breakout, "Breakdown": breakdown},
        "vwap_support": {"Support_20": support, "Resistance_20": resistance,
                         "near_support20": near_support, "near_resistance20": near_resistance,
                         "break_above_resistance20": broke_up, "break_below_support20": broke_down},
        "market_structure": {"Bullish_CHoCH": choch_up, "Bearish_CHoCH": choch_down,
                             "Last_Swing_Low": swing_low, "Last_Swing_High": swing_high},
    }


def alignment(htf="BULLISH", execution="BULLISH", pullback="LOW"):
    return {"HTF_Bias": htf, "Execution_Bias": execution, "pullback_risk": pullback}


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


# ---------------------------------------------------------------- naming the trade

def test_a_break_of_the_range_is_a_breakout():
    setup, why = classify(result(breakout=True), alignment(), "LONG")
    assert setup == BREAKOUT and "broke its 20-bar range" in why


def test_a_pause_against_a_higher_timeframe_trend_is_a_pullback():
    setup, why = classify(result(), alignment(htf="BULLISH", execution="BEARISH"), "LONG")
    assert setup == PULLBACK and "higher timeframes are BULLISH" in why


def test_sitting_on_the_level_it_fell_back_to_is_also_a_pullback():
    assert classify(result(near_support=True), alignment(), "LONG")[0] == PULLBACK


def test_a_change_of_character_is_a_reversal():
    setup, why = classify(result(choch_up=True), alignment(), "LONG")
    assert setup == REVERSAL and "changed character" in why


def test_trading_against_the_higher_timeframes_is_a_reversal_whatever_else_is_true():
    assert classify(result(breakout=True), alignment(htf="BEARISH"), "LONG")[0] == REVERSAL


def test_a_change_of_character_outranks_a_break():
    """The more specific claim wins, so the order of the rules matters."""
    assert classify(result(breakout=True, choch_up=True), alignment(), "LONG")[0] == REVERSAL


def test_a_break_the_fast_timeframes_are_fighting_is_not_a_breakout():
    setup, _ = classify(result(breakout=True), alignment(htf="BULLISH", execution="BEARISH"), "LONG")
    assert setup == PULLBACK


def test_nothing_trending_and_no_higher_timeframe_bias_is_a_range():
    setup, why = classify(result(trending=False), alignment(htf="NEUTRAL", execution="NEUTRAL"), "LONG")
    assert setup == RANGE and "this is a range" in why


def test_a_trade_that_fits_none_of_them_is_left_unnamed():
    setup, why = classify(result(), alignment(htf="NEUTRAL", execution="NEUTRAL"), "LONG")
    assert setup is None and "No setup fits" in why


@pytest.mark.parametrize("direction", [None, "NONE", "WAIT"])
def test_without_a_direction_there_is_nothing_to_name(direction):
    assert classify(result(), alignment(), direction) == (
        None, "There is no candidate direction, so there is no setup to name.")


def test_without_an_analysed_timeframe_there_is_nothing_to_name():
    assert classify(None, alignment(), "LONG")[0] is None


def test_a_short_is_named_by_the_mirror_image():
    assert classify(result(breakdown=True), alignment(htf="BEARISH", execution="BEARISH"), "SHORT")[0] == BREAKOUT
    assert classify(result(choch_down=True), alignment(htf="BEARISH"), "SHORT")[0] == REVERSAL
    assert classify(result(near_resistance=True), alignment(htf="BEARISH", execution="BEARISH"),
                    "SHORT")[0] == PULLBACK


# ---------------------------------------------------------------- the geometry

def test_an_unnamed_trade_is_planned_exactly_as_it_was_before():
    """The old single rule was a breakout plan; it is kept for a trade with no name."""
    assert levels(result(), "LONG", None) == {**levels(result(), "LONG", BREAKOUT), "setup": None}


def test_a_breakout_enters_on_the_break_and_stops_under_the_base():
    plan = levels(result(close=100.0, resistance=104.0, support=96.0), "LONG", BREAKOUT)
    assert plan["entry"] == 104.0                                   # the level it broke, not the close
    assert plan["stop_loss"] == 96.0                                # the base it broke from


def test_a_pullback_does_not_chase_the_break():
    close = 100.0
    pull = levels(result(close=close), "LONG", PULLBACK)
    break_ = levels(result(close=close), "LONG", BREAKOUT)
    assert pull["entry"] == close and break_["entry"] > close


def test_a_pullback_stops_under_the_swing_that_would_deny_the_trend():
    assert levels(result(close=100.0, swing_low=98.5), "LONG", PULLBACK)["stop_loss"] == 98.5


def test_a_reversal_is_given_a_wider_stop_than_a_pullback():
    """Counter-trend is noisier, so the stop for a trend trade is the wrong distance."""
    multiple = STRATEGIES["stop_atr_multiple"]
    assert multiple[REVERSAL] > multiple[PULLBACK]
    far = levels(result(close=100.0, atr=4.0, swing_low=None), "LONG", REVERSAL)
    near = levels(result(close=100.0, atr=4.0, swing_low=None), "LONG", PULLBACK)
    assert far["risk_per_share"] > near["risk_per_share"]


def test_a_range_takes_the_other_edge_as_its_target():
    plan = levels(result(close=100.0, support=96.0, resistance=104.0), "LONG", RANGE)
    assert plan["target_2"] == 104.0                                # the far edge, not 2R
    assert plan["target_1"] == pytest.approx(100.0 + 4.0 * STRATEGIES["range_target_1_share"])


def test_a_range_stops_just_outside_the_edge_not_on_it():
    atr, support = 1.0, 96.0
    plan = levels(result(close=100.0, atr=atr, support=support, swing_low=None), "LONG", RANGE)
    assert plan["stop_loss"] == pytest.approx(support - STRATEGIES["range_stop_buffer_atr"] * atr)


def test_the_reported_reward_to_risk_is_the_real_one_not_the_one_that_was_asked_for():
    plan = levels(result(close=100.0, support=99.0, resistance=101.0, swing_low=None), "LONG", RANGE)
    assert plan["reward_risk_target_2"] == pytest.approx(
        (plan["target_2"] - plan["entry"]) / plan["risk_per_share"], abs=0.01)
    assert plan["reward_risk_target_2"] != ENTRY["target_2_r"]


@pytest.mark.parametrize("setup", [*SETUPS, None])
@pytest.mark.parametrize("direction", ["LONG", "SHORT"])
def test_every_setup_produces_a_usable_plan_in_both_directions(setup, direction):
    plan = levels(result(), direction, setup)
    assert plan["risk_per_share"] > 0
    if direction == "LONG":
        assert plan["stop_loss"] < plan["entry"] < plan["target_1"] <= plan["target_2"]
    else:
        assert plan["stop_loss"] > plan["entry"] > plan["target_1"] >= plan["target_2"]


def test_a_setup_nobody_defined_is_refused():
    with pytest.raises(SetupError, match="unknown setup"):
        levels(result(), "LONG", "scalp")


def test_without_a_price_or_an_atr_there_is_no_plan():
    assert levels(result(close=0.0), "LONG", BREAKOUT) is None
    assert levels(result(atr=0.0), "LONG", BREAKOUT) is None


# ---------------------------------------------------------------- the record

def test_the_plan_carries_its_setup_and_says_why(daily_bars, hourly_bars, five_min_bars):
    from analysis.mtf_technical import analyze_timeframes

    results = analyze_timeframes({"1D": daily_bars, "1H": hourly_bars, "5Min": five_min_bars},
                                 ["1D", "1H", "5Min"])
    plan = entry_risk.build_entry_risk_plan(results)
    assert "setup" in plan and plan["setup"] in (*SETUPS, None)
    assert any("setup" in reason or "range" in reason or "pullback" in reason.lower()
               for reason in plan["reasons"])


def test_the_setup_is_written_with_the_decision(db):
    run = journal.start_run(db, "test", started_at=journal.now())
    plan = {"action": "WAIT", "candidate_direction": "LONG", "setup": PULLBACK, "reasons": [],
            "mtf": {}, "last_close": 100.0}
    decision_id, _ = journal.record_plan(db, run, "AAPL", plan)
    assert db.execute("SELECT setup FROM decisions WHERE id = ?",
                      (decision_id,)).fetchone()["setup"] == PULLBACK


def test_the_record_refuses_a_setup_nobody_defined(db):
    import sqlite3

    run = journal.start_run(db, "test", started_at=journal.now())
    with pytest.raises(sqlite3.IntegrityError, match="unknown setup"):
        db.execute("INSERT INTO decisions (run_id, symbol, decided_at, action, setup)"
                   " VALUES (?, ?, ?, ?, ?)",
                   (run, "AAPL", journal.utc(journal.now()), "WAIT", "scalp"))


def test_a_decision_may_still_have_no_setup(db):
    run = journal.start_run(db, "test", started_at=journal.now())
    db.execute("INSERT INTO decisions (run_id, symbol, decided_at, action, setup) VALUES (?, ?, ?, ?, ?)",
               (run, "AAPL", journal.utc(journal.now()), "WAIT", None))


def test_the_record_can_be_asked_how_each_kind_of_setup_did(db):
    """The whole point of naming a trade: later, ask which names worked."""
    import pandas as pd

    run = journal.start_run(db, "test", started_at=journal.now())
    at = pd.Timestamp("2026-07-28 14:00", tz="UTC")

    def record(setup, taken, exit_reason, r_multiple):
        decision = db.execute(
            "INSERT INTO decisions (run_id, symbol, decided_at, action, setup) VALUES (?, ?, ?, ?, ?)",
            (run, "AAPL", journal.utc(at), "LONG" if taken else "WAIT", setup)).lastrowid
        prediction = db.execute(
            "INSERT INTO predictions (decision_id, created_at, direction, hypothetical, reference,"
            " target, stop, horizon_until, rationale) VALUES (?, ?, 'LONG', ?, 100.0, 104.0, 98.0, ?, 'x')",
            (decision, journal.utc(at), 0 if taken else 1,
             journal.utc(at + pd.Timedelta(hours=2)))).lastrowid
        db.execute("INSERT INTO outcomes (prediction_id, resolved_at, exit_reason, r_multiple)"
                   " VALUES (?, ?, ?, ?)",
                   (prediction, journal.utc(at + pd.Timedelta(hours=1)), exit_reason, r_multiple))

    record(PULLBACK, True, "target", 2.0)
    record(PULLBACK, True, "stop", -1.0)
    record(BREAKOUT, True, "no_fill", None)
    record(BREAKOUT, False, "stop", -1.0)          # a trade that was not taken, kept apart

    rows = {(row["setup"], row["hypothetical"]): row
            for row in db.execute("SELECT * FROM setup_performance")}
    assert rows[(PULLBACK, 0)]["decisions"] == 2
    assert rows[(PULLBACK, 0)]["hit_target"] == 1 and rows[(PULLBACK, 0)]["hit_stop"] == 1
    assert rows[(PULLBACK, 0)]["total_r"] == 1.0
    assert rows[(BREAKOUT, 0)]["never_filled"] == 1
    assert rows[(BREAKOUT, 1)]["decisions"] == 1   # the hypothetical is its own row
