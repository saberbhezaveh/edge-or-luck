"""Append non-executing Entry & Risk Engine decisions to a CSV audit log."""

import csv
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.entry_risk import analyze_symbol
from core.config import CONFIG, project_path

log = logging.getLogger("analysis.signal_logger")


DEFAULT_LOG_PATH = project_path(CONFIG["logging"]["signal_log"])

FIELDNAMES = (
    "logged_at_utc",
    "symbol",
    "action",
    "candidate_direction",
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


def log_signal(symbol, plan, log_path=DEFAULT_LOG_PATH):
    """Append a plan and return the CSV path; creates the log on first use."""
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not log_path.exists() or log_path.stat().st_size == 0
    with log_path.open("a", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=FIELDNAMES)
        if write_header:
            writer.writeheader()
        writer.writerow(plan_to_row(symbol, plan))
    log.debug("Logged %s decision %s to %s", symbol.upper(), plan["action"], log_path)
    return log_path


def main():
    symbol = CONFIG["general"]["default_symbol"]
    plan = analyze_symbol(symbol)
    log_path = log_signal(symbol, plan)
    log.info(f"Signal logged: {log_path}")
    log.info(f"Decision     : {plan['action']}")
    log.info(f"MTF Score    : {plan['mtf']['MTF_Alignment_Score']:+.2f}/100")
    log.info(f"Confidence   : {plan['mtf']['confidence']} ({plan['mtf']['confidence_score']:.2f}/100)")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "signal_logger")
