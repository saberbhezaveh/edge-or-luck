"""What importing the inspection engine is allowed to drag in behind it.

The engine deliberately writes no arithmetic of its own: it calls the same
functions the research was measured with. That is principle two and it is worth
keeping. The cost of it is that the engine inherits the research's import graph,
and the research imports a broker client.

Measured 18 October 2026, before the fix below: importing `engine.checks`
imported `alpaca`, `requests`, `websockets`, `pydantic` and `dotenv` -- the
live-trading path -- because `analysis.sweep_report` took one `Path` constant
from `analysis.backtest_sweep`. Tens of megabytes, and a broker SDK in the
dependency list of a page that is meant to run in a stranger's browser without
a network request.

So this file is a boundary, not a check of behaviour. It runs in a fresh
interpreter, because by the time the rest of the suite has run almost
everything is already in `sys.modules` and nothing would be noticed.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

ENGINE = ("engine.checks", "engine.gates", "engine.render", "engine.record",
          "engine.pairing", "engine.mapping", "engine.sheet", "engine.costs",
          "engine.markets.us_equity", "engine.markets.futures",
          "engine.markets.betting", "engine.markets.prediction")

# A broker client, an HTTP stack and a websocket library have no part in
# arithmetic over a file somebody uploaded. If one of these comes back, an
# import somewhere reached for a constant and took a subtree with it.
FORBIDDEN = ("alpaca", "requests", "websockets", "pydantic", "pydantic_core",
             "dotenv", "urllib3", "certifi", "idna", "charset_normalizer",
             "chardet", "annotated_types", "typing_inspection",
             # Added by p4c, 19 October 2026. numpy and pandas were here for 32
             # lines of standard deviation, mean, square root and grouping.
             # Those moved to analysis/clustering.py and engine/table.py, and a
             # browser now fetches the Pyodide core alone. If one comes back,
             # the page gets heavier by a scientific stack and nobody notices
             # until the first load.
             "numpy", "pandas", "pyarrow", "dateutil", "pytz")

PROBE = """
import importlib, json, sys
before = set(sys.modules)
for name in {names!r}:
    importlib.import_module(name)
print(json.dumps(sorted({{n.split('.')[0] for n in set(sys.modules) - before}})))
"""


def imported_by_the_engine():
    out = subprocess.run([sys.executable, "-c", PROBE.format(names=list(ENGINE))],
                         cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]
    return set(json.loads(out.stdout.strip().splitlines()[-1]))


@pytest.mark.parametrize("banned", FORBIDDEN)
def test_the_engine_does_not_import_the_live_trading_stack(banned):
    assert banned not in imported_by_the_engine(), (
        "importing the engine now imports {!r}. Something reached across for a "
        "constant or a helper and brought its whole module in. Move the thing "
        "it needed into a leaf module instead of widening this list."
        .format(banned))


def test_the_path_constant_that_caused_it_still_lives_in_a_leaf():
    """analysis.paths is the leaf. If SWEEP_DIR moves back next to the
    backtester, the import that this whole file exists for comes back with it."""
    out = subprocess.run(
        [sys.executable, "-c",
         "import importlib, json, sys;"
         "before=set(sys.modules);"
         "importlib.import_module('analysis.paths');"
         "print(json.dumps(sorted({n.split('.')[0] for n in set(sys.modules)-before})))"],
        cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]
    pulled = set(json.loads(out.stdout.strip().splitlines()[-1]))
    for banned in FORBIDDEN:
        assert banned not in pulled, (banned, sorted(pulled))


def test_what_is_left_is_only_the_arithmetic_and_what_reads_the_config():
    """A record of what a browser port has to carry, so that the next thing
    added to it is added on purpose. After p4c the list is: the project's own
    three packages, and the TOML reader the config needs -- which is stdlib
    from Python 3.11 and a shim below it. Nothing else."""
    allowed = {"engine", "analysis", "core", "tomli", "tomllib"}
    surplus = {name for name in imported_by_the_engine()
               if name not in allowed and not name.startswith("_")
               and name not in sys.stdlib_module_names}
    assert not surplus, (
        "new third-party imports in the engine's graph: {}. If they belong, add "
        "them here on purpose and say what they cost a browser.".format(sorted(surplus)))
