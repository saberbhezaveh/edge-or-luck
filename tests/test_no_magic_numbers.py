"""Every tunable number lives in config.toml, and stays there.

Scans the source of technical/ (indicator periods, thresholds, score points),
analysis/ (risk limits, weights, entry rules), brains/ (whatever a brain
weighs its own answer with) and strategies/ (each setup's geometry) with the
Python parser, not
with regular expressions, and fails on any numeric literal that is neither
trivial, benign by its position, nor listed in DEFINITIONAL with a reason.

Benign by position -- these never encode a trading decision:
  * the digits argument of round()
  * a string repeated for a log separator, e.g. "=" * 70
  * a slice or a list index, e.g. text[:160], periods[-2]

A new threshold written straight into the code fails this test. The fix is to
put it in config.toml; DEFINITIONAL is only for numbers that are part of a
definition and would be wrong to tune.
"""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCANNED = ["technical", "analysis", "brains", "strategies"]

TRIVIAL = {0, 1, 100}          # identity, and the percent / score scale (with its minus sign)

DEFINITIONAL = {
    ("technical/market_structure.py", 2): "both swing sides agree: +1 + +1",
    ("technical/momentum.py", 50): "the midline of RSI's 0..100 scale, and RSI of a flat tape",
    ("technical/volume.py", 50): "the midline of MFI's 0..100 scale, and MFI of a window with no flow",
    ("technical/volume.py", 3): "typical price = (high + low + close) / 3",
    ("technical/vwap_support.py", 3): "typical price = (high + low + close) / 3",
    ("technical/volatility.py", 5): "bar length in minutes, used only to recognise a 5Min index",
    ("technical/volatility.py", 15): "bar length in minutes, used only to recognise a 15Min index",
    ("technical/volatility.py", 60): "minutes per hour / seconds per minute",
    ("technical/volatility.py", 240): "bar length in minutes, used only to recognise a 4H index",
    ("technical/volatility.py", 3): "fewest bars from which a spacing can be measured",
    ("technical/volatility.py", 0.5): "timeframe recognition tolerance, in minutes",
    ("technical/volatility.py", 0.1): "timeframe recognition tolerance, as a share of the bar",
    ("analysis/backtester.py", 4): "decimal places a cost is kept to; a cent is coarser than the cost",
    ("analysis/costs.py", 10_000): "basis points per unit",
    ("analysis/power.py", 10_000): "basis points per unit",
    ("analysis/candidates.py", 10_000): "basis points per unit",
    ("analysis/stopping.py", 10_000): "basis points per unit",
    ("analysis/stopping.py", 252): "sessions in the market's own year, definitional",
    ("analysis/stopping.py", 2): "a standard error falls as one over the square root of n, "
                                 "so the sessions needed scale as the ratio of effects SQUARED",
    # The same argument walk_forward's 126/252 are here for: this is a PUBLISHED
    # magnitude (Gao/Han/Li/Zhou, JFE 2018, SPY R-squared 1.6%) frozen in
    # docs/candidate-1-intraday-momentum.md and committed before the code. In
    # config it could change without a commit, which is the whole guard -- a
    # pre-registered number that can be edited silently is not pre-registered.
    ("analysis/candidates.py", 0.016): "the published R-squared this candidate is "
                                       "scored against, frozen in "
                                       "docs/candidate-1-intraday-momentum.md",
    # Not tunables: the two tolerances that decide whether two paths produced the
    # SAME number. A tolerance in config could be loosened until a disagreement
    # passed, which is the one direction this file exists to prevent.
    ("analysis/reproduce_phase_8.py", 1e-9): "the float-equality tolerance between "
                                            "two code paths computing one quantity",
    ("analysis/reproduce_phase_8.py", 1e-12): "the floor under the scale a relative "
                                              "difference is taken against, so that "
                                              "two zeros do not divide",
    ("analysis/power.py", 60): "minutes per hour, in the clock arithmetic",
    ("analysis/power.py", 2): "the mid is half a spread from each side",
    ("analysis/power.py", 3): "fewest points a correlation can be measured from",
    ("analysis/costs.py", 2): "the midpoint is half a spread from each side",
    ("analysis/costs.py", 0.5): "the square root of the square-root law",
    ("analysis/stress.py", 2): "two closes is the fewest a gap or a daily move can be measured from",
    ("analysis/monte_carlo.py", 0.05): "the 5th, 50th and 95th of a reported band, the same alpha the rest of the project uses",
    ("analysis/monte_carlo.py", 0.5): "the 5th, 50th and 95th of a reported band, the same alpha the rest of the project uses",
    ("analysis/monte_carlo.py", 0.95): "the 5th, 50th and 95th of a reported band, the same alpha the rest of the project uses",
    ("analysis/metrics.py", 0.5): "the S-squared-over-two of the Sharpe's own variance",
    ("analysis/metrics.py", 1e-12): "the floor below which a daily standard deviation is rounding error, not a market",
    ("analysis/metrics.py", 2): "the square in a variance, and the fewest returns a spread can be measured from",
    ("analysis/metrics.py", 365.25): "days in a year including the leap one, for annualising",
    ("analysis/portfolio.py", 0.01): "a cent, the tolerance the books have to balance within",
    ("analysis/portfolio.py", 365.25): "days in a year including the leap one, for annualising",
    ("analysis/portfolio.py", 1e-9): "a guard against dividing by a zero-length history",
    ("analysis/walk_forward.py", 126): "the pre-registered window geometry, frozen in docs/walk-forward.md; in config it could change without a commit, which is the whole guard",
    ("analysis/walk_forward.py", 252): "the pre-registered window geometry, frozen in docs/walk-forward.md; in config it could change without a commit, which is the whole guard",
    ("analysis/reprice.py", 10): "how many names to name in one line of log",
    ("analysis/reprice.py", 0.9): "the ninetieth percentile, a description of a tail and not a threshold",
    ("analysis/calibration.py", 2): "two bands are the fewest a difference can be taken between",
    ("analysis/calibration.py", 0.01): "mtf_score is recorded to two places, so a reconstruction "
                                       "checked against it allows one unit in the last place",
    ("analysis/calibration.py", 10): "the claims this measurement adds to the ledger: five "
                                    "band means, the gap between the ends, that gap on each "
                                    "mirror side, and the two label means",
    ("analysis/survivorship.py", 5): "the comparisons this bound adds to the ledger: "
                                     "two half-means, the gap, and the gap on each mirror side",
    ("analysis/costs.py", 6): "decimal places a US equity price is quoted in; Rule 612's finest increment is $0.0001, so six is exact and then some",
    ("analysis/backtest_sweep.py", 3600): "seconds per hour, for printing an estimate",
    ("analysis/sweep_report.py", 3): "two points are a line; a direction needs a third",
    ("analysis/clustering.py", 3): "two points are a line; a side of the book needs a third before it has a shape worth clustering",
    ("analysis/structure_search.py", 60): "seconds per minute, for printing an elapsed time",
    ("analysis/robustness.py", 0.5772156649015329): "Euler-Mascheroni, a constant of the expected-maximum formula",
    ("analysis/structure_search.py", 12): "the pre-registered grid itself, frozen in docs/structure-search.md; in config it could change without a commit, which is the whole guard",
    ("analysis/structure_search.py", 24): "the pre-registered grid itself, frozen in docs/structure-search.md; in config it could change without a commit, which is the whole guard",
    ("analysis/structure_search.py", 48): "the pre-registered grid itself, frozen in docs/structure-search.md; in config it could change without a commit, which is the whole guard",
    ("analysis/structure_search.py", 78): "the pre-registered grid itself, frozen in docs/structure-search.md; in config it could change without a commit, which is the whole guard",
    ("analysis/structure_search.py", 156): "the pre-registered grid itself, frozen in docs/structure-search.md; in config it could change without a commit, which is the whole guard",
    ("analysis/structure_search.py", 390): "the pre-registered grid itself, frozen in docs/structure-search.md; in config it could change without a commit, which is the whole guard",
    ("analysis/structure_search.py", 0.75): "the pre-registered grid itself, frozen in docs/structure-search.md; in config it could change without a commit, which is the whole guard",
    ("analysis/structure_search.py", 1.5): "the pre-registered grid itself, frozen in docs/structure-search.md; in config it could change without a commit, which is the whole guard",
    ("analysis/structure_search.py", 2.0): "the pre-registered grid itself, frozen in docs/structure-search.md; in config it could change without a commit, which is the whole guard",
    ("analysis/structure_search.py", 3.0): "the pre-registered grid itself, frozen in docs/structure-search.md; in config it could change without a commit, which is the whole guard",
    ("analysis/robustness.py", 2): "a two-sided test, and the square in the deflated-Sharpe variance",
    ("analysis/robustness.py", 3): "fewest settings that can have a shape: a peak needs a side each way",
    ("analysis/robustness.py", 3.0): "the kurtosis of a normal distribution, the null the formula deflates against",
    ("analysis/robustness.py", 4): "the divisor of the kurtosis term, as Bailey and Lopez de Prado state it",
    ("analysis/sweep_report.py", 2): "halves: earlier and later",
    ("analysis/clustering.py", 2): "squaring a sum of residuals, and the fact that a grouping with fewer than two groups has no spread to measure",
    ("analysis/backtest_sweep.py", 60): "seconds per minute, for printing an elapsed time",
    ("analysis/backtester.py", 2): "a round trip pays commission on two legs",
    ("analysis/fundamental.py", 30): "HTTP timeout for SEC requests, in seconds",
    ("analysis/breadth.py", 2): "two closes are the fewest from which a change can exist",
    ("analysis/correlation.py", 2): "two of anything are the fewest that can be correlated",
    ("brains/regime.py", 0.5): "half of the members is the point where a count says nothing",
    ("brains/regime.py", 2.0): "maps a 0..1 share onto -1..+1 evidence: 2s - 1",
}


def _parents(tree):
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    return parents


def _benign(node, parents):
    child, parent = node, parents.get(node)
    while isinstance(parent, ast.UnaryOp):                 # -2, -1.0
        child, parent = parent, parents.get(parent)
    if isinstance(parent, ast.Call) and getattr(parent.func, "id", None) == "round" and child in parent.args[1:]:
        return True
    if isinstance(parent, ast.keyword) and parent.arg == "ndigits":
        return True
    if isinstance(parent, ast.Slice):
        return True
    if isinstance(parent, ast.Subscript) and parent.slice is child:
        return True
    if isinstance(parent, ast.BinOp) and isinstance(parent.op, ast.Mult):
        other = parent.right if parent.left is child else parent.left
        if isinstance(other, ast.Constant) and isinstance(other.value, str):
            return True
    return False


def numeric_literals(source, filename="<source>"):
    """(line, value) for every non-trivial, non-benign number in the source."""
    tree = ast.parse(source, filename)
    parents = _parents(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            if abs(node.value) in TRIVIAL or _benign(node, parents):
                continue
            yield node.lineno, node.value


def scanned_files():
    return sorted(path for folder in SCANNED for path in (ROOT / folder).glob("*.py"))


def all_literals():
    for path in scanned_files():
        relative = path.relative_to(ROOT).as_posix()
        lines = path.read_text().splitlines()
        for lineno, value in numeric_literals(path.read_text(), relative):
            yield relative, lineno, value, lines[lineno - 1].strip()


# ---------------------------------------------------------------- the rule

def test_no_tunable_number_is_written_into_the_code():
    offenders = [
        f"{file}:{line}  {value!r}  ->  {text}"
        for file, line, value, text in all_literals()
        if (file, value) not in DEFINITIONAL
    ]
    assert not offenders, (
        "Numbers written straight into the code. Put each one in config.toml, "
        "or, if it is part of a definition, add it to DEFINITIONAL with a reason:\n  "
        + "\n  ".join(offenders)
    )


def test_every_definitional_exception_is_still_used():
    """A stale entry would quietly allow the same number to come back as a tunable."""
    used = {(file, value) for file, _, value, _ in all_literals()}
    stale = sorted(set(DEFINITIONAL) - used, key=str)
    assert not stale, f"remove these from DEFINITIONAL, they no longer occur: {stale}"


def test_every_exception_explains_itself():
    assert all(len(reason) > 15 for reason in DEFINITIONAL.values())


def test_the_scan_covers_every_engine_and_every_analysis_module():
    names = {path.relative_to(ROOT).as_posix() for path in scanned_files()}
    for required in ["technical/price_action.py", "technical/momentum.py", "technical/trend.py",
                     "analysis/risk_engine.py", "analysis/entry_risk.py", "analysis/mtf_alignment.py"]:
        assert required in names


# ---------------------------------------------------------------- the scanner has teeth

@pytest.mark.parametrize("snippet,expected", [
    ("df['Doji'] = body_to_range <= 0.10", [0.10]),
    ("score += np.where(rsi > 70, 20, -20)", [70, 20, 20]),
    ("stop = entry - 1.5 * atr", [1.5]),
    ("max_risk = equity * 0.005", [0.005]),
    ("window = df['close'].rolling(20).mean()", [20]),
])
def test_the_scanner_catches_a_hard_coded_threshold(snippet, expected):
    assert sorted(value for _, value in numeric_literals(snippet)) == sorted(expected)


@pytest.mark.parametrize("snippet", [
    "x = round(value, 2)",
    "log.info('=' * 70)",
    "reason = str(error)[:160]",
    "slow = periods[-2]",
    "df['yesterday'] = df['close'].shift(1)",
    "score = score.clip(-100, 100)",
])
def test_the_scanner_ignores_benign_numbers(snippet):
    assert list(numeric_literals(snippet)) == []
