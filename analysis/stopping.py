"""The stopping rule: when does this project stop looking for an edge?

    python analysis/stopping.py        # apply the rule to every candidate measured

Phase 8 task 6. The rule is CODE and not prose on purpose: a rule written down as
a paragraph gets reinterpreted the first time it is inconvenient, and the first
inconvenient case has already arrived (candidate 2, whose numbers are attractive
and whose statistics are not). `docs/stopping-rule.md` is the argument; this file
is the rule, and it is applied to the candidates' OWN measurements rather than to
figures transcribed into it.

TWO AXES, not one, and separating them is this module's whole contribution.

  EVIDENCE -- what the data says about this candidate:
    `nothing`  |t| below `expected_best_t(k)`: below what the luckiest of k looks
               scores when nothing at all is there. Not "short of the bar" --
               short of what an EMPTY SEARCH returns.
    `noted`    between that and `sidak_threshold(k)`. Recorded, never acted on.
    `alive`    at or above the bar on BOTH the two-way and the per-symbol test,
               with the mirror agreeing in sign, and net positive after the
               measured cost. All four, because each is blind to what the others
               catch.

  POWER GAP -- a property of the SAMPLE, true whether or not any effect exists:
    is there a range of effect sizes that would be worth having and that this
    data could never prove? That happens when the economic threshold sits BELOW
    the statistical one, and it says nothing about whether the effect is real.

I called candidate 2 "unprovable" as though that were a third verdict. It is not:
its evidence state is `nothing` (|t| 1.39 against a luck floor of 2.946) and it
separately HAS a power gap. Conflating the two turns "our test was too weak to
settle a range we care about" into "there is probably something there", which is
the single most expensive mistake available to a project at this stage.
"""
import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.robustness import (expected_best_t, sidak_threshold,  # noqa: E402
                                 total_trials)
from core.config import CONFIG                                      # noqa: E402

log = logging.getLogger("analysis.stopping")

RULES = CONFIG["stopping"]
RISK = CONFIG["risk"]
BASIS_POINTS = 10_000
SESSIONS_PER_YEAR = 252
NOTHING, NOTED, ALIVE = "nothing", "noted", "alive"


def evidence(two_way_t, symbol_t, mirror_agrees, net_bps, trials=None):
    """What the data says: `nothing`, `noted` or `alive`.

    `alive` needs all four conditions. The two t tests because each is blind to
    what the other catches -- four hundred trades in one symbol can carry the
    aggregate, and one vote each can bury an effect that only lives in the liquid
    names. The mirror because the first thing that looks like an edge is market
    direction wearing a label, three times over in this project. And a positive
    net because an effect can be real, significant and worth nothing.
    """
    trials = total_trials() if trials is None else trials
    if two_way_t is None:
        return NOTHING
    bar, luck = sidak_threshold(trials), expected_best_t(trials)
    if abs(two_way_t) < luck:
        return NOTHING
    cleared = (abs(two_way_t) >= bar
               and symbol_t is not None and abs(symbol_t) >= bar
               and bool(mirror_agrees)
               and net_bps is not None and net_bps > 0)
    return ALIVE if cleared else NOTED


def signals_per_day(n, days):
    """How often this form fires, read off its own sample rather than assumed."""
    if not days:
        return 0.0
    return n / days


def needed_net_bps(n, days, target=None):
    """What one trade must KEEP, in basis points of its own notional, for a form
    firing this often to earn the benchmark under our own caps.

    The economic question whole, and in the unit it is asked in: if you take
    `trades` positions a year, each at `max_position_pct` of equity, and each
    keeps x bps, the year earns trades * max_position_pct * x. Set that equal to
    the benchmark and solve for x.

    Derived end to end: the firing rate comes from the form's own n and days, the
    position size and the trade cap from the Risk Engine's config, and the target
    from the benchmark gate G2 is already defined against. Nothing here is a
    number chosen for this task -- and, as docs/economic-bar-without-r.md sets
    out, NO STOP APPEARS IN IT. The stop entered only through the unit the
    research quoted its own figures in.

    NaN when the form does not fire often enough for a rate to be read.
    """
    target = RULES["benchmark_annual_return"] if target is None else target
    per_day = min(signals_per_day(n, days), RISK["overtrading"]["max_trades_per_day"])
    if per_day <= 0:
        return float("nan")
    trades = per_day * SESSIONS_PER_YEAR
    return target / (trades * RISK["max_position_pct"]) * BASIS_POINTS


def economic_threshold(per_r_bps, cost_bps, n, days, target=None):
    """The same bar divided into R and raised by the cost -- for the GROSS R
    figures the research quotes, which is what this module compares it against.

    Unchanged in value, deliberately: `reproduce_phase_8.py --strict` is the gate
    on the task that split this function in two. **The engine must not use it.**
    A net measurement compared against this bar is charged its cost twice, which
    is what engine/checks.py did until 1 November 2026 -- see section 3 of
    docs/economic-bar-without-r.md.
    """
    if not per_r_bps or per_r_bps <= 0:
        return float("nan")
    return (needed_net_bps(n, days, target) + cost_bps) / per_r_bps


def power_gap(required_r, economic_r, days_held, obtainable=None):
    """Is there a range worth having that this sample could never prove?

    Returns None when there is no gap -- when the statistical bar is the easier
    of the two, which is the comfortable case: anything we can afford to trade,
    we can also prove. A gap is NOT evidence of an effect.
    """
    obtainable = RULES["obtainable_in_sample_sessions"] if obtainable is None else obtainable
    if required_r is None or economic_r is None:
        return None
    if not (economic_r < required_r):
        return None
    needed = days_held * (required_r / economic_r) ** 2
    return {
        "worth_having_from": economic_r, "unprovable_below": required_r,
        "sessions_needed": needed, "sessions_obtainable": obtainable,
        "closable": needed <= obtainable,
        "short_by": needed / obtainable if obtainable else float("inf"),
    }


def binding_bar(required_r, economic_r):
    """The smallest effect that is BOTH provable and worth the benchmark.

    Which is `max` of the two bars, and the reason this exists is that I got it
    backwards while reading candidate 3's output. I had labelled "no power gap"
    as the comfortable case and "a gap" as the problem, and then wrote a throwaway
    line calling the no-gap forms "dead on paper" and the gapped ones alive. BOTH
    cases contain effects that are provable and worth having -- everything at or
    above this bar. What the gap tells you is only WHICH bar binds and whether
    there is a blind spot beneath it. The question of whether a candidate can win
    at all is a different one, and it is this bar against what anyone has ever
    measured for that kind of quantity.
    """
    if required_r is None or economic_r is None:
        return None
    return max(required_r, economic_r)


def dead_on_paper(required_r, economic_r, published_r):
    """Is the smallest worthwhile, provable effect larger than any ever published?

    `published_r` is the largest magnitude the literature reports for a comparable
    quantity, and the comparability is the caller's problem to declare -- an
    approximate anchor across different predictor windows is still worth more than
    no anchor, provided the approximation is written down beside it.

    None when there is no published anchor at all, which is NOT the same as alive:
    candidate 2 had no anchor and was tested anyway, on the grounds that an
    unanchored hypothesis is unjudged rather than refuted.
    """
    bar = binding_bar(required_r, economic_r)
    if bar is None or not published_r:
        return None
    return {"binding_bar": bar, "published": published_r,
            "times_published": bar / published_r, "dead": bar > published_r}


def state(row, trials=None):
    """One measured form, classified on both axes."""
    per_r = (row.get("sd_outcome_bps") or 0) * (row.get("e_abs_z") or 0)
    economic = economic_threshold(per_r, row.get("cost_bps"), row.get("n"), row.get("days"))
    return {
        "form": row.get("form"),
        "evidence": evidence(row.get("t_two_way"), row.get("t_symbol"),
                             row.get("beta") is False, row.get("net_bps"), trials),
        "observed_r": abs(row.get("r") or 0.0),
        "required_r": row.get("required"),
        "economic_r": economic,
        "net_bps": row.get("net_bps"),
        "gap": power_gap(row.get("required"), economic, row.get("days") or 0),
    }


def should_stop(states):
    """The decision, and the sentence that justifies it.

    One rule: we continue only on EVIDENCE. A power gap never justifies
    continuing -- it justifies recording a condition under which the question
    could be reopened, with the data factor named so nobody has to guess later.
    """
    alive = [one for one in states if one["evidence"] == ALIVE]
    noted = [one for one in states if one["evidence"] == NOTED]
    gaps = [one for one in states if one["gap"] is not None]
    if alive:
        return False, (f"{len(alive)} form(s) cleared every condition: "
                       f"{', '.join(one['form'].strip() for one in alive)}. The seal may be "
                       f"opened ONCE, on those forms only.")
    reason = ("no form cleared the bar on both tests with the mirror agreeing and a positive "
              "net, so there is nothing to continue on. ")
    if noted:
        reason += (f"{len(noted)} form(s) sit between luck and the bar and are recorded, not "
                   f"acted on. ")
    if gaps:
        closable = [one for one in gaps if one["gap"]["closable"]]
        reason += (f"{len(gaps)} form(s) have a POWER GAP -- a range of effect sizes worth "
                   f"having that this sample could not have proven. "
                   + (f"{len(closable)} of them is closable with obtainable history."
                      if closable else
                      "None is closable with the most history the vendor has, so the gap is a "
                      "reopening condition for a wider universe and not a reason to keep "
                      "looking here."))
    return True, reason


def _report(states, trials):
    log.info("=" * 100)
    log.info("THE STOPPING RULE, applied")
    log.info("=" * 100)
    log.info(f"At {trials} trials the bar is {sidak_threshold(trials):.3f} and an EMPTY search "
             f"of {trials} looks returns {expected_best_t(trials):.3f} from luck alone.")
    log.info(f"The economic floor is the benchmark G2 is already defined against: "
             f"{100 * RULES['benchmark_annual_return']:.2f}% a year (SPY at this account's own "
             f"exposure, rest in T-bills). Not a number chosen for this rule.")
    log.info("")
    log.info(f"{'form':46}{'|r|':>8}{'stat bar':>10}{'econ bar':>10}{'net':>9}  evidence")
    for one in states:
        log.info(f"{one['form'][:45]:46}{one['observed_r']:>8.4f}"
                 f"{one['required_r']:>10.4f}{one['economic_r']:>10.4f}"
                 f"{one['net_bps']:>8.2f}b  {one['evidence'].upper()}")
    log.info("")
    for one in states:
        gap = one["gap"]
        if gap is None:
            log.info(f"{one['form'].strip()}: no power gap -- the statistical bar is the easier "
                     f"of the two, so anything affordable here was also provable.")
            continue
        verdict = "CLOSABLE" if gap["closable"] else f"short by {gap['short_by']:.1f}x"
        # A CLOSABLE gap does NOT mean more history would validate the candidate.
        # It means that IF an effect worth the benchmark existed, enough history
        # would let us see it. The effect actually observed can still be far
        # below the economic threshold, in which case closing the gap changes
        # nothing about this candidate -- and that is the reading this line
        # exists to prevent, because "closable" looks like hope.
        reach = (f" The observed |r| {one['observed_r']:.4f} is "
                 f"{one['observed_r'] / gap['worth_having_from']:.2f}x the economic "
                 f"threshold, so closing the gap "
                 + ("would still not make THIS estimate worth the benchmark."
                    if one["observed_r"] < gap["worth_having_from"]
                    else "would put this estimate inside the provable range."))
        log.info(f"{one['form'].strip()}: POWER GAP between |r| {gap['worth_having_from']:.4f} "
                 f"(worth the benchmark) and {gap['unprovable_below']:.4f} (provable). Closing "
                 f"it needs {gap['sessions_needed']:,.0f} sessions against "
                 f"{gap['sessions_obtainable']:,} obtainable -- {verdict}.{reach}")
    stop, why = should_stop(states)
    log.info("")
    log.info(f"DECISION: {'STOP' if stop else 'CONTINUE'} -- {why}")
    log.info("")
    log.info("And what stopping means, so it is not reinterpreted later: no further candidate "
             "is written for this arena, the out-of-sample seal stays shut, and what remains is "
             "the measuring apparatus -- the risk engine, the portfolio simulator, the measured "
             "cost model, the seal, the ledger and the report. That is not a small output.")


def main():
    from core.logging_setup import setup_logging
    import numpy as np

    from analysis import candidates, power
    from analysis.costs import measured_table

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    arguments = parser.parse_args()
    setup_logging()

    frame = power.panel()
    trials = total_trials()
    states = []
    for name in candidates.ORDER:
        index = candidates._index_of(name)
        _, _, _, entry, exit_bucket = power.CANDIDATES[index]
        legs = (power.leg_cost_bps(entry, exit_bucket)
                / power.leg_cost_bps("rest", "rest"))
        table = measured_table()
        cost = float(np.median([v["bps"] for v in table["by_symbol"].values()])) * legs
        # Re-reading a result already in the ledger is the SAME look, not a new
        # one: no trial is recorded here and the count is untouched.
        for row in candidates.forms(frame, trials, cost, name):
            states.append(state(row, trials))
    _report(states, trials)
    return 0


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "stopping")
