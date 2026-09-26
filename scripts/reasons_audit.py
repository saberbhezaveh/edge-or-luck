"""Which of the Risk Engine's refusals the test suite actually produces.

    PYTHONPATH=scripts python -m pytest -q -p reasons_audit

An unrun branch is where a bug hides in plain sight. The intraday day-type bug
lived in one: the rule was tested, its input was wrong, and nothing exercised
the path that would have shown it. Grepping the tests for a refusal's wording
gives false negatives -- the test asserts on a fragment, not the sentence -- so
this measures instead of guessing, by wrapping evaluate_trade for one whole run
and writing down every reason it returns.

Run it after adding a rule. A rule that never appears in the output is a rule
nothing has ever run.
"""
import atexit
import json
import sys
from pathlib import Path

SEEN = set()
OUTPUT = Path("logs/refusals_exercised.json")


def pytest_configure(config):
    sys.path.insert(0, ".")
    import analysis.risk_engine as engine

    original = engine.evaluate_trade

    def wrapped(*args, **kwargs):
        decision = original(*args, **kwargs)
        for reason in decision.get("reasons", []):
            SEEN.add(reason[:80])
        return decision

    engine.evaluate_trade = wrapped
    atexit.register(_write)


def _write():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(sorted(SEEN), indent=2), "utf-8")
    print(f"\n{len(SEEN)} distinct Risk Engine refusals exercised -> {OUTPUT}")
