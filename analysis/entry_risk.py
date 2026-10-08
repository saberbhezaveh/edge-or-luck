"""Rule-based entry qualification and risk planning; this module never places orders."""

import logging
import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.mtf_alignment import build_mtf_alignment
from analysis.mtf_technical import safe_float
from data.multi_timeframe import bar_completed_at
from core.config import CONFIG
from strategies.setups import classify, levels as setup_levels

log = logging.getLogger("analysis.entry_risk")

ENTRY = CONFIG["entry"]
SCORE_SCALE = 100.0                 # percent, and the -100..+100 score scale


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


def max_stop_pct(level_timeframe=None):
    """The percentage cap for the timeframe the levels were read off.

    A percentage of price is NOT horizon-neutral, and one number for all
    horizons was a 5Min number wearing a general name. Measured: 5Min levels put
    the stop 0.36% from the entry at the median, 1D levels 9.21% -- twenty-five
    times, because the stop hides behind the 20-bar structure and twenty daily
    bars reach much further than twenty 5Min ones. The single 3.0 refused 97% of
    daily-level plans, so phase 8's daily horizon could not be measured at all
    until this was split.

    A timeframe with no entry of its own raises rather than borrowing one: the
    whole lesson here is that borrowing another horizon's percentage is the bug.
    """
    table = ENTRY["max_stop_pct"]
    timeframe = level_timeframe or ENTRY["level_timeframe"]
    if timeframe not in table:
        raise KeyError(f"no max_stop_pct measured for {timeframe!r} levels; "
                       f"measured: {sorted(table)}. A percentage of price does not "
                       f"carry across horizons -- measure it, do not borrow it.")
    return table[timeframe]


def stop_rule_violations(levels, atr, level_timeframe=None):
    """Why these levels are not a trade to take, if they are not.

    The complaint this answers: a stop placed at the structural level can land
    far enough away that the trade is not worth taking at this price. The
    answer is to refuse it rather than to move the stop, because a stop that no
    longer marks the point where the idea is wrong only guarantees a loss.
    """
    entry, risk = levels["entry"], levels["risk_per_share"]
    stop_pct = SCORE_SCALE * risk / entry
    cap = max_stop_pct(level_timeframe)
    if stop_pct > cap:
        yield ("stop_too_wide_pct",
               f"The stop is {stop_pct:.2f}% from the entry, above the "
               f"{cap:.2f}% this system will take on {level_timeframe or ENTRY['level_timeframe']} "
               f"levels.")
    if atr:
        stop_atr = risk / atr
        if stop_atr > ENTRY["max_stop_atr_multiple"]:
            yield ("stop_too_wide_atr",
                   f"The stop is {stop_atr:.1f} ATR from the entry, above the "
                   f"{ENTRY['max_stop_atr_multiple']:.1f} ATR this system will take.")
    if levels["reward_risk_target_2"] < ENTRY["min_reward_risk"]:
        yield ("poor_reward_risk",
               f"These levels pay {levels['reward_risk_target_2']:.2f} : 1, below the "
               f"{ENTRY['min_reward_risk']:.2f} : 1 a trade has to offer.")


def data_as_of(results):
    """When the newest bar behind these results was complete (not when it began)."""
    moments = [
        bar_completed_at(pd.DatetimeIndex([result["complete_bar_timestamp"]]), timeframe)[0]
        for timeframe, result in results.items()
        if result is not None and result.get("complete_bar_timestamp") is not None
    ]
    moments = [moment for moment in moments if not pd.isna(moment)]
    return max(moments) if moments else None


def build_entry_risk_plan(results, alignment=None, level_timeframe=None):
    """Return LONG, SHORT or WAIT plus a deterministic paper-trade plan.

    A trade requires: aligned HTF direction, an MTF score of at least [entry].min_mtf_score in that
    direction, no high conflict/reversal risk, moderate-or-better confidence,
    and at least three execution confirmations across 5Min and 1Min.

    `level_timeframe` is which timeframe the entry, stop and targets are read
    off, and it is a parameter because **the geometry has to travel with the
    holding horizon.** MEASURED on 2026-10-08, holding a 5Min-level plan for up
    to twenty sessions: the median hold was ONE session and the longest was two,
    because a stop 0.2% away is inside the first daily bar's range. A longer
    horizon with an intraday stop is not a longer horizon; it is the same trade
    scored on coarser bars, and scored slightly worse, since a daily bar's low
    triggers a stop the intraday path might have walked past.

    Production passes nothing and gets `[entry].level_timeframe`. The
    daily-horizon sweep passes "1D". Nothing else about the decision changes,
    which is the point.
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
    level_timeframe = level_timeframe or ENTRY["level_timeframe"]
    signal = results.get(level_timeframe)

    # What kind of trade this would be. The name decides the geometry, so it is
    # settled before any level is built -- and it is recorded either way, so a
    # report can later ask which kinds of setup actually worked.
    setup, setup_reason = classify(signal, alignment, direction)

    # Levels for the candidate direction, whether or not it is taken: a trade
    # needs them to be sized, a WAIT needs them to be judged later.
    levels = setup_levels(signal, direction, setup) if direction and signal is not None else None
    if levels is not None and levels["risk_per_share"] <= 0:
        levels = None

    # A trade needs a stop. Without one (no ATR or price, or a risk that rounds
    # to nothing) there is nothing to size and nothing to predict: wait.
    if action != "WAIT" and levels is None:
        block("no_levels", "No usable entry and stop levels on the level timeframe; cannot size a trade.")
        action = "WAIT"

    # The levels exist, but are they a trade worth taking at this price? A stop
    # too far away, or a reward smaller than the risk, makes this a WAIT -- and
    # the levels are still kept as the trade not taken, so the record can later
    # say whether refusing was right.
    if action != "WAIT" and levels is not None:
        atr = _positive(signal["volatility"]["ATR14"]) if signal is not None else None
        violations = list(stop_rule_violations(levels, atr, level_timeframe))
        for code, text in violations:
            block(code, text)
        if violations:
            action = "WAIT"

    trading = action != "WAIT"
    return {
        "action": action,
        "candidate_direction": direction or "NONE",
        "setup": setup,
        "reasons": (reasons or ["All entry, alignment, and risk checks passed."])
                   + ([setup_reason] if direction else []),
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


def print_plan(symbol, plan):
    """Print the actionable decision, reasons, and levels if qualified."""
    mtf = plan["mtf"]
    log.info("=" * 70)
    log.info(f"ENTRY & RISK ENGINE | {symbol}")
    log.info("=" * 70)
    log.info(f"Decision           : {plan['action']}")
    log.info(f"Candidate Direction: {plan['candidate_direction']}")
    log.info(f"Setup              : {plan['setup'] or 'none recognised'}")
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
        log.info(f"Target 1           : ${risk['target_1']:.2f}")
        log.info(f"Target 2           : ${risk['target_2']:.2f}")
        log.info(f"Risk / Share       : ${risk['risk_per_share']:.2f}")
        log.info(f"Reward / Risk      : {risk['reward_risk_target_2']:.2f} : 1")


def main():
    # Imported here, not at the top: `core.decide` imports THIS module, so a
    # module-level import would be a cycle. This module builds a plan from
    # results and never fetches anything; fetching and deciding is one path and
    # it lives in core/decide.py.
    from core.decide import for_symbol

    symbol = CONFIG["general"]["default_symbol"]
    plan = for_symbol(symbol)
    if plan is None:
        log.info(f"{symbol.upper()}: no decision -- see the warning above.")
        return
    print_plan(symbol, plan)


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "entry_risk")
