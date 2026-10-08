"""A stop can be too far away to be worth taking -- and then there is no plan.

The complaint these rules answer: entry at the break and stop at the 20-bar
level sometimes puts the stop a very long way from the entry. The answer is to
refuse the trade at this price rather than to move the stop, because a stop
that no longer marks the point where the idea is wrong only guarantees a loss.
The levels are still kept as the trade that was not taken, so the record can
later say whether refusing was right.
"""
import pytest

import analysis.entry_risk as entry_risk
from analysis.entry_risk import build_entry_risk_plan, stop_rule_violations
from analysis.mtf_technical import analyze_timeframes
from core.config import CONFIG
from db import journal
from db.database import connect, migrate
from db.reports import not_taken, not_taken_summary

ENTRY = CONFIG["entry"]
USED = ["1D", "1H", "5Min"]
# The percentage cap is PER LEVEL TIMEFRAME since 2026-10-08: a percentage of
# price is not horizon-neutral, and the single 3.0 was a 5Min number wearing a
# general name. `LEVELS` is the timeframe live trades on, which is what these
# tests are about; `tests/test_daily_horizon.py` covers the daily one.
LEVELS = ENTRY["level_timeframe"]
CAP = ENTRY["max_stop_pct"][LEVELS]


def plan_levels(entry=100.0, risk=1.0, reward_risk=2.0):
    return {"entry": entry, "risk_per_share": risk, "reward_risk_target_2": reward_risk}


def codes(levels, atr):
    return [code for code, _ in stop_rule_violations(levels, atr)]


@pytest.fixture
def results(daily_bars, hourly_bars, five_min_bars):
    return analyze_timeframes({"1D": daily_bars, "1H": hourly_bars, "5Min": five_min_bars}, USED)


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


def relax(monkeypatch, **changes):
    """Override [entry] for one test. `max_stop_pct` is given as a plain number
    here and wrapped into the per-timeframe table, so a test that cares about
    the CAP does not have to care about the table."""
    if "max_stop_pct" in changes:
        changes["max_stop_pct"] = {**entry_risk.ENTRY["max_stop_pct"],
                                   LEVELS: changes["max_stop_pct"]}
    monkeypatch.setattr(entry_risk, "ENTRY", {**entry_risk.ENTRY, **changes})


# ---------------------------------------------------------------- the rules

def test_a_normal_plan_breaks_no_rule():
    assert codes(plan_levels(entry=100.0, risk=1.0), 0.5) == []


def test_a_stop_too_far_in_percent_is_named():
    violations = list(stop_rule_violations(plan_levels(entry=100.0, risk=5.0), 1.0))
    assert [code for code, _ in violations] == ["stop_too_wide_pct"]
    assert "5.00%" in violations[0][1] and f"{CAP:.2f}%" in violations[0][1]


def test_a_stop_too_far_in_atr_is_named():
    atr = 1.0
    risk = (ENTRY["max_stop_atr_multiple"] + 1) * atr
    assert codes(plan_levels(entry=10_000.0, risk=risk), atr) == ["stop_too_wide_atr"]


def test_both_bounds_apply_and_either_one_is_enough():
    """The tighter bound wins, whichever it happens to be."""
    wide = plan_levels(entry=100.0, risk=20.0)
    assert set(codes(wide, 1.0)) == {"stop_too_wide_pct", "stop_too_wide_atr"}


def test_a_plan_that_risks_more_than_it_can_win_is_named():
    violations = list(stop_rule_violations(plan_levels(reward_risk=0.8), 0.5))
    assert [code for code, _ in violations] == ["poor_reward_risk"]
    assert "0.80 : 1" in violations[0][1]


def test_exactly_at_the_bound_is_still_allowed():
    assert codes(plan_levels(entry=100.0, risk=CAP), 1000.0) == []
    assert codes(plan_levels(reward_risk=ENTRY["min_reward_risk"]), 0.5) == []


def test_without_an_atr_only_the_percentage_bound_can_speak():
    assert codes(plan_levels(entry=100.0, risk=1.0), None) == []
    assert codes(plan_levels(entry=100.0, risk=90.0), None) == ["stop_too_wide_pct"]


# ---------------------------------------------------------------- the criterion

def test_no_plan_is_ever_built_with_a_stop_above_the_cap(results, monkeypatch):
    """The done criterion: whatever the config says, a tradeable plan obeys it."""
    for cap in (0.1, 0.5, 1.0, 2.0, 3.0, 100.0):
        relax(monkeypatch, max_stop_pct=cap)
        plan = build_entry_risk_plan(results)
        risk_plan = plan["risk_plan"]
        if risk_plan is not None:
            stop_pct = 100 * risk_plan["risk_per_share"] / risk_plan["entry"]
            assert stop_pct <= cap, f"cap {cap}% but the plan risks {stop_pct:.2f}%"


def test_tightening_the_cap_turns_a_trade_into_a_wait(results, monkeypatch):
    relax(monkeypatch, max_stop_pct=100.0)
    taken = build_entry_risk_plan(results)
    assert taken["action"] in ("LONG", "SHORT") and taken["risk_plan"] is not None

    relax(monkeypatch, max_stop_pct=0.1)
    refused = build_entry_risk_plan(results)
    assert refused["action"] == "WAIT"
    assert "stop_too_wide_pct" in refused["blockers"]


def test_a_refused_trade_keeps_the_levels_it_would_have_used(results, monkeypatch):
    """So the labeller can say later whether refusing was right."""
    relax(monkeypatch, max_stop_pct=0.1)
    plan = build_entry_risk_plan(results)
    assert plan["risk_plan"] is None
    assert plan["hypothetical_risk_plan"] is not None
    assert plan["hypothetical_risk_plan"]["risk_per_share"] > 0
    assert plan["candidate_direction"] in ("LONG", "SHORT")


def test_the_reason_says_how_far_the_stop_actually_was(results, monkeypatch):
    relax(monkeypatch, max_stop_pct=0.1)
    plan = build_entry_risk_plan(results)
    assert any("above the 0.10% this system will take" in reason for reason in plan["reasons"])


def test_the_setup_is_still_named_on_a_refused_trade(results, monkeypatch):
    relax(monkeypatch, max_stop_pct=0.1)
    from strategies.setups import SETUPS

    assert build_entry_risk_plan(results)["setup"] in (*SETUPS, None)


# ---------------------------------------------------------------- the record

def test_the_record_can_count_how_often_the_stop_rule_blocked_a_trade(db, results, monkeypatch):
    relax(monkeypatch, max_stop_pct=0.1)
    run = journal.start_run(db, "test", started_at=journal.now())
    journal.record_plan(db, run, "AAPL", build_entry_risk_plan(results))
    summary = not_taken_summary(not_taken(db))
    counts = dict(zip(summary["blocker"], summary["not_taken"]))
    assert counts["stop_too_wide_pct"] == 1
