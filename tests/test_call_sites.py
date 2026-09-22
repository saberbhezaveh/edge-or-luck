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
