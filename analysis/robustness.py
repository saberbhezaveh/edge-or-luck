"""How high a bar does searching raise, and did the answer survive being nudged?

    python analysis/robustness.py

Three guards, and they exist because of what happened on 2026-09-28. Fifty-six
comparisons over two years produced twelve levels clearing |t| >= 2 against a
noise floor of about 2.8 -- and when three more years arrived, all four of the
claims that had been carried forward died, three of them changing sign. The one
with a mechanism and a t of -3.15 came back at +0.61.

Nothing about that was careless. It was the ordinary arithmetic of looking at a
lot of things at once, and the only defence is to make the looking expensive on
paper:

**Every search is written down, and the count is cumulative.** `record_trial`
appends to `docs/trials-ledger.md`. The count that matters is not how many
combinations one script tried this afternoon; it is how many have ever been
tried against this data, across sessions, by anyone. A per-run count resets
every time somebody opens a terminal, which is exactly the accounting a
hopeful person would choose.

**The bar rises with the count.** With k independent looks, the best of them
clears |t| = 2 by luck alone almost always once k is large. `sidak_threshold`
gives the t a single result must clear for the *family* of k to stay at the
stated error rate, and `expected_best_t` says what the luckiest of k would look
like if nothing were there at all. Both climb slowly -- which is the point:
twenty trials is not twenty times worse than one, but it is not free either.

**A result that only exists at one setting is not a result.** `sensitivity`
asks whether the best setting's neighbours are also good. A real effect is a
plateau; an artefact is a spike, and a spike is what a grid search returns when
it is fitting noise.

`deflated_sharpe` is the same idea in the form the literature states it (Bailey
and Lopez de Prado): a Sharpe ratio discounted for how many strategies were
tried, how much they varied, and how non-normal the returns were. It is here
for when there is a Sharpe to deflate; today there is not, because the
portfolio simulation has not been built and the per-trade mean is what we
measure.
"""
import argparse
import logging
import sys
from math import e, log, sqrt
from pathlib import Path
from statistics import NormalDist

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG, project_path               # noqa: E402
# core.timestamps imports pandas, and the only thing in this file that needs
# a timestamp is the ledger line written at the bottom of `record_trial`.
# The inspection engine calls the arithmetic above and has to run in a
# browser, so the import happens where it is used instead of at module load.
# See docs/browser-port-decision.md.

log = logging.getLogger("analysis.robustness")

RULES = CONFIG["robustness"]
EULER = 0.5772156649015329          # Euler-Mascheroni, in the expected-maximum formula
NORMAL = NormalDist()
SIDES = 2                           # every test here is two-sided: a sign flip is also news


def ledger_path():
    return project_path(RULES["ledger"])


def trials():
    """Every search ever recorded, oldest first, as (combinations, line) pairs."""
    path = ledger_path()
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        if not line.startswith("| 20"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        try:
            rows.append((int(cells[1]), line))
        except (IndexError, ValueError):
            continue
    return rows


def total_trials():
    """How many combinations have EVER been tried against this data.

    Cumulative on purpose. A count that resets when a script exits is the
    accounting a hopeful person would choose, and it is the reason a search can
    be run twenty times and reported as one.
    """
    return sum(count for count, _ in trials())


def record_trial(what, combinations, best=None, note="", at=None):
    """Append one search to the ledger. Call it whether or not anything was found."""
    from db.provenance import git_state

    commit, dirty, _, _ = git_state()
    path = ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(
            "# Trials ledger\n\n"
            "Every search ever run against this data, and how many combinations it\n"
            "tried. Append-only, by hand and by `analysis/robustness.py`. The count is\n"
            "cumulative across sessions on purpose: the bar a finding must clear rises\n"
            "with how much has been looked at in total, not with how much one afternoon\n"
            "looked at. A search that found nothing still belongs here -- leaving it out\n"
            "is how twenty trials get reported as one.\n\n"
            "| when (UTC) | combinations | best seen | commit | what was searched |\n"
            "|---|---|---|---|---|\n")
    from core.timestamps import now, utc

    mark = f"{commit[:12] if commit else 'no-git'}{'+dirty' if dirty else ''}"
    shown = "—" if best is None else f"{best:+.3f}"
    with path.open("a") as ledger:
        ledger.write(f"| {utc(at or now())} | {int(combinations)} | {shown} | {mark} | "
                     f"{what}{(' — ' + note) if note else ''} |\n")
    log.info(f"trial recorded: {what} ({combinations} combinations); "
             f"{total_trials()} tried in total so far")


# The two-sided critical value the configured alpha implies, so an interval
# printed anywhere in the project and a bar cleared here mean the same thing.
# It lives beside alpha rather than being written as 1.96 in four files.
CONFIDENCE = NORMAL.inv_cdf(1 - RULES["alpha"] / SIDES)


def sidak_threshold(trials_run, alpha=None):
    """The |t| one result must clear so that k looks together keep error rate `alpha`.

    Sidak rather than Bonferroni: exact when the looks are independent, and only
    a little optimistic when they are not. Our looks are certainly not
    independent -- overlapping cells of the same trades -- so this is a floor on
    the bar, not the bar itself.
    """
    alpha = RULES["alpha"] if alpha is None else alpha
    trials_run = max(int(trials_run), 1)
    per_test = 1 - (1 - alpha) ** (1 / trials_run)
    return NORMAL.inv_cdf(1 - per_test / SIDES)


def expected_best_t(trials_run):
    """What the luckiest of k looks would score if nothing at all were there.

    The expected maximum of k independent standard normals. Any result that does
    not beat this is exactly what an empty search returns.
    """
    trials_run = max(int(trials_run), SIDES)
    return ((1 - EULER) * NORMAL.inv_cdf(1 - 1 / trials_run)
            + EULER * NORMAL.inv_cdf(1 - 1 / (trials_run * e)))


def deflated_sharpe(sharpe, observations, trials_run, spread, skew=0.0, kurtosis=3.0):
    """Bailey and Lopez de Prado's deflated Sharpe: P(the skill is real).

    `sharpe` and `spread` are per-observation, not annualised -- annualising
    both would cancel, but mixing them silently would not. `spread` is the
    standard deviation of the Sharpe ratios ACROSS the trials; without it there
    is nothing to deflate by, so it is required rather than guessed.
    """
    if observations < SIDES or spread is None or spread <= 0:
        return None
    benchmark = spread * expected_best_t(trials_run)
    variance = 1 - skew * sharpe + (kurtosis - 1) / 4 * sharpe ** 2
    if variance <= 0:                      # extreme skew/kurtosis; the formula says nothing
        return None
    return NORMAL.cdf((sharpe - benchmark) * sqrt(observations - 1) / sqrt(variance))


def sensitivity(scores, tolerance=None, at=None):
    """Is a setting a plateau or a spike?

    `scores` maps a parameter value to the statistic it produced, in the
    parameter's own order. A real effect degrades gently either side of the
    setting in question; an artefact of fitting noise stands alone, with
    ordinary neighbours.

    Judges the best setting by default, or the one named by `at`. That argument
    exists because the first version only ever judged the line's maximum, and a
    caller asking about a different cell was told about the maximum instead —
    which reads as an answer and is not one.
    """
    tolerance = RULES["plateau_tolerance"] if tolerance is None else tolerance
    items = list(scores.items())
    if len(items) < 3:
        return None
    values = [value for _, value in items]
    keys = [key for key, _ in items]
    if at is not None and at in keys:
        where = keys.index(at)
        best = values[where]
    else:
        best = max(values)
        where = values.index(best)
    sides = [values[where - 1]] if where else []
    sides += [values[where + 1]] if where + 1 < len(values) else []
    neighbours = sum(sides) / len(sides)
    plateau = (sum(1 for value in values if value >= best * tolerance) / len(values)
               if best > 0 else None)
    # `best` is whatever was judged -- the line's maximum, or the named setting.
    return {
        "best_at": items[where][0],
        "best": best,
        "neighbours": neighbours,
        "neighbour_share": (neighbours / best) if best > 0 else None,
        "plateau_share": plateau,
        "is_spike": (neighbours < best * tolerance) if best > 0 else None,
    }


def required_effect(error, trials_run=None, alpha=None):
    """The smallest effect worth coding, given this error and how much was looked at.

    `verdict` answers "is this number real" after the fact. This answers the same
    question before it, which is the cheaper order: an effect below
    `sidak_threshold(k) * SE` cannot clear the bar however the test comes out, so
    the hypothesis is dead on paper and costs nothing to kill there.

    `error` is the standard error the candidate's own test would have, which is a
    property of the data's correlation structure and NOT of the effect -- so it
    can be measured before the effect is known, and `analysis/power.py` does.
    """
    if error is None or not error > 0:
        return float("nan")
    return sidak_threshold(total_trials() if trials_run is None else trials_run, alpha) * error


def effective_n(spread, error):
    """How many independent observations an error is worth: (sd / SE)^2.

    Useful as a sanity check with a number beside it rather than a feeling. It can
    legitimately exceed the row count when within-cluster correlation is negative,
    so a surprising value is a prompt to bootstrap, not proof of a bug -- that
    distinction cost an hour on 2026-10-07.
    """
    if not error or not error > 0 or spread is None:
        return float("nan")
    return (spread / error) ** 2


def verdict(statistic, trials_run=None, alpha=None):
    """Everything a single number needs said about it, given how much was looked at."""
    trials_run = total_trials() if trials_run is None else trials_run
    bar = sidak_threshold(trials_run, alpha)
    luck = expected_best_t(trials_run)
    return {
        "trials": trials_run,
        "t": statistic,
        "sidak_bar": bar,
        "expected_best_by_luck": luck,
        "clears_sidak": abs(statistic) >= bar,
        "beats_luck": abs(statistic) >= luck,
    }


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="How high a bar has the searching raised?")
    parser.add_argument("--t", type=float, default=None, help="a statistic to judge")
    parser.add_argument("--record", default=None, help="what was searched")
    parser.add_argument("--combinations", type=int, default=None)
    parser.add_argument("--best", type=float, default=None)
    arguments = parser.parse_args()
    setup_logging()

    if arguments.record:
        if not arguments.combinations:
            log.error("--record needs --combinations; a search with no count is not recorded")
            return
        record_trial(arguments.record, arguments.combinations, arguments.best)

    rows = trials()
    log.info("=" * 78)
    log.info(f"TRIALS EVER RUN AGAINST THIS DATA: {total_trials():,} "
             f"in {len(rows)} recorded search(es)")
    log.info("=" * 78)
    for _, line in rows:
        log.info(f"  {line}")
    if not rows:
        log.info("  none recorded — which is either true or a gap in the record")

    count = max(total_trials(), 1)
    log.info("")
    log.info(f"At {count:,} trials and alpha {RULES['alpha']}:")
    log.info(f"  a single result must clear |t| >= {sidak_threshold(count):.2f}  (Sidak)")
    log.info(f"  pure noise would hand back a best of about |t| = {expected_best_t(count):.2f}")
    log.info("Both are floors: the looks overlap, so the real bar is higher than Sidak's.")

    if arguments.t is not None:
        answer = verdict(arguments.t)
        log.info("")
        log.info(f"t = {arguments.t:+.2f}: "
                 f"{'clears' if answer['clears_sidak'] else 'does NOT clear'} the Sidak bar, "
                 f"{'beats' if answer['beats_luck'] else 'does NOT beat'} what luck alone gives")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "robustness")
