"""Every refusal, under a name a report can group by.

`risk_vetoes` existed from the first migration and was never written to. The
engine can refuse a trade for seventeen reasons and none were recorded, so
"How often and why did Risk stop the AI" had no answer -- and without it there is no
way to tell which of these rules earn their keep from which are decoration.
"""
import sqlite3

import pytest

from analysis.risk_engine import RULES, Veto, evaluate_trade
from db.database import connect, migrate
from db.journal import record_vetoes
from db.reports import never_fired, veto_summary

PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
WAIT = {"action": "WAIT", "risk_plan": None}
ACCOUNT = {"equity": 100_000, "last_equity": 100_000, "equity_change": 0.0, "realized_pnl": 0.0}


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


def a_decision(db, symbol="AAPL"):
    run = db.execute("INSERT INTO runs (kind) VALUES ('test')").lastrowid
    return db.execute("INSERT INTO decisions (run_id, symbol, action, decided_at) "
                      "VALUES (?, ?, 'WAIT', '2026-09-26T13:00:00.000Z')", (run, symbol)).lastrowid


# --- a rule code, not a sentence ---------------------------------------------

def test_a_refusal_carries_a_rule_as_well_as_a_sentence():
    """The sentence is for a person and may be reworded; the rule is for the
    report and may not. Keeping them apart is why the report can be grouped."""
    decision = evaluate_trade(WAIT, "AAPL", ACCOUNT, day_type="TREND_UP")
    assert [veto.rule for veto in decision["vetoes"]] == ["no_qualified_plan"]
    assert decision["reasons"][0] == decision["vetoes"][0].text


def test_an_approved_trade_has_no_vetoes():
    decision = evaluate_trade(PLAN, "AAPL", ACCOUNT, day_type="TREND_UP")
    assert decision["approved"] and decision["vetoes"] == []


def test_every_rule_the_engine_uses_is_in_the_vocabulary():
    import re
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "analysis" / "risk_engine.py").read_text()
    used = set(re.findall(r'Veto\(\s*"([a-z_]+)"', source))
    assert used <= set(RULES), f"these rules are not in RULES: {sorted(used - set(RULES))}"
    assert used, "expected the engine to raise vetoes"


def test_an_invented_rule_is_refused_before_it_reaches_the_table():
    with pytest.raises(ValueError, match="unknown veto rule"):
        Veto("made_up", "nope").row(1)


def test_the_table_refuses_an_unknown_rule_too(db):
    """Belt and braces: the vocabulary is enforced where the data lands, so a
    report cannot be split across three spellings of one rule."""
    decision_id = a_decision(db)
    with pytest.raises(sqlite3.IntegrityError, match="unknown rule"):
        db.execute("INSERT INTO risk_vetoes (decision_id, rule) VALUES (?, 'typo_rule')",
                   (decision_id,))


# --- recording ----------------------------------------------------------------

def test_the_vetoes_of_a_decision_are_recorded_against_it(db):
    decision_id = a_decision(db)
    decision = evaluate_trade(WAIT, "AAPL", ACCOUNT, day_type="TREND_UP")
    assert record_vetoes(db, decision_id, decision)
    row = db.execute("SELECT decision_id, rule, detail FROM risk_vetoes").fetchone()
    assert row["decision_id"] == decision_id and row["rule"] == "no_qualified_plan"
    assert "No qualified" in row["detail"]


def test_the_numbers_a_rule_refused_on_are_kept(db):
    decision_id = a_decision(db)
    losing = {**ACCOUNT, "equity_change": -2_500.0, "realized_pnl": -300.0}
    decision = evaluate_trade(PLAN, "AAPL", losing, day_type="TREND_UP")
    record_vetoes(db, decision_id, decision)
    row = db.execute("SELECT rule, limit_value, actual_value FROM risk_vetoes").fetchone()
    assert row["rule"] == "max_daily_loss"
    assert row["limit_value"] == 2_000.0 and row["actual_value"] == 2_500.0


def test_an_approved_decision_records_nothing(db):
    decision_id = a_decision(db)
    decision = evaluate_trade(PLAN, "AAPL", ACCOUNT, day_type="TREND_UP")
    assert record_vetoes(db, decision_id, decision) == []
    assert db.execute("SELECT COUNT(*) FROM risk_vetoes").fetchone()[0] == 0


def test_a_veto_cannot_exist_without_a_decision(db):
    """risk_vetoes.decision_id is NOT NULL, and that is worth keeping: a
    refusal with nothing to point at cannot be judged by an outcome later."""
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO risk_vetoes (decision_id, rule) VALUES (NULL, 'max_daily_loss')")


def test_which_cap_bound_is_named_not_hidden():
    """"limits allow no shares" cannot answer which rules earn their keep."""
    held = [{"symbol": "MSFT", "side": "long", "market_value": 25_000}]
    decision = evaluate_trade(PLAN, "AAPL", ACCOUNT, positions=held, day_type="TREND_UP")
    assert decision["vetoes"][0].rule == "size_limits"
    assert decision["vetoes"][0].detail["binding"] == "sector_exposure"
    assert decision["binding_limit"] == "sector_exposure"


# --- the report ---------------------------------------------------------------

def test_the_report_groups_by_rule(db):
    for symbol in ("AAPL", "MSFT", "NVDA"):
        decision_id = a_decision(db, symbol)
        record_vetoes(db, decision_id, evaluate_trade(WAIT, symbol, ACCOUNT, day_type="TREND_UP"))
    decision_id = a_decision(db, "XOM")
    record_vetoes(db, decision_id, evaluate_trade(PLAN, "XOM", {**ACCOUNT, "equity": -1.0},
                                                  day_type="TREND_UP"))
    frame = veto_summary(db)
    counts = dict(zip(frame["rule"], frame["vetoes"]))
    assert counts == {"no_qualified_plan": 3, "equity_non_positive": 1}


def test_an_empty_record_still_answers_the_question(db):
    assert veto_summary(db).empty
    assert never_fired(db, RULES) == sorted(RULES)


def test_the_report_says_which_rules_have_never_fired(db):
    decision_id = a_decision(db)
    record_vetoes(db, decision_id, evaluate_trade(WAIT, "AAPL", ACCOUNT, day_type="TREND_UP"))
    silent = never_fired(db, RULES)
    assert "no_qualified_plan" not in silent
    assert "kill_switch" in silent and len(silent) == len(RULES) - 1
