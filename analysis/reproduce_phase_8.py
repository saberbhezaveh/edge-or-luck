"""Does the product's engine give the numbers the research gave? Run it and see.

    python analysis/reproduce_phase_8.py            # both candidates, all seven forms
    python analysis/reproduce_phase_8.py --strict    # exit 1 on any disagreement

The engine in `engine/` was rewritten from the research so that a stranger's
trade file could be inspected. This script is the only independent check on that
rewrite: every one of phase 8's seven measured forms is scored twice -- once by
`analysis/candidates.py`, which produced the committed numbers, and once by the
engine, from round trips at prices rather than from a panel of returns.

WHAT IS COMPARED, AND WHAT IS NOT.

The research's headline was a CORRELATION, and a correlation needs a signal
column. A customer's file has no signal column, so the engine has no counterpart
for |r| or its two-way t and does not invent one. What both paths measure is the
TRADED result -- the sign rule's basis points, its clustered standard error, its
two-way t, its LONG/SHORT mirror and its cost -- and those must agree to the
last digit the floating point allows, because disagreement there would mean one
of the two is wrong.

One difference is deliberate and is printed rather than hidden: the research
scored the GROSS result and subtracted cost afterwards; the engine scores the
NET, because that is the only honest thing to put in front of someone who is
about to be told their record passed. Subtracting a constant moves the mean and
not the error, so the engine's t is lower by cost/SE on every form, and the
script prints both so the gap can be read off.
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis import power                                            # noqa: E402
from analysis.candidates import (ORDER, PLANS, _index_of, own_cost_bps,  # noqa: E402
                                 score, subsets)
from analysis.robustness import expected_best_t, sidak_threshold, total_trials  # noqa: E402
from analysis.sweep_report import cluster_test, mirror                # noqa: E402
from core.config import CONFIG                                        # noqa: E402
from engine.checks import to_frame                                    # noqa: E402
from engine.reproduction import MeasuredBpsCost, as_record            # noqa: E402

log = logging.getLogger("analysis.reproduce_phase_8")

RULES = CONFIG["power"]
CLOSE_ENOUGH = 1e-9          # relative; anything worse is a disagreement, not rounding


def _relative(ours, theirs):
    if ours is None or theirs is None:
        return None
    if not np.isfinite(ours) or not np.isfinite(theirs):
        return None
    scale = max(abs(ours), abs(theirs), 1e-12)
    return abs(ours - theirs) / scale


def one_form(rows, reconstructed, signal, outcome, direction, claims, cost_bps,
             window):
    """The same form down both paths, with the differences."""
    theirs = score(rows, "", claims, cost_bps, signal, outcome, direction)
    if theirs is None:
        return None

    record = as_record(rows, signal, outcome, direction, variants_tried=claims)
    model = MeasuredBpsCost(cost_bps, *window)
    frame = to_frame(record, model)

    gross = cluster_test(frame, value="gross_bps")
    net = cluster_test(frame, value="net_bps")
    sides = mirror(frame, column=None, level=None, value="gross_bps")

    def side(name):
        return None if sides.get(name) is None else sides[name]["mean"]

    pairs = {
        # The research's own `n` is the CORRELATION's row count, which is a
        # different quantity and is not what the engine measures. The sign rule's
        # count is the comparable one.
        "trades": (gross["n"], theirs["gross_n"]),
        "gross bps": (gross["mean"], theirs["gross_bps"]),
        "gross t": (gross["cluster_t"], theirs["gross_t"]),
        "net bps": (net["mean"], theirs["net_bps"]),
        "LONG bps": (side("LONG"), theirs["long"]),
        "SHORT bps": (side("SHORT"), theirs["short"]),
    }
    worst = max((_relative(a, b) or 0.0) for a, b in pairs.values())
    return {
        "reconstructed": reconstructed,
        "pairs": pairs,
        "worst": worst,
        "net_t": net["cluster_t"],
        "se": net["se"],
        "cost_bps": cost_bps,
        "trades_unpriced": int((~frame["priced"]).sum()),
    }


def candidate(name, frame, claims, say=log.info):
    plan = PLANS[name]
    _, signal, outcome, _, _ = power.CANDIDATES[_index_of(name)]
    cost_bps = own_cost_bps(name)
    window = (frame["date"].min(), frame["date"].max())
    say("")
    say("=" * 100)
    say(f"{name.upper()}   signal {signal} -> outcome {outcome}, "
        f"{'fade' if plan['direction'] < 0 else 'follow'}, cost {cost_bps:.2f}bp")
    say("=" * 100)
    say(f"{'form':<50}{'quantity':<11}{'research':>14}{'engine':>14}{'relative':>12}")

    worst_overall = 0.0
    for label, rows, reconstructed in subsets(frame, name):
        found = one_form(rows, reconstructed, signal, outcome, plan["direction"],
                         claims, cost_bps, window)
        if found is None:
            say(f"{label:<50}not scorable by either path")
            continue
        worst_overall = max(worst_overall, found["worst"])
        first = True
        for quantity, (ours, theirs) in found["pairs"].items():
            shown = label if first else ""
            first = False
            if ours is None and theirs is None:
                say(f"{shown:<50}{quantity:<11}{'not read':>14}{'not read':>14}{'--':>12}")
                continue
            gap = _relative(ours, theirs)
            say(f"{shown:<50}{quantity:<11}{theirs:>14.6f}{ours:>14.6f}"
                f"{(f'{gap:.2e}' if gap is not None else '--'):>12}")
        note = []
        if found["reconstructed"]:
            note.append("prices RECONSTRUCTED from a demeaned return: the arithmetic "
                        "reproduces, the trade is fictional")
        if found["trades_unpriced"]:
            note.append(f"{found['trades_unpriced']} trades unpriced")
        note.append(f"the engine scores NET: t {found['net_t']:+.2f} against the "
                    f"research's gross t, lower by cost/SE = "
                    f"{found['cost_bps'] / found['se']:.2f}")
        for line in note:
            say(f"{'':<50}-> {line}")
        say("")
    return worst_overall


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--strict", action="store_true",
                        help=f"exit 1 if any quantity differs by more than {CLOSE_ENOUGH:g}")
    arguments = parser.parse_args()
    setup_logging()

    frame = power.panel()
    log.info(f"panel: {len(frame):,} symbol-sessions, {frame['symbol'].nunique()} symbols, "
             f"{frame['date'].nunique():,} sessions, in-sample only")
    claims = total_trials() + RULES["claims_per_candidate"]
    log.info(f"ledger {total_trials()}, so the bar for a run of "
             f"{RULES['claims_per_candidate']} claims is {sidak_threshold(claims):.3f} "
             f"and an empty search of {claims} looks returns {expected_best_t(claims):.3f}")

    worst = max(candidate(name, frame, claims) for name in ORDER)

    log.info("")
    log.info(f"worst relative disagreement across all seven forms: {worst:.2e}")
    if worst <= CLOSE_ENOUGH:
        log.info("Every traded quantity reproduces. The engine is the research's "
                 "arithmetic, reached from prices instead of returns.")
    else:
        log.info("A QUANTITY DOES NOT REPRODUCE. The engine and the research disagree "
                 "by more than floating point explains, and one of them is wrong.")
    log.info("")
    log.info("Not compared, because the product has no counterpart for it: |r| and its "
             "two-way t. A correlation needs a signal column and a submitted trade file "
             "does not have one.")
    log.info("The out-of-sample seal is untouched: power._assert_sealed raises rather "
             "than trusting that.")
    return 1 if (arguments.strict and worst > CLOSE_ENOUGH) else 0


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "reproduce_phase_8")
