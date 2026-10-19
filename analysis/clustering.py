"""The two-way clustered standard error, on plain Python sequences.

This is the arithmetic `analysis.sweep_report.cluster_test` has always done.
It was lifted out of that module, unchanged, for one reason: it was the only
reason the inspection engine needed numpy and pandas, and the engine has to run
in a browser (`docs/browser-port-decision.md`). Measured before the move: 18 of
the 143 lines of research arithmetic the engine calls touched numpy or pandas,
and all 18 were here.

`cluster_test` is now a thin adapter -- it takes a DataFrame, pulls out columns,
and calls this. There is one implementation of the maths, and
`analysis/reproduce_phase_8.py --strict` is what says so.

Two pandas behaviours are reproduced on purpose, because changing them would
change published numbers:

* **A row whose group key is missing is dropped from that grouping.** That is
  what `groupby` does by default, and what `nunique` counts.
* **The two-way key does not drop anything.** The original built it with
  `first.astype(str) + "|" + second.astype(str)`, which turns a missing key
  into the text "nan" rather than dropping the row. So a row missing one key is
  out of that one-way variance and still inside the two-way one. That is
  inconsistent, it is what the research measured, and it is kept.
"""
from math import isnan, sqrt
from statistics import stdev
from typing import List, Optional, Sequence

NAN = float("nan")

#: The two halves of any book. A claim is read on each.
SIDES = ("LONG", "SHORT")

#: Fewest rows a side needs before it is worth clustering at all.
FEWEST_FOR_A_SHAPE = 3    # two points are a line; a shape needs a third


def _missing(value) -> bool:
    """None, NaN, NaT -- anything that is not equal to itself, which is how a
    missing key spells itself in every library this ever reads from."""
    if value is None:
        return True
    return value != value


def _text(value) -> str:
    """How pandas spells a key when it joins two of them into one string."""
    return "nan" if _missing(value) else str(value)


def _group_sums(residuals: Sequence[float], keys: Sequence) -> List[float]:
    """Sum of residuals inside each group, groups in sorted key order, rows
    whose key is missing left out -- `groupby(...).sum()`."""
    buckets = {}
    for residual, key in zip(residuals, keys):
        if _missing(key):
            continue
        buckets.setdefault(key, []).append(residual)
    return [sum(part) for _, part in sorted(buckets.items(), key=lambda kv: str(kv[0]))]


def _distinct(keys: Sequence) -> int:
    return len({key for key in keys if not _missing(key)})


def cluster_variance(values: Sequence[float], keys: Sequence) -> float:
    """Variance of the mean when anything inside a group may be correlated."""
    count = len(values)
    groups_seen = _distinct(keys)
    middle = sum(values) / count
    sums = _group_sums([value - middle for value in values], keys)
    correction = groups_seen / max(groups_seen - 1, 1)
    return float(sum(total ** 2 for total in sums) / count ** 2 * correction)


def two_way_variance(values: Sequence[float], first: Sequence,
                     second: Sequence) -> float:
    """Cameron-Gelbach-Miller: V(a) + V(b) - V(a and b together), clipped at
    zero, which the estimator can undershoot in small samples."""
    both = [_text(a) + "|" + _text(b) for a, b in zip(first, second)]
    return max(cluster_variance(values, first)
               + cluster_variance(values, second)
               - cluster_variance(values, both), 0.0)


def _group_means(values: Sequence[float], keys: Sequence) -> List[float]:
    buckets = {}
    for value, key in zip(values, keys):
        if _missing(key):
            continue
        buckets.setdefault(key, []).append(value)
    return [sum(part) / len(part)
            for _, part in sorted(buckets.items(), key=lambda kv: str(kv[0]))]


def cluster_stats(values: Sequence[float], first: Optional[Sequence] = None,
                  second: Optional[Sequence] = None):
    """The mean of `values` with a standard error that admits what is correlated.

    `first` and `second` are the two grouping keys, one per value -- symbol and
    day in every use so far. Either may be None, meaning that column was not in
    the record at all, which is not the same as being present and empty.

    The first version of this clustered by symbol alone, and that was wrong in
    the generous direction. Clustering by symbol allows any correlation inside
    one name over time but assumes the names are independent -- and they are
    not: on a bad day for the market most trades are bad together. Measured on
    the in-sample rows, the day-clustered error of the H1 cell is 0.049 against
    the symbol-clustered 0.035, so symbol clustering was understating it by a
    third and manufacturing findings.

    So the reported test is two-way. The one-way figures are kept beside it,
    because the gap between them says which dependence is doing the work.
    """
    values = [float(value) for value in values]
    if not values:
        return None
    count = len(values)
    middle = sum(values) / count

    means = _group_means(values, first) if first is not None else []

    spread = stdev(values) if count > 1 else NAN
    naive_error = spread / sqrt(count) if spread and spread > 0 else NAN

    def one_way(keys):
        if keys is None or _distinct(keys) < 2:
            return NAN
        return sqrt(cluster_variance(values, keys))

    by_error, day_error = one_way(first), one_way(second)
    if isnan(by_error) or isnan(day_error):
        error = by_error if not isnan(by_error) else day_error
    else:
        error = sqrt(two_way_variance(values, first, second))

    # Kept beside the aggregate: the unweighted mean of the per-group means,
    # which gives every name one vote. The aggregate answers "what would this
    # have earned"; this answers "is it more than one name's story". A finding
    # has to clear both, because each is blind to what the other catches -- 400
    # trades in one symbol can carry the aggregate, and one vote each can bury a
    # real effect that only lives in the liquid names.
    group_spread = stdev(means) if len(means) > 1 else NAN
    group_error = (group_spread / sqrt(len(means))
                   if group_spread and group_spread > 0 else NAN)
    group_middle = sum(means) / len(means) if means else NAN

    return {
        "n": int(count),
        "mean": float(middle),
        "naive_t": float(middle / naive_error) if naive_error and naive_error > 0 else NAN,
        "clusters": int(len(means)),
        "cluster_mean": float(middle),
        "cluster_t": float(middle / error) if error and error > 0 else NAN,
        "symbol_mean": float(group_middle) if means else NAN,
        "symbol_t": (float(group_middle / group_error)
                     if group_error and group_error > 0 else NAN),
        "clusters_positive": int(sum(1 for mean in means if mean > 0)),
        "se_naive": float(naive_error) if naive_error else NAN,
        "se_by": float(by_error) if not isnan(by_error) else NAN,
        "se_and_by": float(day_error) if not isnan(day_error) else NAN,
        "se": float(error) if error else NAN,
    }


def reads_as_beta(pair):
    """True when the two sides disagree in sign, which no real effect does.

    Moved here from `sweep_report` with SIDES and FEWEST_FOR_A_SHAPE: the
    engine needed these three and nothing else from that module, and importing
    it for them brought numpy and pandas into a page that has to run in a
    browser. Four lines of rule, no arithmetic.
    """
    left, right = pair.get("LONG"), pair.get("SHORT")
    if left is None or right is None:
        return None
    return (left["mean"] > 0) != (right["mean"] > 0)


__all__ = ["cluster_stats", "cluster_variance", "two_way_variance", "reads_as_beta",
           "SIDES", "FEWEST_FOR_A_SHAPE"]
