"""Many records in one call, each one measured as if it had arrived alone.

`docs/batch-decision.md` is the decisions; this is them in code. The three that
show up most in the reading:

  * ROWS ARE GROUPED BY ID BEFORE ANYTHING READS THEM. For a fill-level table,
    pairing across two applicants would close one person's buy with another
    person's sell and invent round trips in both records at once. Grouping
    first is the only reason that cannot happen.

  * NOTHING IS CARRIED BETWEEN RECORDS. Each goes through `measure_rows`, the
    one seam every sheet is made by. A batch that shared state would give the
    same applicant a different answer depending on who applied before them.

  * A CRASH OF OURS IS NOT A VERDICT. Three outcomes per record: a sheet, a
    refusal the submitter can act on, or `broke` -- ours, named as ours, not
    counted with the refusals and never phrased as the record's fault.

What is NOT here, deliberately: any ranking, any "best of", any statistic
across records. That is `ppc`, and section 5 of the decisions says why it
cannot be done by sorting this list.
"""
from dataclasses import dataclass, field
from typing import Any, List, Mapping, Optional, Sequence, Tuple

from engine.browser import FILLS, MARKETS, ROUND_TRIP, measure_rows
from engine.record import LIVE, Unusable


@dataclass(frozen=True)
class Outcome:
    """One record's place in the batch.

    Exactly one of `sheet`, `refused` and `broke` is filled. `record_id` is the
    caller's own identifier, carried through untouched so that a row in their
    system and a row in our answer are the same row.
    """
    record_id: str
    rows: int
    sheet: Any = None
    refused: Tuple[str, ...] = ()
    broke: str = ""
    variants_tried: Optional[int] = None

    @property
    def read(self) -> bool:
        return self.sheet is not None


def grouped(rows: Sequence[Mapping], id_column: str) -> List[Tuple[str, List[dict]]]:
    """The table split by `id_column`, in order of first appearance.

    The id is removed from the rows that go to the engine: it is the caller's
    key, not a column of the record, and the engine has no business seeing it.
    """
    order: List[str] = []
    out: dict = {}
    for number, row in enumerate(rows, start=1):
        if id_column not in row:
            # Not a refusal: a row with no id cannot be attributed to anybody,
            # so it is not one record's problem, it is the call's.
            raise ValueError(
                "row {} has no {!r}, so it belongs to no record in this batch"
                .format(number, id_column))
        key = str(row[id_column])
        if key not in out:
            order.append(key)
            out[key] = []
        out[key].append({name: value for name, value in row.items()
                         if name != id_column})
    return [(key, out[key]) for key in order]


def _count_for(key: str, rows: Sequence[Mapping], variants_tried, variants_column):
    """The submitter's own variant count, which sets the bar. Never defaulted.

    A column that disagrees with itself inside one record is that record's
    problem and not the batch's, so it comes back as a refusal sentence rather
    than stopping everything.
    """
    if variants_column is None:
        return int(variants_tried), ()
    seen = {row.get(variants_column) for row in rows}
    if len(seen) > 1:
        return None, (
            "the {!r} column has more than one value inside record {}: {}. The "
            "bar is set by that number, so we will not choose one of them"
            .format(variants_column, key,
                    ", ".join(sorted(str(one) for one in seen))),)
    value = seen.pop()
    try:
        count = int(value)
    except (TypeError, ValueError):
        return None, (
            "record {} has {!r} in the {!r} column, and the bar is a count of "
            "how many versions were tried".format(key, value, variants_column),)
    if count < 1:
        return None, (
            "record {} says {} versions were tried. The bar needs at least one"
            .format(key, count),)
    return count, ()


def inspect_many(rows: Sequence[Mapping], id_column: str, *,
                 variants_tried: Optional[int] = None,
                 variants_column: Optional[str] = None,
                 market: str = "cme_futures",
                 commission: Optional[float] = None,
                 kind: str = ROUND_TRIP,
                 spread_bps: Optional[float] = None,
                 spread_cents: Optional[float] = None,
                 provenance: str = LIVE) -> List[Outcome]:
    """Every record in `rows`, measured, in order of first appearance.

    `variants_tried` for one count across the batch or `variants_column` for a
    count per record -- one of them, never neither. There is no default,
    because the default would be 1, which is the most generous bar there is,
    and a number that flatters all 500 records is not one to reach for quietly.
    """
    if (variants_tried is None) == (variants_column is None):
        raise ValueError(
            "say how many versions were tried: `variants_tried` for one count "
            "across the batch, or `variants_column` for a count per record. "
            "There is no default -- it would be 1, the most generous bar there "
            "is, applied to every record at once")
    if market not in MARKETS:
        # The caller's mistake, once, rather than the same sentence reported
        # 500 times as though every applicant had done something wrong.
        raise ValueError("no cost model for {!r}; this batch knows {}".format(
            market, ", ".join(sorted(MARKETS))))
    told: List[Outcome] = []
    for key, mine in grouped(rows, id_column):
        count, wrong = _count_for(key, mine, variants_tried, variants_column)
        if wrong:
            told.append(Outcome(key, len(mine), refused=wrong))
            continue
        clean = mine
        if variants_column is not None:
            clean = [{n: v for n, v in row.items() if n != variants_column}
                     for row in mine]
        told.append(_one(key, clean, count, market, commission, kind,
                         spread_bps, provenance, spread_cents))
    return told


def _one(key, mine, count, market, commission, kind, spread_bps, provenance,
         spread_cents=None) -> Outcome:
    try:
        measured = measure_rows(mine, provenance, count, market, commission,
                                kind, spread_bps, spread_cents=spread_cents)
    except Unusable as refused:
        return Outcome(key, len(mine), variants_tried=count,
                       refused=tuple(str(one) for one in refused.problems))
    except Exception as broke:                                   # noqa: BLE001
        # Ours. Named as ours, kept out of the refusals, and the batch goes on:
        # one record we cannot measure is not 499 records nobody gets to see.
        return Outcome(key, len(mine), variants_tried=count,
                       broke="{}: {}".format(type(broke).__name__, broke))
    return Outcome(key, len(mine), sheet=measured.sheet, variants_tried=count)


def counts(told: Sequence[Outcome]) -> Mapping[str, int]:
    """Just counting -- the only summary this module is allowed to make."""
    return {
        "records": len(told),
        "read": sum(1 for one in told if one.read),
        "refused": sum(1 for one in told if one.refused),
        "broke": sum(1 for one in told if one.broke),
    }


__all__ = ["Outcome", "grouped", "inspect_many", "counts", "FILLS", "ROUND_TRIP"]
