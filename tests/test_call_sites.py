"""Every caller of analyze_timeframe says which timeframe it is and passes the daily bars.

Without the timeframe the volatility engine has to guess the annualisation;
without the daily bars the 52-week levels are NaN. Four entry points -- the
live universe scan among them -- silently dropped both after the day-based
levels were added. Callers should go through analysis.mtf_technical.analyze_timeframes.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [p for folder in ("analysis", "technical", "data", "db", "core", "scripts")
           for p in (ROOT / folder).rglob("*.py") if "legacy" not in p.parts]


def calls_to(name):
    for path in SOURCES:
        tree = ast.parse(path.read_text(), str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                callee = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", None)
                if callee == name:
                    yield path.relative_to(ROOT).as_posix(), node


def test_analyze_timeframe_always_gets_its_timeframe_and_daily_bars():
    offenders = []
    for where, call in calls_to("analyze_timeframe"):
        keywords = {kw.arg for kw in call.keywords}
        has_timeframe = len(call.args) >= 2 or "timeframe" in keywords
        has_daily = "daily" in keywords or len(call.args) >= 3
        if not (has_timeframe and has_daily):
            offenders.append(f"{where}:{call.lineno}")
    assert not offenders, f"analyze_timeframe called without timeframe and daily bars at: {offenders}"


def test_the_guard_sees_the_callers():
    assert len(list(calls_to("analyze_timeframe"))) >= 3


# ---------------------------------------------------------------- the one path
#
# A backtest is evidence about the live system only if it IS the live system
# with different bars. The decision functions were already shared; what drifted
# was the plumbing, into four versions of "which bars were complete at this
# moment" and two different answers to "what if a timeframe is missing". The
# fix is one path, `core/decide.py` -- and a single path holds only as long as
# nothing is allowed to go around it, which is what these tests are.
#
# Every exemption below is an exemption WITH A REASON, like DEFINITIONAL in
# tests/test_no_magic_numbers.py. A new name in one of these lists should have
# to be argued for.

THE_ONE_PATH = "core/decide.py"

ALLOWED = {
    # The plan builder itself. Only the one path may turn results into a plan.
    "build_entry_risk_plan": {THE_ONE_PATH},
    # ... and only the one path, plus the plan builder's own default when a
    # caller hands it results without an alignment (same function, so it cannot
    # disagree -- it is a convenience, not a second route). The alignment CLI
    # used to be here too; it now reads the alignment off the plan instead,
    # because a report that recomputes what it reports on can disagree with it.
    "build_mtf_alignment": {THE_ONE_PATH, "analysis/entry_risk.py"},
    # The engines. mtf_technical owns the function and its own CLI prints one;
    # market_regime asks a different question -- the market's state from one
    # daily frame -- and is not a trade decision.
    "analyze_timeframe": {THE_ONE_PATH, "analysis/mtf_technical.py",
                          "analysis/market_regime.py"},
    # The multi-timeframe wrapper SKIPS a timeframe it has no bars for, which is
    # the policy the one path exists to replace: it slices first, so nothing
    # empty ever reaches the skip. Tests may call it directly; production may
    # not, because then the skip is reachable again.
    "analyze_timeframes": {THE_ONE_PATH},
}


def test_nothing_goes_around_the_one_decision_path():
    offenders = []
    for name, allowed in ALLOWED.items():
        for where, call in calls_to(name):
            if where not in allowed:
                offenders.append(f"{where}:{call.lineno} calls {name}()")
    assert not offenders, (
        "these call the decision path's own functions directly instead of going "
        f"through {THE_ONE_PATH}, which is how a backtest stops being evidence "
        f"about the live system: {offenders}")


def test_the_one_path_really_is_on_the_path():
    # A guard that passes because the thing it guards has been renamed away is
    # worse than no guard. Each name must still be called somewhere.
    for name in ALLOWED:
        assert list(calls_to(name)), f"nothing calls {name}() any more; fix this guard"


def test_the_one_path_builds_the_plan():
    callers = {where for where, _ in calls_to("build_entry_risk_plan")}
    assert callers == {THE_ONE_PATH}
