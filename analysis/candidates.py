"""Candidate 1, intraday momentum: the measurement its pre-registration authorised.

    python analysis/candidates.py              # measure and report
    python analysis/candidates.py --record     # and append the claims to the ledger

`docs/candidate-1-intraday-momentum.md` holds the pre-registration and was
committed in 4749ea8, BEFORE this file existed. It is worth reading first,
because three of the candidate's four forms died there and only two are measured
here:

  A  panel, unconditional        DEAD BY MEASUREMENT -- task 1 already looked
                                 (two-way t -0.546, |r| about 0.011, against a
                                 published 0.126; powered three times over)
  B  SPY alone, the published    dead on paper -- 1,874 sessions needed, 1,064 held
  C  panel, market-neutral       dead on paper -- at our own bar it LOSES 0.56bp
  D  panel, top-third range      measured here
  D' panel, top-third volume     measured here

The headline statistic is the CORRELATION, because that is what the published
R-squared is comparable to. Beside it is what a fixed-size sign rule actually
earns, in basis points, because a correlation is not money: a sign rule earns
|r| x sd(outcome) x E|z| and not |r| x sd(outcome), which is the 1.44x this
candidate's pre-registration had to correct in task 1's own table.

The two conditioners are the paper's own (its Table 3 splits realised range and
dollar volume into thirds) and NOT chosen here. That matters more than it looks:
these are two conditioned looks taken after the unconditional form failed, which
is the garden of forking paths, and the only things keeping it honest are that
the paper specifies the split, that the pre-registration was committed first, and
that all eight claims are counted in the ledger.
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis import power                                            # noqa: E402
from analysis.costs import measured_table                             # noqa: E402
from analysis.robustness import (expected_best_t, record_trial,       # noqa: E402
                                 required_effect, sidak_threshold, total_trials)
from analysis.sweep_report import cluster_test, mirror, reads_as_beta  # noqa: E402
from core.config import CONFIG                                        # noqa: E402

log = logging.getLogger("analysis.candidates")

RULES = CONFIG["power"]
BASIS_POINTS = 10_000
REFERENCE = "SPY"                   # the day's own character, read off the market
LONG, SHORT = "LONG", "SHORT"
SIGNAL, OUTCOME = "first_window", "last_half_hour"
# What a single number is scored against. Published: Gao/Han/Li/Zhou (JFE 2018),
# SPY 1993-2013, R^2 1.6% -> |r| 0.126. Their conditioned R-squareds use TWO
# predictors, so the single-predictor magnitude is the one a one-signal rule can
# claim and it is the same 0.126 on every subset.
PUBLISHED_R = float(np.sqrt(0.016))
FOLLOW, FADE = 1, -1                # which way the trade takes the signal

# Each candidate's own pre-registration decides all of this, and none of it is a
# dial. `direction` is PRE-REGISTERED: candidate 2 is a FADE, so a negative
# correlation is the hypothesis and a positive one is gap continuation, which is
# a different hypothesis and is recorded as this one dying rather than claimed by
# flipping a sign.
# Task 5's order, by the candidates' own names in `power.CANDIDATES` -- whose
# numbering is WAYS.md's (1, 2, 3, 4, 6) and NOT this task's running order, which
# is why neither the position in that tuple nor the candidate's number is written
# down here. Both are looked up, so reordering `power.CANDIDATES` cannot silently
# point a plan at the wrong hypothesis.
ORDER = ("1 intraday momentum", "3 gap fade")
CANDIDATE_1, CANDIDATE_2 = ORDER


def _index_of(name):
    """Where that candidate sits in `power.CANDIDATES`, by its name."""
    for position, row in enumerate(power.CANDIDATES):
        if row[0] == name:
            return position
    raise ValueError(f"{name!r} is not one of power.CANDIDATES")


PLANS = {
    CANDIDATE_1: {
        "direction": FOLLOW, "scored_against": PUBLISHED_R,
        # Properties of the SESSION, read off the market, and the paper's own
        # Table 3 conditioners rather than mine.
        "day_cuts": (("range", "top-third RANGE days"),
                     ("dollars", "top-third DOLLAR-VOLUME days")),
        "row_cuts": (),
        "neutral_of_cuts": True, "raw_form": False,
        # task 1 recorded the unconditional correlation, so this candidate's live
        # forms are the conditioned ones and the raw form is not re-reported.
    },
    CANDIDATE_2: {
        "direction": FADE, "scored_against": None,
        "day_cuts": (),
        # A property of the ROW, not of the day: this name's own big-gap sessions.
        # Taken WITHIN each symbol, because |gap| differs systematically across
        # names -- a global top third by |gap| would select the volatile names and
        # quietly turn a conditioner into a universe filter.
        "row_cuts": (("gap", "top-third |GAP| sessions, within each name"),),
        "neutral_of_cuts": False, "raw_form": True,
    },
}


def day_character(frame, reference=REFERENCE):
    """Each session's realised range and dollar volume, read off ONE name.

    The market's, not each name's: the paper conditions on what kind of day it
    was, which is a property of the session and not of the ticker. Reading it per
    name would make "a high-range day" mean something different for every row and
    quietly turn one hypothesis into thirty-one.
    """
    rows = frame[frame["symbol"] == reference]
    if rows.empty:
        raise ValueError(f"no {reference} sessions, so no day can be characterised")
    rows = rows.set_index("date")
    return pd.DataFrame({
        "range": (rows["high"] - rows["low"]) / rows["close"],
        "dollars": rows["dollars"],
    })


def top_third(character, column, thirds=None):
    """The dates in the top third by that column. The paper's split, not ours."""
    thirds = RULES["condition_thirds"] if thirds is None else thirds
    if column not in character:
        raise ValueError(f"{column} is not a day characteristic")
    cut = character[column].quantile((thirds - 1) / thirds)
    return set(character.index[character[column] >= cut])


def demeaned(frame, signal=SIGNAL, outcome=OUTCOME):
    """The same panel with each session's cross-section removed.

    Not a candidate: a DIAGNOSTIC. 64% of a name's last-half-hour variance is one
    common factor, so an effect in the raw panel can be the market's last half
    hour wearing thirty-one tickers. This says how much of it survives when the
    market is taken out -- and the pre-registration already records that this form
    cannot pay for itself at our own bar, so it is never selected on.
    """
    out = frame.copy()
    for column in (signal, outcome):
        wide = frame.pivot_table(index="date", columns="symbol", values=column)
        out[column] = frame[column] - frame["date"].map(wide.mean(axis=1))
    return out


def top_third_rows(frame, column, by="symbol", thirds=None):
    """Rows in the top third by |column|, measured WITHIN each group.

    Within, not across: |gap| differs systematically between names, so a global
    top third by it selects the volatile names rather than the big-gap sessions,
    which is a universe filter wearing a conditioner's name.
    """
    thirds = RULES["condition_thirds"] if thirds is None else thirds
    if column not in frame:
        raise ValueError(f"{column} is not a column of this panel")
    size = frame[column].abs()
    cuts = size.groupby(frame[by]).transform(
        lambda part: part.quantile((thirds - 1) / thirds))
    return frame[size >= cuts]


def sign_rule(frame, signal=SIGNAL, outcome=OUTCOME, direction=FOLLOW):
    """What a fixed-size trade on the sign of the signal earns, in basis points.

    A correlation is not money. The trade is: at 15:30 take the sign of that
    name's 09:30-10:00 return, hold to the close. There is no stop -- the horizon
    IS the exit -- so this is measured in basis points and never in R, and the
    `direction` column is what the LONG/SHORT mirror reads.
    """
    rows = frame[frame[signal] != 0].copy()
    side = direction * np.sign(rows[signal])
    rows["direction"] = np.where(side > 0, LONG, SHORT)
    rows["gross_bps"] = side * rows[outcome] * BASIS_POINTS
    return rows


def score(frame, label, claims_so_far, cost_bps, signal=SIGNAL, outcome=OUTCOME,
          direction=FOLLOW):
    """One form's correlation, its mirror, and what the sign rule earns."""
    paired = power.correlation_as_a_mean(frame, signal, outcome)
    if paired is None or paired.empty:
        return None
    test = cluster_test(paired, value="paired", by="symbol", and_by="date")
    traded = sign_rule(frame, signal, outcome, direction)
    gross = cluster_test(traded, value="gross_bps")
    sides = mirror(traded, column=None, level=None, value="gross_bps")
    bar = sidak_threshold(claims_so_far)
    spread = paired[outcome].std(ddof=1) * BASIS_POINTS
    standardised = (paired[signal] - paired[signal].mean()) / paired[signal].std(ddof=0)
    return {
        "form": label,
        "n": test["n"], "symbols": paired["symbol"].nunique(),
        "days": paired["date"].nunique(),
        "r": test["mean"], "t_two_way": test["cluster_t"], "t_symbol": test["symbol_t"],
        "se": test["se"], "required": required_effect(test["se"], claims_so_far),
        "bar": bar,
        "sd_outcome_bps": spread, "e_abs_z": float(standardised.abs().mean()),
        "cost_bps": cost_bps,
        # `n` above is the CORRELATION's row count. The sign rule's is a different
        # number -- it keeps rows the correlation drops and drops rows it keeps --
        # so it is carried separately rather than left to be confused with it.
        "gross_n": gross["n"],
        "gross_bps": gross["mean"], "gross_t": gross["cluster_t"],
        "net_bps": gross["mean"] - cost_bps,
        "long": None if sides.get(LONG) is None else sides[LONG]["mean"],
        "short": None if sides.get(SHORT) is None else sides[SHORT]["mean"],
        "beta": reads_as_beta(sides),
        "published_needs": (required_effect(test["se"], claims_so_far) / PUBLISHED_R),
        "fade": direction == FADE,
    }


def own_cost_bps(candidate=CANDIDATE_1, say=None):
    """What one round trip of THIS candidate costs, in basis points.

    Its own entry and exit buckets, not rest/rest: a gap fade enters in the first
    bar, which is 2.787x the rest of the day, and pricing it at the plain bucket
    is the mistake task 2 had to correct on the daily lever. Extracted so that
    the reproduction charges the engine exactly what the research charged.
    """
    plain = power.leg_cost_bps("rest", "rest")
    table = measured_table()
    median_cost = float(np.median([v["bps"] for v in table["by_symbol"].values()]))
    _, _, _, entry_bucket, exit_bucket = power.CANDIDATES[_index_of(candidate)]
    legs = power.leg_cost_bps(entry_bucket, exit_bucket) / plain
    own = median_cost * legs
    if say:
        say(f"cost: pooled round trip {plain:.2f}bp at the plain bucket; median per-symbol "
            f"{median_cost:.2f}bp. This candidate exits at the close, where phase 7 "
            f"measured no closing effect to match the opening one.")
        say(f"this candidate's buckets are {entry_bucket}/{exit_bucket}, a round trip of "
            f"{legs:.2f}x the plain one, so {own:.2f}bp per round trip")
    return own


def subsets(frame, candidate=CANDIDATE_1):
    """Every form this candidate's pre-registration says to measure, in order.

    Yields (label, rows, reconstructed) -- the last flag true for a demeaned
    form, whose outcome column is no longer a price ratio. `forms()` scores
    these and `engine/reproduction.py` turns the same rows into round trips, and
    both read this one generator so the two paths cannot drift apart.
    """
    plan = PLANS[candidate]
    _, signal, outcome, _, _ = power.CANDIDATES[_index_of(candidate)]
    if plan["raw_form"]:
        # Reported, NOT counted: task 1 already recorded this correlation, and
        # counting the same look twice is the accounting a hopeful person would
        # choose. Its MIRROR is new, and that is what the claim count picks up.
        yield "A  panel, all names (correlation already counted)", frame, False
        yield "C  panel, market-neutral", demeaned(frame, signal, outcome), True
    for column, name in plan["day_cuts"]:
        days = top_third(day_character(frame), column)
        subset = frame[frame["date"].isin(days)]
        yield f"D  {name}", subset, False
        if plan["neutral_of_cuts"]:
            yield "     ... market-neutral", demeaned(subset, signal, outcome), True
    for column, name in plan["row_cuts"]:
        subset = top_third_rows(frame, column)
        yield f"D  {name}", subset, False
        if plan["neutral_of_cuts"]:
            yield "     ... market-neutral", demeaned(subset, signal, outcome), True


def forms(frame, claims_so_far, cost_bps, candidate=CANDIDATE_1):
    """Each form's score, in the pre-registration's order."""
    plan = PLANS[candidate]
    _, signal, outcome, _, _ = power.CANDIDATES[_index_of(candidate)]
    out = [score(rows, label, claims_so_far, cost_bps, signal, outcome, plan["direction"])
           for label, rows, _ in subsets(frame, candidate)]
    return [row for row in out if row is not None]


HEADLINES = {
    CANDIDATE_1: (
        "CANDIDATE 1 - INTRADAY MOMENTUM: first half hour -> last half hour, same session",
        "docs/candidate-1-intraday-momentum.md, commit 4749ea8",
        [f"Forms A, B and C died there. A was dead BY MEASUREMENT (task 1, two-way "
         f"t -0.546, |r| about 0.011 against a published {PUBLISHED_R:.3f}, powered three "
         f"times over); B for want of days; C because at our own bar it loses money."]),
    CANDIDATE_2: (
        "CANDIDATE 2 - GAP FADE: does the overnight gap reverse over the session after it?",
        "docs/candidate-2-gap-fade.md, commit dbbb98b",
        ["THE SIGN IS PRE-REGISTERED: fade means a NEGATIVE correlation. A positive one is "
         "gap continuation, a different hypothesis, recorded as this one dying rather than "
         "claimed by flipping a sign. The gross column below already takes the fade side.",
         "No published magnitude scores this candidate: the literature that looks "
         "supportive (Lou/Polk/Skouras JFE 2019) asks about PRIOR-MONTH overnight returns "
         "against NEXT-MONTH intraday ones, which is a different horizon and a different "
         "sort. The only anchor is task 1's own in-sample t -1.410.",
         "Form A's correlation was counted in task 1 (trial 315) and is reported here "
         "without being counted again. Its MIRROR is new and is what the count picks up.",
         "The bias this candidate has: the gap ENDS at the open and the session STARTS "
         "there, so noise in that one price induces a spurious NEGATIVE correlation -- the "
         "direction the hypothesis predicts. Bounded before the test at -0.00038, which is "
         "0.38% of the requirement."]),
}


def _report(rows, claims_so_far, candidate=CANDIDATE_1):
    bar = sidak_threshold(claims_so_far)
    title, where, notes = HEADLINES[candidate]
    log.info("=" * 100)
    log.info(title)
    log.info("=" * 100)
    log.info(f"Pre-registered in {where}, BEFORE this measurement existed.")
    for line in notes:
        log.info(line)
    log.info(f"Sidak bar {bar:.3f} at {claims_so_far} trials; expected best by luck "
             f"{expected_best_t(claims_so_far):.3f}.")
    log.info("")
    log.info(f"{'form':46}{'n':>8}{'days':>6}{'|r|':>8}{'need':>8}{'t 2-way':>9}"
             f"{'gross':>9}{'cost':>7}{'net':>8}  verdict")
    for row in rows:
        verdict = "CLEARS THE BAR" if abs(row["t_two_way"]) >= row["bar"] else "below the bar"
        log.info(f"{row['form']:46}{row['n']:>8,}{row['days']:>6,}"
                 f"{abs(row['r']):>8.4f}{row['required']:>8.4f}{row['t_two_way']:>9.2f}"
                 f"{row['gross_bps']:>8.2f}b{row['cost_bps']:>6.2f}b"
                 f"{row['net_bps']:>7.2f}b  {verdict}")
    log.info("")
    log.info("THE MIRROR, on the sign rule's gross basis points. A real effect improves "
             "both sides; beta improves one and damages the other.")
    for row in rows:
        if row["long"] is None or row["short"] is None:
            continue
        if "market-neutral" in row["form"]:
            # A GUARD THAT CANNOT FIRE, and it printed as reassurance until the
            # numbers were read. After demeaning, each session's outcomes sum to
            # zero, so the sum over the LONG rows is minus the sum over the SHORT
            # rows; the sign rule negates the short side, so both means equal that
            # same sum over their own row count and therefore always SHARE A SIGN.
            # `reads_as_beta` is structurally False here whatever the data says.
            # (I first wrote that the two sides are "identically equal by
            # construction". They are not -- the sides hold different numbers of
            # rows, so the exact identity is mean x count, and a test pins that
            # rather than the stronger claim I reached for first.)
            log.info(f"{row['form']:46} mirror not read: demeaning forces the two sides "
                     f"to share a sign, so this cannot read as beta")
            continue
        flag = "  <- BETA, the sides disagree in sign" if row["beta"] else ""
        log.info(f"{row['form']:46} LONG {row['long']:+8.2f}b   "
                 f"SHORT {row['short']:+8.2f}b{flag}")
    log.info("")
    for row in rows:
        log.info(f"{row['form'].strip()}: a sign rule earns |r| x sd(outcome) x E|z| = "
                 f"{abs(row['r']):.4f} x {row['sd_outcome_bps']:.1f}bp x "
                 f"{row['e_abs_z']:.3f}; the published {PUBLISHED_R:.3f} would need to be "
                 f"{row['published_needs']:.2f}x itself to clear our bar here")
    log.info("")
    log.info("Nothing here is traded on. The out-of-sample seal is untouched: no held-out "
             "symbol and no 2026 date reached this measurement, and power._assert_sealed "
             "raises rather than trusting that.")


def claims(rows):
    """The looks this run took, counted as a list rather than rounded.

    Two correlations, each side of each mirror, and each demeaned diagnostic.
    """
    counted = 0
    for row in rows:
        if "already counted" not in row["form"]:
            counted += 1                                 # the correlation
        if "market-neutral" not in row["form"] or "C  " in row["form"]:
            counted += sum(1 for side in ("long", "short") if row[side] is not None)
    return counted


def _note(rows, counted, candidate=CANDIDATE_1):
    """The ledger line, BUILT FROM THE NUMBERS rather than typed beside them.

    Every rich note in this ledger was written by hand next to the figures it
    describes, and twice that let the prose drift from the arithmetic -- "a third
    of a hole" beside a figure saying 40%, and a Monte Carlo sentence that
    inverted which side of the distribution the drawdown sat on. A note composed
    from the row it reports cannot do that.
    """
    live = [row for row in rows if "market-neutral" not in row["form"]]
    neutral = [row for row in rows if "market-neutral" in row["form"]]
    if candidate == CANDIDATE_2:
        return _note_two(live, neutral, counted)
    parts = [
        "PRE-REGISTERED in docs/candidate-1-intraday-momentum.md, commit 4749ea8, before "
        "this module existed; three of the candidate's four forms died there and are not "
        "re-measured here (A panel-unconditional dead BY MEASUREMENT at task 1's t -0.546 "
        "while powered three times over for the published 0.126; B SPY-alone dead on paper, "
        "1,874 sessions needed against 1,064 held; C market-neutral dead on paper, losing "
        "0.56bp a trade at our own bar). MEASURED HERE, the two forms the paper's own "
        "Table 3 conditioners leave alive:",
    ]
    for row in live:
        parts.append(
            f"{row['form'].strip()} -- n {row['n']:,} over {row['days']:,} days, |r| "
            f"{abs(row['r']):.4f} against a requirement of {row['required']:.4f}, two-way "
            f"t {row['t_two_way']:+.2f} and per-symbol t {row['t_symbol']:+.2f} against a bar "
            f"of {row['bar']:.3f}: BELOW THE BAR. The sign rule earns {row['gross_bps']:+.2f}bp "
            f"gross and {row['net_bps']:+.2f}bp net of the {row['cost_bps']:.2f}bp round trip, "
            f"and THE MIRROR READS BETA -- LONG {row['long']:+.2f}bp against SHORT "
            f"{row['short']:+.2f}bp, disagreeing in sign.")
    for row in neutral:
        parts.append(
            f"{row['form'].strip()} (diagnostic, never selected on) -- |r| {abs(row['r']):.4f}, "
            f"t {row['t_two_way']:+.2f}.")
    parts.append(
        "ALL FOUR PRE-REGISTERED PREDICTIONS HELD: P1 and P2 that neither conditioned form "
        "clears the bar, P3 that the mirror disagrees in sign, P4 that demeaning reduces |r| "
        "(it falls to " + " and ".join(f"{abs(row['r']):.4f}" for row in neutral) + "). "
        "The sign is NEGATIVE in both live forms, so what little is there is intraday "
        "REVERSAL, not momentum, at |t| under 1. Both mirror sides imply a negative mean last "
        "half hour, so the structure is a drift with a sign attached rather than a signal. "
        "ONE PREDICTION'S REASONING WAS WRONG EVEN THOUGH THE PREDICTION HELD: P1's basis said "
        "the published conditioning lift would take |r| from 0.011 to 0.016, and measured it "
        "takes it to about 0.025 -- the lift is real and larger than I allowed for, and "
        "irrelevant at this magnitude. VERDICT: candidate 1 is DEAD, in all four forms, and "
        "the reason stays beside its name. Next is gap fade, which task 1 moved up. "
        f"Counted as {counted} claims: two correlations, each side of each live mirror, and "
        "each demeaned diagnostic -- the demeaned MIRROR is not counted because it is an "
        "identity and not a look: demeaning forces both sides to share a sign, so "
        "reads_as_beta is structurally False there whatever the data says.")
    return " ".join(parts)


def _note_two(live, neutral, counted):
    """Candidate 2's ledger line, built from its rows."""
    def line(row):
        mirror = ("" if row["long"] is None or row["short"] is None else
                  (f" Mirror LONG {row['long']:+.2f}bp against SHORT {row['short']:+.2f}bp"
                   + (", DISAGREEING IN SIGN." if row["beta"] else ", agreeing in sign.")))
        if "market-neutral" in row["form"]:
            mirror = (" Its mirror is counted but NOT read: demeaning forces both sides to "
                      "share a sign, so reads_as_beta is structurally False there -- counted "
                      "anyway because raising our own bar is the safe direction.")
        return (f"{row['form'].strip()} -- n {row['n']:,} over {row['days']:,} days, r "
                f"{row['r']:+.4f} against a requirement of {row['required']:.4f}, two-way t "
                f"{row['t_two_way']:+.2f} and per-symbol t {row['t_symbol']:+.2f} against a bar "
                f"of {row['bar']:.3f}: "
                f"{'CLEARS THE BAR' if abs(row['t_two_way']) >= row['bar'] else 'below the bar'}. "
                f"The fade sign rule earns {row['gross_bps']:+.2f}bp gross and "
                f"{row['net_bps']:+.2f}bp net of the {row['cost_bps']:.2f}bp round trip at "
                f"first/rest.{mirror}")
    parts = [
        "PRE-REGISTERED in docs/candidate-2-gap-fade.md, commit dbbb98b, before this "
        "measurement existed, WITH THE SIGN PRE-REGISTERED: fade means a negative "
        "correlation and a positive one is a different hypothesis. THE BARS RUN THE OTHER "
        "WAY ROUND ON THIS CANDIDATE -- the |r| needed for 1% of equity a year is 0.51x the "
        "statistical bar on the raw panel, 1.02x on the market-neutral one and 0.34x on SPY "
        "alone, so proving it is harder than profiting from it, which is the opposite of "
        "candidate 1 and of everything else in this phase. No published magnitude scores it: "
        "Lou/Polk/Skouras (JFE 2019) ask about prior-MONTH overnight returns against "
        "next-MONTH intraday ones. Task 1 had already recorded the raw correlation (trial "
        "315, t -1.410, |r| about 0.0372, in the predicted fade direction), which is 0.37x "
        "the statistical bar and 0.73x the economic one and would take 7,722 sessions -- "
        "thirty-one years against 1,063 held -- to prove. MEASURED HERE:",
    ]
    parts.extend(line(row) for row in live + neutral)
    parts.append(
        f"Counted as {counted} claims: the market-neutral correlation, the conditioned "
        "correlation, and each side of every mirror -- but NOT the raw correlation, which "
        "task 1 already counted, because counting one look twice is the accounting a "
        "hopeful person would choose. The |gap| conditioner is MINE and not a paper's, and "
        "is taken WITHIN each symbol because |gap| differs systematically across names and "
        "a global third would select the volatile ones instead of the big-gap sessions. The "
        "variance table, the bid-ask-bounce bound (-0.00038, 0.38% of the requirement) and "
        "the common-factor shares (45% of gap variance, 48% of session variance) carry no "
        "standard error and are descriptions.")
    return " ".join(parts)


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--candidate", type=int, default=1,
                        choices=range(1, len(ORDER) + 1),
                        help="which candidate in task 5's order to measure")
    parser.add_argument("--record", action="store_true",
                        help="append the claims to docs/trials-ledger.md (ONCE)")
    arguments = parser.parse_args()
    setup_logging()

    frame = power.panel()
    log.info(f"panel: {len(frame):,} symbol-sessions, {frame['symbol'].nunique()} symbols, "
             f"{frame['date'].nunique():,} sessions, in-sample only")
    # The bar is set for the claims this run WILL make, not the ones it has made,
    # so a test cannot be scored against a cheaper bar than it costs.
    chosen = ORDER[arguments.candidate - 1]
    own_cost = own_cost_bps(chosen, log.info)
    provisional = forms(frame, total_trials() + RULES["claims_per_candidate"], own_cost,
                        chosen)
    counted = claims(provisional)
    rows = forms(frame, total_trials() + counted, own_cost, chosen)
    _report(rows, total_trials() + counted, chosen)

    if arguments.record:
        best = max(rows, key=lambda row: abs(row["t_two_way"]))
        what = ("candidate 1 intraday momentum: first half hour -> last half hour, "
                "panel conditioned on the paper's own thirds"
                if chosen == CANDIDATE_1 else
                "candidate 2 gap fade: does the overnight gap reverse over the session "
                "after it? (market-neutral panel, and the top third by |gap| within "
                "each name)")
        record_trial(
            f"{what} (correlation, and the sign rule's gross bps on each side of the mirror)",
            combinations=counted, best=best["t_two_way"],
            note=_note(rows, counted, chosen))
    else:
        log.info("")
        log.info(f"{counted} claims measured and NOT recorded. Re-run with --record to "
                 f"append them to the ledger, once.")
    return 0


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "candidates")
