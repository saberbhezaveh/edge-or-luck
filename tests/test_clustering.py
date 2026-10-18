"""The clustered error on plain sequences, and the pandas quirks it inherited.

`analysis.clustering` is the research's arithmetic lifted out of
`analysis.sweep_report` so that it carries no numpy and no pandas. Lifting it
meant writing out, by hand, two behaviours that pandas had been providing
silently. Both are pinned here, because both look like bugs to a reader who
does not know they are load-bearing, and both change published numbers.
"""
import json
import math
import subprocess
import sys
from pathlib import Path

from analysis.clustering import cluster_stats, cluster_variance, two_way_variance

ROOT = Path(__file__).resolve().parents[1]


def test_nothing_to_measure_is_not_a_measurement_of_nothing():
    assert cluster_stats([]) is None


def test_a_row_with_no_symbol_leaves_that_grouping_but_not_the_two_way_key():
    """pandas drops a row whose group key is missing from `groupby`, and the
    research's two-way key was built with `astype(str)`, which turns a missing
    key into the text "nan" and keeps the row. So one row can be outside the
    symbol variance and inside the two-way one. It is inconsistent; it is what
    was measured; changing it moves numbers that have been published."""
    values = [1.0, 2.0, 3.0, 4.0]
    names = ["A", "A", "B", None]
    days = ["d1", "d2", "d1", "d2"]

    told = cluster_stats(values, names, days)
    assert told["clusters"] == 2, "the row with no symbol is not a cluster"
    assert told["n"] == 4, "and it is still one of the values"

    # the same row, inside the two-way key
    pair = two_way_variance(values, names, days)
    assert pair == max(cluster_variance(values, names)
                       + cluster_variance(values, days)
                       - cluster_variance(values, ["A|d1", "A|d2", "B|d1", "nan|d2"]),
                       0.0)


def test_one_group_is_not_enough_to_cluster_on_and_the_other_dimension_is_used():
    values = [1.0, 2.0, 3.0, 4.0]
    one_name = ["A"] * 4
    days = ["d1", "d1", "d2", "d2"]
    told = cluster_stats(values, one_name, days)
    assert math.isnan(told["se_by"]), "one symbol has no spread between symbols"
    assert not math.isnan(told["se_and_by"])
    assert told["se"] == told["se_and_by"], "the two-way falls back to the one that ran"


def test_a_missing_column_is_not_the_same_as_an_empty_one():
    values = [1.0, 2.0, 3.0]
    told = cluster_stats(values, None, ["d1", "d2", "d3"])
    assert told["clusters"] == 0
    assert math.isnan(told["symbol_t"])
    assert not math.isnan(told["se_and_by"])


def test_the_two_way_error_can_come_out_undefined_and_is_not_papered_over():
    """Name variance plus day variance minus their intersection can go
    negative; it is clipped at zero, and a zero error is not a huge t."""
    values = [1.0, 1.0, 1.0, 1.0]
    told = cluster_stats(values, ["A", "A", "B", "B"], ["d1", "d2", "d1", "d2"])
    assert told["se"] == 0.0 or math.isnan(told["se"])
    assert math.isnan(told["cluster_t"])


def test_the_module_carries_no_numpy_and_no_pandas():
    """The whole point of the move. Checked in a fresh interpreter, because by
    the time this suite runs they are both in sys.modules already."""
    out = subprocess.run(
        [sys.executable, "-c",
         "import importlib, json, sys;"
         "before=set(sys.modules);"
         "importlib.import_module('analysis.clustering');"
         "print(json.dumps(sorted({n.split('.')[0] for n in set(sys.modules)-before})))"],
        cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]
    pulled = set(json.loads(out.stdout.strip().splitlines()[-1]))
    for banned in ("numpy", "pandas", "alpaca", "requests"):
        assert banned not in pulled, (banned, sorted(pulled))
