"""The technical brain: the whole multi-timeframe read, as one signal.

    python brains/technical.py [SYMBOL]

The seven engines run on six timeframes, each timeframe is reduced to one bias,
and the weighted result is the multi-timeframe alignment score. This module
does not invent a second number from those parts: the technical score **is**
the MTF alignment score. Its weights have never been validated against
out-of-sample results (plan phases 4 and 7), and quietly layering another
formula on top would only hide that.

What this module adds is the contract: the score arrives as a BrainSignal, with
a direction that cannot disagree with it, the horizon it applies to, why the
brain says it -- one reason per timeframe, plus the structural ones -- and
which bars the numbers came from, as of when. That is what the Meta Brain and
the trading record need, and no other brain has to be understood specially.

Confidence here is still the MTF confidence score rescaled to 0..1. The real
one, and the "I don't know" that follows from it, is the next task.
"""
import logging
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
# Run as a script, Python puts this file's own folder first on the import path,
# where a module named technical.py sits next to the technical/ package it must
# not become. Take that folder out before importing anything.
if sys.path and Path(sys.path[0] or ".").resolve() == Path(__file__).resolve().parent:
    del sys.path[0]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.entry_risk import data_as_of  # noqa: E402
from analysis.mtf_alignment import TIMEFRAME_WEIGHTS, build_mtf_alignment  # noqa: E402
from core.config import CONFIG  # noqa: E402
from core.signal import BrainSignal, Reason, SignalError, Source, horizon_for  # noqa: E402
from core.timestamps import now  # noqa: E402
from data.market_calendar import get_calendar  # noqa: E402
from data.multi_timeframe import MultiTimeframeDataEngine, bar_completed_at  # noqa: E402
from db.journal import horizon_minutes  # noqa: E402

log = logging.getLogger("brains.technical")

BRAINS = CONFIG["brains"]
STALE_AFTER = CONFIG["validation"]["stale_after_minutes"]

BRAIN = "technical"
VERSION = "technical/1.0"          # the contract this brain answers in, not a tunable
SCORE_SCALE = 100.0
TIMEFRAMES = tuple(CONFIG["data"]["timeframes"])


def _bar_end(timeframe, bias):
    """When the bar this timeframe was read from was complete."""
    stamp = None if bias is None else bias.get("complete_bar_timestamp")
    if stamp is None:
        return None
    end = bar_completed_at(pd.DatetimeIndex([stamp]), timeframe)[0]
    return None if pd.isna(end) else end


# ------------------------------------------------------------------ confidence

def _freshness(alignment, data_as_of, created_at, calendar=None):
    """How much the age of the newest bar should cost, while the market is open.

    Between sessions the last bar of the day IS the newest thing there is, so
    age means nothing then. During the session a bar older than the staleness
    limit for the fastest timeframe read costs proportionally: at twice the
    limit the brain is half as sure.
    """
    if data_as_of is None:
        return 0.0
    calendar = calendar or get_calendar()
    if not calendar.is_open(created_at):
        return 1.0
    limits = [STALE_AFTER[name] for name in alignment["timeframes"] if name in STALE_AFTER]
    if not limits:
        return 1.0
    limit = float(min(limits))
    age = (pd.Timestamp(created_at) - pd.Timestamp(data_as_of)) / pd.Timedelta(minutes=1)
    return limit / max(limit, age)


def _structure(alignment):
    """What a contradiction between the timeframe groups costs."""
    penalty = BRAINS["structure_penalty"]
    factor = 1.0
    if alignment["reversal_risk"] == "HIGH":
        factor *= penalty["high_reversal"]
    if alignment["pullback_risk"] in ("HIGH", "ELEVATED"):
        factor *= penalty["elevated_pullback"]
    return factor


def technical_confidence(alignment, data_as_of=None, created_at=None, calendar=None):
    """How much this brain trusts its own score, and what each doubt cost.

    Deliberately **not** a function of the score. Strength is what the score
    says; confidence is a separate question -- how much of the evidence points
    one way, how much of it there was, how fresh it is, and whether the
    timeframes contradict each other. The MTF `confidence_score` mixes the two
    (it adds |score| in), which is why this brain does not use it.

    Doubts multiply rather than average: a contradiction destroys certainty, it
    does not get averaged away by whatever still agrees. Every factor is in
    0..1, so the result is too.
    """
    factors = {
        # Net share of the timeframe weight leaning one way, after the part leaning against.
        "net_agreement": max(0.0, alignment["agreement"] - alignment["conflict_ratio"]),
        # Weight of the timeframes that could actually be analysed. Evidence you
        # do not have cannot make you sure.
        "coverage": float(alignment["weight_used"]),
        "freshness": _freshness(alignment, data_as_of, created_at, calendar),
        "structure": _structure(alignment),
        "volume": 1 - BRAINS["volume_weight"] * (1 - alignment["volume_confirmation"]),
    }
    confidence = 1.0
    for value in factors.values():
        confidence *= value
    return min(1.0, max(0.0, confidence)), factors


def _confidence_reason(confidence, factors):
    weakest = min(factors, key=factors.get)
    return Reason(
        code="confidence",
        text=f"Confidence {confidence:.2f} = " + " x ".join(
            f"{name} {value:.2f}" for name, value in factors.items()
        ) + f"; the weakest is {weakest}.",
    )


def _reasons(alignment):
    """Why the brain says what it says, each with a code a report can count."""
    reasons = [Reason(code="mtf_alignment",
                      text=f"{alignment['alignment']}: {alignment['agreement']:.0%} of the timeframe "
                           f"weight leans the same way, {alignment['conflict_ratio']:.0%} against.")]

    for group, label in (("HTF", "1D and 4H"), ("Intermediate", "1H and 15Min"), ("Execution", "5Min and 1Min")):
        reasons.append(Reason(
            code=f"{group.lower()}_bias",
            text=f"{label} are {alignment[f'{group}_Bias']} at {alignment[f'{group}_Bias_Score']:+.1f}.",
        ))

    for name in TIMEFRAMES:
        bias = alignment["timeframes"].get(name)
        if bias is not None:
            reasons.append(Reason(
                code=f"bias_{name.lower()}",
                text=f"{name} is {bias['bias']} at {bias['bias_score']:+.1f} "
                     f"(weight {TIMEFRAME_WEIGHTS[name]:.2f}).",
            ))

    if alignment["conflict_level"] != "LOW":
        reasons.append(Reason(code="conflict",
                              text=f"Multi-timeframe conflict is {alignment['conflict_level']}."))
    if alignment["reversal_risk"] != "LOW":
        reasons.append(Reason(code="reversal_risk",
                              text=f"Reversal risk is {alignment['reversal_risk']}."))
    if alignment["pullback_risk"] != "LOW":
        reasons.append(Reason(code="pullback_risk",
                              text=f"Pullback risk is {alignment['pullback_risk']}."))
    reasons.append(Reason(code="volume_confirmation",
                          text=f"Volume confirms the move at {alignment['volume_confirmation']:.2f} "
                               "of full strength."))
    return reasons


def _sources(symbol, alignment):
    """Which bars the numbers came from, and as of when each was complete."""
    sources = [
        Source(kind="bars", ref=f"{symbol} {timeframe} bars",
               as_of=_bar_end(timeframe, alignment["timeframes"][timeframe]))
        for timeframe in TIMEFRAMES if alignment["timeframes"].get(timeframe) is not None
    ]
    sources.append(Source(kind="config", ref="config.toml [alignment]"))
    return sources


def abstain(symbol, reason, created_at=None):
    """"I don't know" -- the only moment this brain can speak for is now."""
    created_at = now() if created_at is None else created_at
    return BrainSignal.abstained(
        brain=BRAIN, symbol=str(symbol).upper(), horizon=horizon_for(horizon_minutes()),
        version=VERSION, confidence=0.0, data_as_of=created_at, created_at=created_at,
        reasons=[reason],
    )


# Everything the brain has to be able to say. A partial alignment is not an
# alignment: it would silently produce a signal that cannot explain itself.
REQUIRED = (
    "MTF_Alignment_Score", "confidence_score", "alignment", "agreement", "conflict_ratio",
    "volume_confirmation", "conflict_level", "reversal_risk", "pullback_risk", "timeframes",
    "HTF_Bias", "HTF_Bias_Score", "Intermediate_Bias", "Intermediate_Bias_Score",
    "Execution_Bias", "Execution_Bias_Score",
)


def signal_from_alignment(symbol, alignment, as_of=None, created_at=None, calendar=None):
    """One BrainSignal from an MTF alignment -- the shape everything else goes through.

    Below [brains].min_confidence the brain names no side at all. The score it
    was about to give is kept in a reason, so nothing is lost: an abstention
    costs nothing, a weak direction costs a trade.
    """
    missing = [key for key in REQUIRED if key not in alignment]
    if missing:
        raise SignalError(f"this is not a complete MTF alignment; it is missing {missing}")
    symbol = str(symbol).upper()
    created_at = now() if created_at is None else created_at
    as_of = as_of if as_of is not None else created_at
    score = float(alignment["MTF_Alignment_Score"])
    confidence, factors = technical_confidence(alignment, as_of, created_at, calendar)
    reasons = _reasons(alignment) + [_confidence_reason(confidence, factors)]
    shared = dict(brain=BRAIN, symbol=symbol, horizon=horizon_for(horizon_minutes()), version=VERSION,
                  data_as_of=as_of, created_at=created_at, sources=_sources(symbol, alignment))

    if confidence < BRAINS["min_confidence"]:
        return BrainSignal.abstained(
            confidence=confidence, **shared,
            reasons=reasons + [Reason(
                code="low_confidence",
                text=f"Withholding a {'LONG' if score > 0 else 'SHORT' if score < 0 else 'NEUTRAL'} "
                     f"read of {score:+.1f}: confidence {confidence:.2f} is below the "
                     f"{BRAINS['min_confidence']:.2f} this brain needs to name a side.")],
        )

    return BrainSignal(
        # The technical score IS the MTF alignment score. No second formula.
        score=score, confidence=confidence, reasons=reasons, **shared,
    )


def technical_signal(symbol, results, alignment=None, created_at=None, calendar=None):
    """One BrainSignal for `symbol` from already-computed timeframe results."""
    if not any(result is not None for result in results.values()):
        return abstain(symbol, Reason(code="no_analysis",
                                      text="No timeframe produced a complete analysis, "
                                           "so there is nothing to read."), created_at)
    alignment = alignment if alignment is not None else build_mtf_alignment(results)
    return signal_from_alignment(symbol, alignment, data_as_of(results), created_at, calendar)


def signal_from_plan(symbol, plan, created_at=None, calendar=None):
    """The same signal, from an Entry & Risk plan that already carries the alignment."""
    return signal_from_alignment(symbol, plan["mtf"], plan.get("data_as_of"), created_at, calendar)


def analyze_symbol(symbol=CONFIG["general"]["default_symbol"]):
    """Fetch, analyze and answer for one symbol, off the one decision path.

    When no moment can be judged the brain ABSTAINS rather than answering from
    whichever timeframes happened to arrive -- which is what the contract in
    core/signal.py is for, and the honest answer besides.
    """
    from core.decide import results_at

    data = MultiTimeframeDataEngine().get_all_timeframes(symbol=symbol)
    results = results_at(data)
    if results is None:
        return abstain(symbol, Reason(code="no_complete_bar",
                                      text="At least one timeframe had no complete bar, so "
                                           "there is no basis this system has been measured on."))
    return technical_signal(symbol, results)


def print_signal(signal):
    log.info("=" * 70)
    log.info(f"TECHNICAL BRAIN | {signal.symbol}")
    log.info("=" * 70)
    log.info(signal.summary())
    log.info(f"Data as of  : {signal.data_as_of}")
    for reason in signal.reasons:
        log.info(f"  [{reason.code}] {reason.text}")


def main():
    from core.logging_setup import setup_logging

    setup_logging()
    symbol = sys.argv[1] if len(sys.argv) > 1 else CONFIG["general"]["default_symbol"]
    print_signal(analyze_symbol(symbol))


if __name__ == "__main__":
    main()
