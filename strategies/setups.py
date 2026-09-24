"""What kind of trade this is -- and therefore where the entry and the stop belong.

Until now every candidate trade was planned the same way: enter at the break of
the 20-bar resistance, stop under the 20-bar support or 1.5 ATR, targets at 1R
and 2R. That is a *breakout* plan, and it was being applied to trades that were
not breakouts -- most visibly to a pullback inside a higher-timeframe trend,
where chasing the resistance is exactly the wrong entry.

So a trade now has a name, and the name decides the geometry:

  breakout  price leaves its range in the candidate direction. Enter on the
            break, stop under the base it broke from.
  pullback  the higher timeframes lean one way while the faster ones lean back
            against them. Enter where the move is pausing -- do not chase --
            and stop under the swing that would deny the trend.
  reversal  market structure changed character. Same entry, a wider stop: a
            trade against what came before is noisier, and a stop placed for a
            trend trade is the wrong distance here.
  range     nobody is in control. Enter at the edge, stop just outside it, and
            take the *other edge* as the target -- the reward in a range is the
            width of the range, not a multiple of risk.

When none of the four fits, the setup is None and the old geometry is used
unchanged, so an unnamed trade is planned exactly as it was before. Whether
these rules are better is a question only outcomes can answer: phase 7.
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.mtf_technical import safe_float  # noqa: E402
from core.config import CONFIG  # noqa: E402

ENTRY = CONFIG["entry"]
STRATEGIES = CONFIG["strategies"]

BREAKOUT, PULLBACK, REVERSAL, RANGE = "breakout", "pullback", "reversal", "range"
SETUPS = (BREAKOUT, PULLBACK, REVERSAL, RANGE)
UNNAMED = "none"                     # the key the config uses for "no setup named"
LONG = "LONG"


class SetupError(ValueError):
    pass


def _positive(value):
    value = safe_float(value)
    return value if value > 0 else None


def _pick(long_side, when_long, when_short):
    return when_long if long_side else when_short


def classify(result, alignment, direction):
    """Name the setup this candidate trade is, or (None, why not).

    Returns (setup, explanation). The order is deliberate: the most specific
    claim wins, so a structural change of character is a reversal even if it
    also broke a level, and a trade with the higher timeframes behind it is a
    pullback rather than a range even when nothing is trending.
    """
    if direction not in ("LONG", "SHORT"):
        return None, "There is no candidate direction, so there is no setup to name."
    if result is None:
        return None, "The level timeframe was not analysed, so the setup cannot be named."

    long_side = direction == LONG
    price_action, levels = result["price_action"], result["vwap_support"]
    structure, momentum = result["market_structure"], result["momentum"]

    broke = bool(_pick(long_side, price_action["Breakout"], price_action["Breakdown"])) or bool(
        _pick(long_side, levels["break_above_resistance20"], levels["break_below_support20"]))
    changed = bool(_pick(long_side, structure["Bullish_CHoCH"], structure["Bearish_CHoCH"]))
    at_level = bool(_pick(long_side, levels["near_support20"], levels["near_resistance20"]))
    trending = bool(momentum["ADX_trending"])

    with_htf = alignment["HTF_Bias"] == _pick(long_side, "BULLISH", "BEARISH")
    against_htf = alignment["HTF_Bias"] == _pick(long_side, "BEARISH", "BULLISH")
    execution_against = alignment["Execution_Bias"] == _pick(long_side, "BEARISH", "BULLISH")
    paused = execution_against or alignment["pullback_risk"] in ("ELEVATED", "HIGH")

    if changed:
        return REVERSAL, f"Market structure changed character in the {direction} direction (CHoCH)."
    if against_htf:
        return REVERSAL, (f"A {direction} against {alignment['HTF_Bias']} higher timeframes is a "
                          "reversal attempt, whatever else is true.")
    if broke and not execution_against:
        return BREAKOUT, f"Price broke its 20-bar range in the {direction} direction."
    if with_htf and (paused or at_level):
        where = "at the 20-bar level it pulled back to" if at_level else "while the faster timeframes lean back"
        return PULLBACK, f"The higher timeframes are {alignment['HTF_Bias']} and price is pausing {where}."
    if not trending and alignment["HTF_Bias"] == "NEUTRAL":
        return RANGE, "Nothing is trending and the higher timeframes have no bias: this is a range."
    return None, "No setup fits: not a break, not a pause against a higher-timeframe trend, not a range."


def stop_distance(setup, atr):
    return STRATEGIES["stop_atr_multiple"][setup or UNNAMED] * atr


def _anchors(result, direction, setup):
    """(entry, the level the stop hides behind) for this setup and direction."""
    long_side = direction == LONG
    close = _positive(result["trend"]["close"])
    levels, structure = result["vwap_support"], result["market_structure"]
    support, resistance = _positive(levels["Support_20"]), _positive(levels["Resistance_20"])
    swing_low, swing_high = _positive(structure["Last_Swing_Low"]), _positive(structure["Last_Swing_High"])
    far, near_ = _pick(long_side, (resistance, support), (support, resistance))
    swing = _pick(long_side, swing_low, swing_high)
    buffer = STRATEGIES["range_stop_buffer_atr"] * _positive(result["volatility"]["ATR14"])

    if setup == BREAKOUT or setup is None:
        # Enter on the break, stop under the base it broke from. The old rule.
        return (far if far is not None and _pick(long_side, far > close, far < close) else close), near_
    if setup in (PULLBACK, REVERSAL):
        # Enter where the move is pausing; the swing that would deny it is the stop.
        return close, (swing if swing is not None else near_)
    if setup == RANGE:
        # Stop just outside the edge, not on it.
        edge = None if near_ is None else near_ - _pick(long_side, buffer, -buffer)
        return close, edge
    raise SetupError(f"unknown setup {setup!r}")


def levels(result, direction, setup=None):
    """Entry, stop and targets for this setup, or None when they cannot be built."""
    if setup is not None and setup not in SETUPS:
        raise SetupError(f"unknown setup {setup!r}; known setups are {SETUPS}")
    long_side = direction == LONG
    close = _positive(result["trend"]["close"])
    atr = _positive(result["volatility"]["ATR14"])
    if close is None or atr is None:
        return None

    entry, behind = _anchors(result, direction, setup)
    distance = stop_distance(setup, atr)
    candidates = [value for value in (behind, entry - _pick(long_side, distance, -distance)) if value is not None]
    stop = min(candidates) if long_side else max(candidates)
    if _pick(long_side, stop >= entry, stop <= entry):
        stop = entry - _pick(long_side, distance, -distance)
    risk = abs(entry - stop)
    if risk <= 0:
        return None

    # A range pays the other edge, not a multiple of risk.
    far = _positive(result["vwap_support"]["Resistance_20" if long_side else "Support_20"])
    if setup == RANGE and far is not None and _pick(long_side, far > entry, far < entry):
        target_2 = far
        target_1 = entry + (target_2 - entry) * STRATEGIES["range_target_1_share"]
    else:
        target_2 = entry + _pick(long_side, 1, -1) * ENTRY["target_2_r"] * risk
        target_1 = entry + _pick(long_side, 1, -1) * ENTRY["target_1_r"] * risk

    return {
        "setup": setup,
        "entry": round(entry, 2), "stop_loss": round(stop, 2),
        "target_1": round(target_1, 2), "target_2": round(target_2, 2),
        "risk_per_share": round(risk, 2),
        # The real reward-to-risk of these levels, not the multiple that was asked for.
        "reward_risk_target_2": round(abs(target_2 - entry) / risk, 2),
    }
