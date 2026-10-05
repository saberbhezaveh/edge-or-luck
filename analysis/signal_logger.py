"""Record Entry & Risk decisions in the trading database, and mirror them to a CSV.

The database is the record: every decision, with the prediction that goes with
it and the exact code and config behind it. The CSV stays as a report to read
and to hand around.
"""

import csv
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.intraday_regime import analyze_intraday_regime
from core.decide import for_symbol
from brains.technical import signal_from_plan
from core.config import CONFIG, project_path
from db.database import open_database
from analysis.risk_engine import refused_plan
from db.journal import (record_intraday_regime, record_plan, record_signal, record_vetoes,
                        recording)

log = logging.getLogger("analysis.signal_logger")


DEFAULT_LOG_PATH = project_path(CONFIG["logging"]["signal_log"])

FIELDNAMES = (
    "logged_at_utc",
    "symbol",
    "action",
    "candidate_direction",
    "setup",
    "mtf_alignment_score",
    "alignment",
    "htf_bias",
    "intermediate_bias",
    "execution_bias",
    "confidence",
    "confidence_score",
    "conflict_level",
    "pullback_risk",
    "reversal_risk",
    "execution_confirmation_count",
    "execution_confirmations",
    "reasons",
    "entry",
    "stop_loss",
    "target_1",
    "target_2",
    "risk_per_share",
    "reward_risk_target_2",
)


def _risk_value(plan, name):
    risk_plan = plan["risk_plan"]
    return "" if risk_plan is None else risk_plan[name]


def plan_to_row(symbol, plan, logged_at=None):
    """Convert one Entry & Risk Engine plan to a stable CSV record."""
    mtf = plan["mtf"]
    logged_at = logged_at or datetime.now(timezone.utc)
    return {
        "logged_at_utc": logged_at.isoformat(),
        "symbol": symbol.upper(),
        "action": plan["action"],
        "candidate_direction": plan["candidate_direction"],
        "setup": plan.get("setup") or "",
        "mtf_alignment_score": mtf["MTF_Alignment_Score"],
        "alignment": mtf["alignment"],
        "htf_bias": mtf["HTF_Bias"],
        "intermediate_bias": mtf["Intermediate_Bias"],
        "execution_bias": mtf["Execution_Bias"],
        "confidence": mtf["confidence"],
        "confidence_score": mtf["confidence_score"],
        "conflict_level": mtf["conflict_level"],
        "pullback_risk": mtf["pullback_risk"],
        "reversal_risk": mtf["reversal_risk"],
        "execution_confirmation_count": plan["confirmation_count"],
        "execution_confirmations": json.dumps(plan["execution_confirmations"], sort_keys=True),
        "reasons": " | ".join(plan["reasons"]),
        "entry": _risk_value(plan, "entry"),
        "stop_loss": _risk_value(plan, "stop_loss"),
        "target_1": _risk_value(plan, "target_1"),
        "target_2": _risk_value(plan, "target_2"),
        "risk_per_share": _risk_value(plan, "risk_per_share"),
        "reward_risk_target_2": _risk_value(plan, "reward_risk_target_2"),
    }


def log_signal(symbol, plan, log_path=None):
    """Append a plan and return the CSV path; creates the log on first use."""
    log_path = Path(log_path or DEFAULT_LOG_PATH)             # read when called, not at import
    log_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not log_path.exists() or log_path.stat().st_size == 0
    with log_path.open("a", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=FIELDNAMES)
        if write_header:
            writer.writeheader()
        writer.writerow(plan_to_row(symbol, plan))
    log.debug("Logged %s decision %s to %s", symbol.upper(), plan["action"], log_path)
    return log_path


def record_and_log(connection, run_id, symbol, plan, log_path=None, regime_id=None):
    """Write one plan to the record, then mirror it to the CSV report.

    The technical brain's own signal is stored beside the decision it fed, so
    the record keeps what each brain said, not only what was decided.
    """
    decision_id, prediction_id = record_plan(connection, run_id, symbol, plan, regime_id=regime_id)
    record_signal(connection, run_id, signal_from_plan(symbol, plan), decision_id=decision_id)
    csv_path = log_signal(symbol, plan, log_path)
    log.debug("Recorded %s as decision %s (prediction %s)", symbol.upper(), decision_id, prediction_id)
    return decision_id, prediction_id, csv_path


def risk_decision(symbol, plan):
    """The risk gate's verdict on this plan, or None when it could not be run.

    A broker that cannot be reached loses the VERDICT, not the decision: the
    plan is evidence we already have, and discarding it to punish a failure of
    observation would be the wrong trade. But then the plan is recorded as the
    entry engine saw it, which may overstate what was taken -- so it is said
    out loud rather than left to be discovered in the record.
    """
    from analysis.risk_engine import decide, gather_inputs

    try:
        decision = decide(plan, gather_inputs(symbol))
    except Exception as error:                          # noqa: BLE001
        log.warning(f"the risk gate could not be run ({error}); this plan is recorded as the "
                    "entry engine saw it, with no vetoes and no risk verdict")
        return None
    for veto in decision.get("vetoes") or ():
        log.info(f"Risk veto    : [{veto.rule}] {veto.text}")
    return decision


def main():
    symbol = CONFIG["general"]["default_symbol"]
    plan = for_symbol(symbol)
    if plan is None:
        # Nothing is recorded. A decision that could not be made is not a WAIT:
        # a WAIT is a judgement and this is the absence of one, and writing it
        # as a WAIT would put a judgement nobody made into the trading record.
        log.error(f"{symbol.upper()}: no decision to record -- a timeframe had no "
                  f"complete bar (see the warning above).")
        return
    connection = open_database()
    with recording(connection, "scan", notes=f"signal_logger {symbol.upper()}") as run_id:
        # What kind of day it is, from the proxy alone: a single-symbol scan
        # should not have to fetch a whole universe to know that.
        day = analyze_intraday_regime()
        regime_id = record_intraday_regime(connection, run_id, day)
        # The gate runs BEFORE the record, so a refused plan is written down as
        # what it was -- a trade not taken -- rather than as a trade.
        decision = risk_decision(symbol, plan)
        plan = refused_plan(plan, decision) if decision else plan
        decision_id, prediction_id, log_path = record_and_log(connection, run_id, symbol, plan,
                                                              regime_id=regime_id)
        # Vetoes point at the decision, so they are recorded after it:
        # risk_vetoes.decision_id is NOT NULL and a refusal with nothing to
        # point at cannot be judged by an outcome later.
        vetoes = record_vetoes(connection, decision_id, decision or {})
    log.info(f"Decision     : #{decision_id}" + (f" with prediction #{prediction_id}" if prediction_id else ""))
    log.info(f"Signal logged: {log_path}")
    log.info(f"Vetoes stored: {len(vetoes)}")
    log.info(f"Decision     : {plan['action']}")
    log.info(f"MTF Score    : {plan['mtf']['MTF_Alignment_Score']:+.2f}/100")
    log.info(f"Confidence   : {plan['mtf']['confidence']} ({plan['mtf']['confidence_score']:.2f}/100)")
    log.info(f"Day type     : {day['day_type']} ({day['day_reason']})")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "signal_logger")
