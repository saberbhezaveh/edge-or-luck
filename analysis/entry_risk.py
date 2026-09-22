"""Rule-based entry qualification and risk planning; this module never places orders."""

import logging
import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.mtf_alignment import TIMEFRAMES, build_mtf_alignment
from analysis.mtf_technical import analyze_timeframes, safe_float
from data.multi_timeframe import MultiTimeframeDataEngine, bar_completed_at
from core.config import CONFIG

log = logging.getLogger("analysis.entry_risk")

ENTRY = CONFIG["entry"]


def _positive(value):
    value = safe_float(value)
    return value if value > 0 else None


def _execution_confirmation(result, direction):
    """Use existing 5Min/1Min keys to qualify an entry without placing one."""
    momentum = result["momentum"]
    price_action = result["price_action"]
    vwap = result["vwap_support"]
    structure = result["market_structure"]
    trend = result["trend"]

    if direction == "LONG":
        checks = {
            "momentum": safe_float(momentum["momentum_score"]) >= ENTRY["momentum_confirmation"],
            "above_vwap": bool(vwap["above_VWAP"]),
            "structure": structure["Structure_Trend"] == "BULLISH",
            "breakout": bool(price_action["Breakout"]),
            "trend": trend["trend"] == "BULLISH",
        }
    else:
        checks = {
            "momentum": safe_float(momentum["momentum_score"]) <= -ENTRY["momentum_confirmation"],
            "below_vwap": bool(vwap["below_VWAP"]),
            "structure": structure["Structure_Trend"] == "BEARISH",
            "breakdown": bool(price_action["Breakdown"]),
            "trend": trend["trend"] == "BEARISH",
        }
    return checks, sum(checks.values())


def _levels(result, direction):
    """Derive an entry, stop and 1R/2R targets from real level and ATR keys."""
    trend = result["trend"]
    vwap = result["vwap_support"]
    volatility = result["volatility"]
    close = safe_float(trend["close"])
    atr = _positive(volatility["ATR14"])
    if close <= 0 or atr is None:
        return None

    stop_distance = ENTRY["stop_atr_multiple"] * atr
    target_1_r, target_2_r = ENTRY["target_1_r"], ENTRY["target_2_r"]
    support = _positive(vwap["Support_20"])
    resistance = _positive(vwap["Resistance_20"])
    if direction == "LONG":
        entry = max(close, resistance or close)
        stop = min(value for value in (support, entry - stop_distance) if value is not None)
        if stop >= entry:
            stop = entry - stop_distance
        risk = entry - stop
        return {
            "entry": round(entry, 2), "stop_loss": round(stop, 2),
            "target_1": round(entry + target_1_r * risk, 2), "target_2": round(entry + target_2_r * risk, 2),
            "risk_per_share": round(risk, 2), "reward_risk_target_2": float(target_2_r),
        }

    entry = min(close, support or close)
    stop = max(value for value in (resistance, entry + stop_distance) if value is not None)
    if stop <= entry:
        stop = entry + stop_distance
    risk = stop - entry
    return {
        "entry": round(entry, 2), "stop_loss": round(stop, 2),
        "target_1": round(entry - target_1_r * risk, 2), "target_2": round(entry - target_2_r * risk, 2),
        "risk_per_share": round(risk, 2), "reward_risk_target_2": float(target_2_r),
    }


def data_as_of(results):
    """When the newest bar behind these results was complete (not when it began)."""
    moments = [
        bar_completed_at(pd.DatetimeIndex([result["complete_bar_timestamp"]]), timeframe)[0]
        for timeframe, result in results.items()
        if result is not None and result.get("complete_bar_timestamp") is not None
    ]
    moments = [moment for moment in moments if not pd.isna(moment)]
    return max(moments) if moments else None


def build_entry_risk_plan(results, alignment=None):
    """Return LONG, SHORT or WAIT plus a deterministic paper-trade plan.

    A trade requires: aligned HTF direction, an MTF score of at least [entry].min_mtf_score in that
    direction, no high conflict/reversal risk, moderate-or-better confidence,
    and at least three execution confirmations across 5Min and 1Min.
    """
    alignment = alignment or build_mtf_alignment(results)
    direction = None
    if alignment["HTF_Bias"] == "BULLISH" and alignment["MTF_Alignment_Score"] >= ENTRY["min_mtf_score"]:
        direction = "LONG"
    elif alignment["HTF_Bias"] == "BEARISH" and alignment["MTF_Alignment_Score"] <= -ENTRY["min_mtf_score"]:
        direction = "SHORT"

    # Each reason has a stable code, so reports can ask which rule keeps
    # blocking trades -- and whether it was right to.
    reasons, blockers = [], []

    def block(code, text):
        blockers.append(code)
        reasons.append(text)

    if direction is None:
        block("no_direction", "HTF bias and MTF score do not support one trade direction.")
    if alignment["confidence"] == "LOW":
        block("low_confidence", "MTF confidence is LOW; wait for stronger confirmation.")
    if alignment["conflict_level"] == "HIGH":
        block("high_conflict", "Multi-timeframe conflict is HIGH.")
    if alignment["reversal_risk"] == "HIGH":
        block("high_reversal_risk", "Reversal risk is HIGH.")

    confirmations = {}
    count = 0
    if direction:
        for timeframe in ENTRY["execution_timeframes"]:
            result = results.get(timeframe)
            if result is not None:
                checks, subtotal = _execution_confirmation(result, direction)
                confirmations[timeframe] = checks
                count += subtotal
        if count < ENTRY["min_confirmations"]:
            block(
                "few_confirmations",
                f"Only {count}/10 execution confirmations are present; "
                f"need at least {ENTRY['min_confirmations']}.",
            )

    action = direction if direction and not reasons else "WAIT"
    level_timeframe = ENTRY["level_timeframe"]
    signal = results.get(level_timeframe)

    # Levels for the candidate direction, whether or not it is taken: a trade
    # needs them to be sized, a WAIT needs them to be judged later.
    levels = _levels(signal, direction) if direction and signal is not None else None
    if levels is not None and levels["risk_per_share"] <= 0:
        levels = None

    # A trade needs a stop. Without one (no ATR or price, or a risk that rounds
    # to nothing) there is nothing to size and nothing to predict: wait.
    if action != "WAIT" and levels is None:
        block("no_levels", "No usable entry and stop levels on the level timeframe; cannot size a trade.")
        action = "WAIT"

    trading = action != "WAIT"
    return {
        "action": action,
        "candidate_direction": direction or "NONE",
        "reasons": reasons or ["All entry, alignment, and risk checks passed."],
        "execution_confirmations": confirmations,
        "confirmation_count": count,
        "blockers": blockers,
        "risk_plan": levels if trading else None,
        # The trade that was not taken, for "what would have happened". Never
        # sized, never sent: it lives apart from risk_plan on purpose.
        "hypothetical_risk_plan": None if trading else levels,
        "last_close": None if signal is None else _positive(signal["trend"]["close"]),
        "mtf": alignment,
        "signal_bar": None if signal is None else signal["complete_bar_timestamp"],
        "data_as_of": data_as_of(results),
    }


def analyze_symbol(symbol=CONFIG["general"]["default_symbol"]):
    """Fetch, analyze, align, and build a non-executing trade plan."""
    data = MultiTimeframeDataEngine().get_all_timeframes(symbol=symbol)
    results = analyze_timeframes(data, TIMEFRAMES)
    return build_entry_risk_plan(results, build_mtf_alignment(results))


def print_plan(symbol, plan):
    """Print the actionable decision, reasons, and levels if qualified."""
    mtf = plan["mtf"]
    log.info("=" * 70)
    log.info(f"ENTRY & RISK ENGINE | {symbol}")
    log.info("=" * 70)
    log.info(f"Decision           : {plan['action']}")
    log.info(f"Candidate Direction: {plan['candidate_direction']}")
    log.info(f"MTF Score          : {mtf['MTF_Alignment_Score']:+.2f}/100")
    log.info(f"Alignment          : {mtf['alignment']}")
    log.info(f"Confidence         : {mtf['confidence']} ({mtf['confidence_score']:.2f}/100)")
    log.info(f"Conflict / Reversal: {mtf['conflict_level']} / {mtf['reversal_risk']}")
    log.info(f"Execution Checks   : {plan['confirmation_count']}/10")
    for reason in plan["reasons"]:
        log.info(f"Reason             : {reason}")
    if plan["risk_plan"]:
        risk = plan["risk_plan"]
        log.info("-" * 70)
        log.info(f"Entry              : ${risk['entry']:.2f}")
        log.info(f"Stop Loss          : ${risk['stop_loss']:.2f}")
        log.info(f"Target 1 (1R)      : ${risk['target_1']:.2f}")
        log.info(f"Target 2 (2R)      : ${risk['target_2']:.2f}")
        log.info(f"Risk / Share       : ${risk['risk_per_share']:.2f}")


def main():
    symbol = CONFIG["general"]["default_symbol"]
    print_plan(symbol, analyze_symbol(symbol))


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "entry_risk")
