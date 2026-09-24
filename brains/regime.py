"""The market's state, said in the one shape every brain speaks.

    python brains/regime.py

Phase 5 built five instruments that look at the market from different angles:
the three index ETFs, the VIX, the sector ranking, breadth and correlation.
This module turns all of that into one `core.signal.BrainSignal`, so the Meta
Brain and the Risk Engine read the market from **one output** instead of each
forming its own opinion.

The score is the regime's own `market_score` -- no second formula, for the same
reason the technical brain does not invent one.

Confidence is where the honest part lives. It is **not** the agreement of SPY,
QQQ and XLK: all three are tech-heavy, roughly half the weighted exposure being
Technology, so their agreement is the same evidence counted three times. What
raises confidence here is corroboration from instruments that are *not* the
regime score:

  coverage   how much of the regime's own weight could be analysed at all
  breadth    do the members, counted one each, lean the way the cap-weighted
             score does
  sectors    how many of the eleven lean that way
  calm       the fear gauge contradicting the score costs, since a bull reading
             in a frightened market is a reading to trust less

Corroboration that is simply absent counts as `missing_evidence`, not as
agreement: not knowing is not the same as being told yes.

Below `[regime.brain].min_confidence` the brain abstains, and the Risk Engine
sizes down on that -- reducing exposure when the market state is unknown can
only lower risk, never raise it. That threshold is this brain's own: the
technical brain's was measured from a different distribution entirely.
"""
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.market_regime import analyze_market_regime  # noqa: E402
from core.config import CONFIG  # noqa: E402
from core.signal import LONG, NEUTRAL, BrainSignal, Reason, Source  # noqa: E402
from core.text import ordinal  # noqa: E402
from core.timestamps import now  # noqa: E402

log = logging.getLogger("brains.regime")

REGIME = CONFIG["regime"]
BRAIN_CONFIG = REGIME["brain"]
ASSETS = dict(REGIME["assets"])
SECTOR_BASELINE = 100.0             # a sector ratio of 100 is "as strong as its own quarter"
SCORE_SCALE = 100.0
NEUTRAL_SHARE = 0.5                 # evidence that leans neither way

BRAIN = "regime"
VERSION = "regime/1.0"


def _share(part, whole):
    return None if not whole else part / whole


def _agreement(share_with, score):
    """Turn "how much of it leans up" into evidence for or against the score.

    The scale matters. A *share* of one half is not half-confidence, it is **no
    information**: half the members on each side says nothing about which way
    the market is going. So a share is mapped to evidence in -1..+1, where +1
    is full agreement, -1 is full disagreement, and 0 is silence.
    """
    if share_with is None:
        return None
    agreeing = share_with if score > 0 else (1.0 - share_with) if score < 0 else NEUTRAL_SHARE
    return 2.0 * agreeing - 1.0


def breadth_factor(reading, score):
    """Do the members, counted one each, lean the way the weighted score does?"""
    period = min(CONFIG["breadth"]["ma_periods"])
    share = reading.get(f"above_ma{period}_pct")
    if not reading.get("breadth_members") or share is None:
        return None
    return _agreement(share / SCORE_SCALE, score)


def sector_factor(reading, score):
    """How many of the eleven lean that way."""
    sectors = reading.get("sectors") or []
    if not sectors:
        return None
    leaning_up = sum(1 for sector in sectors if sector["ratio"] >= SECTOR_BASELINE)
    return _agreement(_share(leaning_up, len(sectors)), score)


def calm_factor(reading, score):
    """A bull score in a frightened market, or a bear score in a calm one, costs."""
    state = reading.get("vix_state", "UNKNOWN")
    if state == "UNKNOWN":
        return None
    frightened = state in REGIME["high_volatility_states"]
    if score > 0 and frightened:
        return BRAIN_CONFIG["vix_contradiction"]
    if score < 0 and state == "LOW":
        return BRAIN_CONFIG["vix_contradiction"]
    return 1.0


def coverage_factor(reading):
    """How much of the regime's own weight could be analysed at all."""
    analysed = sum(weight for symbol, weight in ASSETS.items() if symbol in (reading.get("assets") or {}))
    return _share(analysed, sum(ASSETS.values())) or 0.0


def regime_confidence(reading):
    """How much the independent instruments corroborate the score.

        confidence = coverage x corroborators x calm x (0.5 + 0.5 x corroboration)

    `corroboration` is the average of the evidence from the instruments that
    are *not* the regime score -- breadth and the sector ranking -- each in
    -1..+1. Full agreement gives 1.0, silence gives 0.5, full disagreement
    gives 0.0, and the first three factors can only take that down: how much of
    the regime's own weight was analysable, how many corroborating instruments
    were there at all, and whether the fear gauge contradicts the score.

    An instrument that is missing says nothing (evidence 0) and also costs,
    through `corroborators`: having less to go on is a reason to be less sure.
    """
    score = float(reading.get("market_score") or 0.0)
    evidence = {"breadth": breadth_factor(reading, score), "sectors": sector_factor(reading, score)}
    available = [value for value in evidence.values() if value is not None]
    corroboration = sum(available) / len(available) if available else 0.0
    calm = calm_factor(reading, score)
    factors = {
        "coverage": coverage_factor(reading),
        "corroborators": _share(len(available), len(evidence)) or 0.0,
        "calm": BRAIN_CONFIG["missing_evidence"] if calm is None else calm,
        "corroboration": NEUTRAL_SHARE + NEUTRAL_SHARE * corroboration,
    }
    confidence = 1.0
    for value in factors.values():
        confidence *= value
    return (min(1.0, max(0.0, confidence)), factors,
            {name: None if value is None else round(value, 3) for name, value in evidence.items()})


def _reasons(reading, confidence, factors, evidence):
    reasons = [Reason(code="market_regime",
                      text=f"{reading['market_regime']} at {reading['market_score']:+.1f}: "
                           f"{reading['trading_posture']}.")]
    for symbol, asset in (reading.get("assets") or {}).items():
        reasons.append(Reason(code=f"asset_{symbol.lower()}",
                              text=f"{symbol} is {asset['bias']} at {asset['score']:+.1f} "
                                   f"(weight {ASSETS.get(symbol, 0):.2f})."))
    if reading.get("breadth_members"):
        period = min(CONFIG["breadth"]["ma_periods"])
        reasons.append(Reason(code="breadth",
                              text=f"{reading[f'above_ma{period}_pct']:.0f}% of "
                                   f"{reading['breadth_members']} members are above their MA{period}; "
                                   f"breadth is {reading['breadth_trend']}."))
    if reading.get("sectors"):
        reasons.append(Reason(code="sectors",
                              text=f"Sector leaders {', '.join(reading['sector_leaders'])}; "
                                   f"laggards {', '.join(reading['sector_laggards'])}."))
    if reading.get("vix") is not None:
        reasons.append(Reason(code="vix",
                              text=f"VIX {reading['vix']:.2f} is {reading['vix_state']} "
                                   f"({ordinal(reading['vix_percentile'])} percentile)."))
    if reading.get("yield_curve_bps") is not None:
        reasons.append(Reason(code="yield_curve",
                              text=f"The 10y-2y curve is {reading['yield_curve_bps']:.0f} bps "
                                   f"({reading['curve_state']})."))
    if reading.get("average_correlation") is not None:
        reasons.append(Reason(code="correlation",
                              text=f"The average pair moves at {reading['average_correlation']:+.2f} "
                                   f"({reading['correlation_state']})."))
    weakest = min(factors, key=factors.get)
    corroborating = ", ".join(f"{name} {value:+.2f}" for name, value in evidence.items()
                              if value is not None) or "none"
    reasons.append(Reason(
        code="confidence",
        text=f"Confidence {confidence:.2f} = " + " x ".join(
            f"{name} {value:.2f}" for name, value in factors.items())
             + f"; the weakest is {weakest}. Corroboration (-1 against, +1 with): {corroborating}."))
    return reasons


def _sources(reading):
    sources = [Source(kind="bars", ref=f"{symbol} 1D bars") for symbol in (reading.get("assets") or {})]
    if reading.get("vix") is not None:
        sources.append(Source(kind="fred", ref=f"{REGIME['vix']['series']} close of {reading['vix_observed_on']}"))
    if reading.get("sectors"):
        sources.append(Source(kind="bars", ref=f"11 sector ETFs, close of {reading['sectors_as_of']}"))
    if reading.get("breadth_members"):
        sources.append(Source(kind="bars",
                              ref=f"{reading['breadth_members']} members of {reading['breadth_universe']}"))
    sources.append(Source(kind="config", ref="config.toml [regime]"))
    return sources


def regime_signal(reading, created_at=None):
    """One BrainSignal for the market, abstaining when the state is not clear enough."""
    created_at = now() if created_at is None else created_at
    symbol = BRAIN_CONFIG["symbol"]
    horizon = BRAIN_CONFIG["horizon"]
    shared = dict(brain=BRAIN, symbol=symbol, horizon=horizon, version=VERSION,
                  data_as_of=created_at, created_at=created_at)

    if not (reading.get("assets") or {}):
        return BrainSignal.abstained(
            confidence=0.0, **shared,
            reasons=[Reason(code="no_regime", text="No market asset could be analysed, "
                                                   "so there is no regime to report.")])

    score = float(reading["market_score"])
    confidence, factors, evidence = regime_confidence(reading)
    reasons = _reasons(reading, confidence, factors, evidence)
    sources = _sources(reading)

    if confidence < BRAIN_CONFIG["min_confidence"]:
        side = LONG if score > 0 else "SHORT" if score < 0 else NEUTRAL
        return BrainSignal.abstained(
            confidence=confidence, sources=sources, **shared,
            reasons=reasons + [Reason(
                code="low_confidence",
                text=f"Withholding a {side} read of {score:+.1f}: the other instruments corroborate it "
                     f"only to {confidence:.2f}, below the {BRAIN_CONFIG['min_confidence']:.2f} this brain "
                     "needs to name a side.")])

    return BrainSignal(score=score, confidence=confidence, reasons=reasons, sources=sources, **shared)


def analyze_regime(at=None):
    """**The** market output: one signal for every consumer, and the reading behind it."""
    reading = analyze_market_regime(at)
    return regime_signal(reading, at), reading


def print_regime_signal(signal):
    log.info("=" * 70)
    log.info("REGIME BRAIN")
    log.info("=" * 70)
    log.info(signal.summary())
    for reason in signal.reasons:
        log.info(f"  [{reason.code}] {reason.text}")


def main():
    signal, _ = analyze_regime()
    print_regime_signal(signal)


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "regime_brain")
