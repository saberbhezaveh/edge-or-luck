"""The handful of table operations the sheet performs, without pandas.

`engine/checks.py` built a DataFrame and then used six things on it: a column,
a sum, a mean, a count of distinct values, an all-true, and a drop of the
missing ones -- plus one elementwise subtraction and one row filter. That was
the last reason the inspection engine needed pandas, and the engine has to run
in a stranger's browser without fetching a scientific stack first
(`docs/browser-port-decision.md`).

This is not a small pandas. It is exactly those operations and nothing else, so
that what the sheet does to a record stays readable in one file. Where pandas
had a behaviour the sheet depends on, it is reproduced and said out loud:

* `sum` and `mean` skip missing values, as `skipna=True` does. An all-missing
  column sums to zero and averages to NaN, which is what pandas returns and
  what `c1` and `c2` are written against.
* `nunique` does not count a missing value as a value.
"""
from typing import Iterable, List, Sequence

NAN = float("nan")


def missing(value) -> bool:
    """None, NaN, NaT -- anything not equal to itself."""
    return value is None or value != value


class Column(list):
    """One column. A list, with the six verbs the sheet uses."""

    def present(self) -> "Column":
        return Column(value for value in self if not missing(value))

    dropna = present

    def sum(self) -> float:
        return sum(self.present())

    def mean(self) -> float:
        kept = self.present()
        return sum(kept) / len(kept) if kept else NAN

    def nunique(self) -> int:
        return len({value for value in self.present()})

    def all(self) -> bool:
        return all(bool(value) for value in self)

    def __invert__(self) -> "Column":
        return Column(not value for value in self)

    def __sub__(self, other) -> "Column":
        if isinstance(other, (list, tuple)):
            return Column(NAN if missing(a) or missing(b) else a - b
                          for a, b in zip(self, other))
        return Column(NAN if missing(a) else a - other for a in self)

    @property
    def empty(self) -> bool:
        return not self


class Table:
    """Rows of dicts, read by column name."""

    __slots__ = ("rows",)

    def __init__(self, rows: Iterable[dict]):
        self.rows: List[dict] = [dict(row) for row in rows]

    def __len__(self) -> int:
        return len(self.rows)

    def __iter__(self):
        return iter(self.rows)

    def __contains__(self, name) -> bool:
        return any(name in row for row in self.rows)

    def __getitem__(self, name: str) -> Column:
        return Column(row.get(name) for row in self.rows)

    def where(self, name: str, equals) -> "Table":
        return Table(row for row in self.rows if row.get(name) == equals)

    def column(self, name: str) -> Column:
        return self[name]

    def columns(self) -> Sequence[str]:
        return tuple(self.rows[0]) if self.rows else ()


__all__ = ["Table", "Column", "NAN", "missing"]
