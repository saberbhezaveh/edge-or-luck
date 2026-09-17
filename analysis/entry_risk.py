"""Rule-based entry qualification and risk planning; this module never places orders."""

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.mtf_alignment import TIMEFRAMES, build_mtf_alignment
from analysis.mtf_technical import analyze_timeframe, safe_float
from data.multi_timeframe import MultiTimeframeDataEngine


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
            "momentum": safe_float(momentum["momentum_score"]) >= 30,
            "above_vwap": bool(vwap["above_VWAP"]),
            "structure": structure["Structure_Trend"] == "BULLISH",
            "breakout": bool(price_action["Breakout"]),
            "trend": trend["trend"] == "BULLISH",
        }
    else:
        checks = {
            "momentum": safe_float(momentum["momentum_score"]) <= -30,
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

    support = _positive(vwap["Support_20"])
    resistance = _positive(vwap["Resistance_20"])
    if direction == "LONG":
        entry = max(close, resistance or close)
        stop = min(value for value in (support, entry - 1.5 * atr) if value is not None)
        if stop >= entry:
            stop = entry - 1.5 * atr
        risk = entry - stop
        return {
            "entry": round(entry, 2), "stop_loss": round(stop, 2),
            "target_1": round(entry + risk, 2), "target_2": round(entry + 2 * risk, 2),
            "risk_per_share": round(risk, 2), "reward_risk_target_2": 2.0,
        }

    entry = min(close, support or close)
    stop = max(value for value in (resistance, entry + 1.5 * atr) if value is not None)
    if stop <= entry:
        stop = entry + 1.5 * atr
    risk = stop - entry
    return {
        "entry": round(entry, 2), "stop_loss": round(stop, 2),
        "target_1": round(entry - risk, 2), "target_2": round(entry - 2 * risk, 2),
        "risk_per_share": round(risk, 2), "reward_risk_target_2": 2.0,
    }


def build_entry_risk_plan(results, alignment=None):
    """Return LONG, SHORT or WAIT plus a deterministic paper-trade plan.

    A trade requires: aligned HTF direction, an MTF score of at least 25 in that
    direction, no high conflict/reversal risk, moderate-or-better confidence,
    and at least three execution confirmations across 5Min and 1Min.
    """
    alignment = alignment or build_mtf_alignment(results)
    direction = None
    if alignment["HTF_Bias"] == "BULLISH" and alignment["MTF_Alignment_Score"] >= 25:
        direction = "LONG"
    elif alignment["HTF_Bias"] == "BEARISH" and alignment["MTF_Alignment_Score"] <= -25:
        direction = "SHORT"

    reasons = []
    if direction is None:
        reasons.append("HTF bias and MTF score do not support one trade direction.")
    if alignment["confidence"] == "LOW":
        reasons.append("MTF confidence is LOW; wait for stronger confirmation.")
    if alignment["conflict_level"] == "HIGH":
        reasons.append("Multi-timeframe conflict is HIGH.")
    if alignment["reversal_risk"] == "HIGH":
        reasons.append("Reversal risk is HIGH.")

    confirmations = {}
    count = 0
    if direction:
        for timeframe in ("5Min", "1Min"):
            result = results.get(timeframe)
            if result is not None:
                checks, subtotal = _execution_confirmation(result, direction)
                confirmations[timeframe] = checks
                count += subtotal
        if count < 3:
            reasons.append(f"Only {count}/10 execution confirmations are present; need at least 3.")

    action = direction if direction and not reasons else "WAIT"
    levels = _levels(results["5Min"], direction) if action != "WAIT" and "5Min" in results else None
    return {
        "action": action,
        "candidate_direction": direction or "NONE",
        "reasons": reasons or ["All entry, alignment, and risk checks passed."],
        "execution_confirmations": confirmations,
        "confirmation_count": count,
        "risk_plan": levels,
        "mtf": alignment,
    }


def analyze_symbol(symbol="AAPL"):
    """Fetch, analyze, align, and build a non-executing trade plan."""
    data = MultiTimeframeDataEngine().get_all_timeframes(symbol=symbol)
    results = {name: analyze_timeframe(data[name]) for name in TIMEFRAMES if not data[name].empty}
    return build_entry_risk_plan(results, build_mtf_alignment(results))


def print_plan(symbol, plan):
    """Print the actionable decision, reasons, and levels if qualified."""
    mtf = plan["mtf"]
    print("=" * 70)
    print(f"ENTRY & RISK ENGINE | {symbol}")
    print("=" * 70)
    print(f"Decision           : {plan['action']}")
    print(f"Candidate Direction: {plan['candidate_direction']}")
    print(f"MTF Score          : {mtf['MTF_Alignment_Score']:+.2f}/100")
    print(f"Alignment          : {mtf['alignment']}")
    print(f"Confidence         : {mtf['confidence']} ({mtf['confidence_score']:.2f}/100)")
    print(f"Conflict / Reversal: {mtf['conflict_level']} / {mtf['reversal_risk']}")
    print(f"Execution Checks   : {plan['confirmation_count']}/10")
    for reason in plan["reasons"]:
        print(f"Reason             : {reason}")
    if plan["risk_plan"]:
        risk = plan["risk_plan"]
        print("-" * 70)
        print(f"Entry              : ${risk['entry']:.2f}")
        print(f"Stop Loss          : ${risk['stop_loss']:.2f}")
        print(f"Target 1 (1R)      : ${risk['target_1']:.2f}")
        print(f"Target 2 (2R)      : ${risk['target_2']:.2f}")
        print(f"Risk / Share       : ${risk['risk_per_share']:.2f}")


def main():
    print_plan("AAPL", analyze_symbol("AAPL"))


if __name__ == "__main__":
    main()
