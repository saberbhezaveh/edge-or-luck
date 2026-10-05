"""Multi-timeframe alignment built from ``analysis.mtf_technical`` results.

Each timeframe is first reduced to one independent directional bias. Only those
six timeframe biases are weighted in the final score, so an indicator is never
counted once per higher-level aggregate.
"""

import logging
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.mtf_technical import safe_float
from core.config import CONFIG

log = logging.getLogger("analysis.mtf_alignment")


ALIGN = CONFIG["alignment"]
TIMEFRAMES = tuple(CONFIG["data"]["timeframes"])

# Strategic timeframes dominate; 1Min supplies execution context only.
TIMEFRAME_WEIGHTS = {
    **ALIGN["timeframe_weights"],
}


def _clamp(value, lower=-100.0, upper=100.0):
    return max(lower, min(upper, value))


def build_timeframe_bias(result):
    """Reduce one real ``analyze_timeframe`` result to one directional bias.

    Direction uses trend, momentum, VWAP/levels and market structure. Volume
    only qualifies confidence. Price action is excluded because its swing fields
    overlap the market-structure engine, avoiding double-counting.
    """
    if result is None:
        return None

    trend = result["trend"]
    momentum = result["momentum"]
    vwap_support = result["vwap_support"]
    structure = result["market_structure"]
    volume = result["volume"]

    # trend_strength is signed (-100..+100) like the other engine scores.
    trend_score = _clamp(safe_float(trend["trend_strength"]))
    momentum_score = _clamp(safe_float(momentum["momentum_score"]))
    vwap_score = _clamp(safe_float(vwap_support["vwap_level_score"]))
    structure_score = _clamp(safe_float(structure["Structure_Score"]))
    bias_score = _clamp(
        ALIGN["bias_weights"]["trend"] * trend_score + ALIGN["bias_weights"]["momentum"] * momentum_score
        + ALIGN["bias_weights"]["vwap_level"] * vwap_score + ALIGN["bias_weights"]["structure"] * structure_score
    )

    threshold = ALIGN["bias_threshold"]
    bias = "BULLISH" if bias_score >= threshold else "BEARISH" if bias_score <= -threshold else "NEUTRAL"
    volume_confirmation = min(1.0, abs(safe_float(volume["volume_score"])) / 100.0)
    return {
        "bias": bias,
        "bias_score": round(bias_score, 2),
        "trend_score": round(trend_score, 2),
        "momentum_score": round(momentum_score, 2),
        "vwap_level_score": round(vwap_score, 2),
        "structure_score": round(structure_score, 2),
        "volume_confirmation": round(volume_confirmation, 2),
        "complete_bar_timestamp": result["complete_bar_timestamp"],
    }


def _group_bias(timeframe_biases, timeframes):
    names = [name for name in timeframes if name in timeframe_biases]
    if not names:
        return 0.0, "NEUTRAL"
    total_weight = sum(TIMEFRAME_WEIGHTS[name] for name in names)
    score = sum(timeframe_biases[name]["bias_score"] * TIMEFRAME_WEIGHTS[name] for name in names) / total_weight
    threshold = ALIGN["bias_threshold"]
    label = "BULLISH" if score >= threshold else "BEARISH" if score <= -threshold else "NEUTRAL"
    return round(score, 2), label


def _alignment_label(score, agreement):
    if abs(score) < ALIGN["neutral_score"]:
        return "MIXED / NEUTRAL"
    direction = "BULLISH" if score > 0 else "BEARISH"
    if agreement >= ALIGN["strong_agreement"]:
        return f"STRONG {direction} ALIGNMENT"
    if agreement >= ALIGN["moderate_agreement"]:
        return f"MODERATE {direction} ALIGNMENT"
    return f"WEAK {direction} ALIGNMENT"


def build_mtf_alignment(results):
    """Combine six ``analyze_timeframe`` results into one MTF decision."""
    timeframe_biases = {
        name: build_timeframe_bias(results[name])
        for name in TIMEFRAMES if results.get(name) is not None
    }
    if not timeframe_biases:
        raise ValueError("No complete timeframe analyses were supplied.")

    used_weight = sum(TIMEFRAME_WEIGHTS[name] for name in timeframe_biases)
    score = _clamp(sum(
        value["bias_score"] * TIMEFRAME_WEIGHTS[name]
        for name, value in timeframe_biases.items()
    ) / used_weight)
    htf_score, htf_bias = _group_bias(timeframe_biases, ALIGN["htf_group"])
    intermediate_score, intermediate_bias = _group_bias(timeframe_biases, ALIGN["intermediate_group"])
    execution_score, execution_bias = _group_bias(timeframe_biases, ALIGN["execution_group"])

    dominant_sign = 1 if score > 0 else -1 if score < 0 else 0
    agreement = sum(
        TIMEFRAME_WEIGHTS[name] for name, value in timeframe_biases.items()
        if dominant_sign and value["bias_score"] * dominant_sign >= ALIGN["agreement_min_score"]
    ) / used_weight if dominant_sign else 0.0
    conflict_ratio = sum(
        TIMEFRAME_WEIGHTS[name] for name, value in timeframe_biases.items()
        if dominant_sign and value["bias_score"] * dominant_sign <= -ALIGN["agreement_min_score"]
    ) / used_weight if dominant_sign else 0.0
    conflict_level = "HIGH" if conflict_ratio >= ALIGN["high_conflict_ratio"] else "MODERATE" if conflict_ratio >= ALIGN["moderate_conflict_ratio"] else "LOW"

    threshold = ALIGN["bias_threshold"]
    htf_sign = 1 if htf_score >= threshold else -1 if htf_score <= -threshold else 0
    intermediate_sign = 1 if intermediate_score >= threshold else -1 if intermediate_score <= -threshold else 0
    execution_sign = 1 if execution_score >= threshold else -1 if execution_score <= -threshold else 0
    if htf_sign and intermediate_sign == -htf_sign:
        pullback_risk, reversal_risk = "HIGH", "HIGH"
    elif htf_sign and execution_sign == -htf_sign:
        pullback_risk, reversal_risk = "ELEVATED", "LOW"
    elif htf_sign and intermediate_sign == htf_sign and execution_sign == htf_sign:
        pullback_risk, reversal_risk = "LOW", "LOW"
    else:
        pullback_risk, reversal_risk = "MODERATE", "MODERATE"

    volume_confirmation = sum(
        value["volume_confirmation"] * TIMEFRAME_WEIGHTS[name]
        for name, value in timeframe_biases.items()
    ) / used_weight
    confidence_score = _clamp(
        abs(score) * ALIGN["confidence_score_weight"]
        + agreement * ALIGN["confidence_agreement_weight"]
        + volume_confirmation * ALIGN["confidence_volume_weight"],
        0, 100,
    )
    confidence = "HIGH" if confidence_score >= ALIGN["high_confidence"] else "MODERATE" if confidence_score >= ALIGN["moderate_confidence"] else "LOW"

    return {
        "timeframes": timeframe_biases,
        "HTF_Bias": htf_bias, "HTF_Bias_Score": htf_score,
        "Intermediate_Bias": intermediate_bias, "Intermediate_Bias_Score": intermediate_score,
        "Execution_Bias": execution_bias, "Execution_Bias_Score": execution_score,
        "MTF_Alignment_Score": round(score, 2),
        "alignment": _alignment_label(score, agreement),
        "conflict_level": conflict_level,
        "pullback_risk": pullback_risk,
        "reversal_risk": reversal_risk,
        "confidence": confidence,
        "confidence_score": round(confidence_score, 2),
        # The shares the labels above were derived from, kept so a brain can
        # say *how much* of the timeframe weight agreed rather than only that
        # agreement was "STRONG".
        "agreement": round(agreement, 4),
        "conflict_ratio": round(conflict_ratio, 4),
        "volume_confirmation": round(volume_confirmation, 4),
        "weight_used": round(used_weight, 4),
    }


def analyze_symbol(symbol=CONFIG["general"]["default_symbol"]):
    """Fetch, analyze, and align all configured timeframes for one symbol.

    The alignment is read off the plan the one decision path produces, rather
    than built here from the same results: this is a REPORT on the decision, and
    a report that recomputes what it is reporting on can disagree with it.
    Imported inside the function because `core.decide` imports this module.
    Returns None when no moment can be judged, which the caller must say out
    loud rather than print an alignment of nothing.
    """
    from core.decide import for_symbol

    plan = for_symbol(symbol)
    return None if plan is None else plan["mtf"]


def print_alignment(symbol, alignment):
    """Print a readable command-line report."""
    log.info("=" * 70)
    log.info(f"MTF ALIGNMENT ENGINE | {symbol}")
    log.info("=" * 70)
    log.info("Timeframe | Bias     | Score   | Complete signal bar")
    log.info("-" * 70)
    for name in TIMEFRAMES:
        value = alignment["timeframes"].get(name)
        if value is None:
            log.info(f"{name:9} | NO COMPLETE DATA")
        else:
            log.info(f"{name:9} | {value['bias']:8} | {value['bias_score']:>6.2f} | {value['complete_bar_timestamp']}")
    log.info("-" * 70)
    log.info(f"HTF Bias          : {alignment['HTF_Bias']} ({alignment['HTF_Bias_Score']:+.2f})")
    log.info(f"Intermediate Bias : {alignment['Intermediate_Bias']} ({alignment['Intermediate_Bias_Score']:+.2f})")
    log.info(f"Execution Bias    : {alignment['Execution_Bias']} ({alignment['Execution_Bias_Score']:+.2f})")
    log.info(f"MTF Score         : {alignment['MTF_Alignment_Score']:+.2f}/100")
    log.info(f"Alignment         : {alignment['alignment']}")
    log.info(f"Conflict          : {alignment['conflict_level']}")
    log.info(f"Pullback Risk     : {alignment['pullback_risk']}")
    log.info(f"Reversal Risk     : {alignment['reversal_risk']}")
    log.info(f"Confidence        : {alignment['confidence']} ({alignment['confidence_score']:.2f}/100)")


def main():
    symbol = CONFIG["general"]["default_symbol"]
    alignment = analyze_symbol(symbol)
    if alignment is None:
        log.info(f"{symbol.upper()}: no alignment -- a timeframe had no complete bar.")
        return
    print_alignment(symbol, alignment)


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "mtf_alignment")
