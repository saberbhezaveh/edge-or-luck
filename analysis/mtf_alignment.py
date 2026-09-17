"""Multi-timeframe alignment built from ``analysis.mtf_technical`` results.

Each timeframe is first reduced to one independent directional bias. Only those
six timeframe biases are weighted in the final score, so an indicator is never
counted once per higher-level aggregate.
"""

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.mtf_technical import analyze_timeframe, safe_float
from data.multi_timeframe import MultiTimeframeDataEngine


TIMEFRAMES = ("1D", "4H", "1H", "15Min", "5Min", "1Min")

# Strategic timeframes dominate; 1Min supplies execution context only.
TIMEFRAME_WEIGHTS = {
    "1D": 0.35, "4H": 0.25, "1H": 0.16,
    "15Min": 0.11, "5Min": 0.08, "1Min": 0.05,
}


def _clamp(value, lower=-100.0, upper=100.0):
    return max(lower, min(upper, value))


def _directional_score(label, bullish="BULLISH", bearish="BEARISH"):
    if label == bullish:
        return 100.0
    if label == bearish:
        return -100.0
    return 0.0


def _signed_strength(label, value, bullish="BULLISH", bearish="BEARISH"):
    return _directional_score(label, bullish, bearish) / 100.0 * abs(
        _clamp(safe_float(value))
    )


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

    trend_score = _signed_strength(trend["trend"], trend["trend_strength"])
    momentum_score = _clamp(safe_float(momentum["momentum_score"]))
    vwap_score = _clamp(safe_float(vwap_support["vwap_level_score"]))
    structure_score = _clamp(safe_float(structure["Structure_Score"]))
    bias_score = _clamp(
        0.40 * trend_score + 0.25 * momentum_score
        + 0.20 * vwap_score + 0.15 * structure_score
    )

    bias = "BULLISH" if bias_score >= 25 else "BEARISH" if bias_score <= -25 else "NEUTRAL"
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
    label = "BULLISH" if score >= 25 else "BEARISH" if score <= -25 else "NEUTRAL"
    return round(score, 2), label


def _alignment_label(score, agreement):
    if abs(score) < 15:
        return "MIXED / NEUTRAL"
    direction = "BULLISH" if score > 0 else "BEARISH"
    if agreement >= 0.85:
        return f"STRONG {direction} ALIGNMENT"
    if agreement >= 0.65:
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
    htf_score, htf_bias = _group_bias(timeframe_biases, ("1D", "4H"))
    intermediate_score, intermediate_bias = _group_bias(timeframe_biases, ("1H", "15Min"))
    execution_score, execution_bias = _group_bias(timeframe_biases, ("5Min", "1Min"))

    dominant_sign = 1 if score > 0 else -1 if score < 0 else 0
    agreement = sum(
        TIMEFRAME_WEIGHTS[name] for name, value in timeframe_biases.items()
        if dominant_sign and value["bias_score"] * dominant_sign >= 15
    ) / used_weight if dominant_sign else 0.0
    conflict_ratio = sum(
        TIMEFRAME_WEIGHTS[name] for name, value in timeframe_biases.items()
        if dominant_sign and value["bias_score"] * dominant_sign <= -15
    ) / used_weight if dominant_sign else 0.0
    conflict_level = "HIGH" if conflict_ratio >= 0.35 else "MODERATE" if conflict_ratio >= 0.15 else "LOW"

    htf_sign = 1 if htf_score >= 25 else -1 if htf_score <= -25 else 0
    intermediate_sign = 1 if intermediate_score >= 25 else -1 if intermediate_score <= -25 else 0
    execution_sign = 1 if execution_score >= 25 else -1 if execution_score <= -25 else 0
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
    confidence_score = _clamp(abs(score) * 0.55 + agreement * 35 + volume_confirmation * 10, 0, 100)
    confidence = "HIGH" if confidence_score >= 75 else "MODERATE" if confidence_score >= 50 else "LOW"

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
    }


def analyze_symbol(symbol="AAPL"):
    """Fetch, analyze, and align all configured timeframes for one symbol."""
    data = MultiTimeframeDataEngine().get_all_timeframes(symbol=symbol)
    results = {name: analyze_timeframe(data[name]) for name in TIMEFRAMES if not data[name].empty}
    return build_mtf_alignment(results)


def print_alignment(symbol, alignment):
    """Print a readable command-line report."""
    print("=" * 70)
    print(f"MTF ALIGNMENT ENGINE | {symbol}")
    print("=" * 70)
    print("Timeframe | Bias     | Score   | Complete signal bar")
    print("-" * 70)
    for name in TIMEFRAMES:
        value = alignment["timeframes"].get(name)
        if value is None:
            print(f"{name:9} | NO COMPLETE DATA")
        else:
            print(f"{name:9} | {value['bias']:8} | {value['bias_score']:>6.2f} | {value['complete_bar_timestamp']}")
    print("-" * 70)
    print(f"HTF Bias          : {alignment['HTF_Bias']} ({alignment['HTF_Bias_Score']:+.2f})")
    print(f"Intermediate Bias : {alignment['Intermediate_Bias']} ({alignment['Intermediate_Bias_Score']:+.2f})")
    print(f"Execution Bias    : {alignment['Execution_Bias']} ({alignment['Execution_Bias_Score']:+.2f})")
    print(f"MTF Score         : {alignment['MTF_Alignment_Score']:+.2f}/100")
    print(f"Alignment         : {alignment['alignment']}")
    print(f"Conflict          : {alignment['conflict_level']}")
    print(f"Pullback Risk     : {alignment['pullback_risk']}")
    print(f"Reversal Risk     : {alignment['reversal_risk']}")
    print(f"Confidence        : {alignment['confidence']} ({alignment['confidence_score']:.2f}/100)")


def main():
    print_alignment("AAPL", analyze_symbol("AAPL"))


if __name__ == "__main__":
    main()
