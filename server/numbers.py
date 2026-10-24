"""The tracking number a stranger types in.

Two properties and they pull in opposite directions. It has to be short enough
to read off a screen and type without a mistake, and it has to be impossible to
guess -- because the verification page (`p6b`) answers to it, and a number
anybody could guess would let anybody walk the list of every record ever
inspected, which is a disclosure nobody agreed to.

So: twelve characters from Crockford's base32 alphabet, which leaves out I, L,
O and U so that nothing can be misread as something else and no word can form
by accident. Twelve of them carry sixty bits. The year in front is for the
person filing it and is not a secret.

The number is NOT derived from the record. Two identical records get two
different numbers -- a number computed from content would let somebody test a
guess about what is in a record by computing its number.
"""
import datetime as dt
import secrets
from typing import Callable, Optional

#: Crockford base32: no I, L, O or U.
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

GROUPS, PER_GROUP = 3, 4


def tracking_number(issued: Optional[dt.date] = None,
                    pick: Callable[[str], str] = secrets.choice) -> str:
    """`2026-K7Q2-M9XR-4T8W`. The year, then sixty bits of nothing."""
    issued = dt.date.today() if issued is None else issued
    groups = ["".join(pick(ALPHABET) for _ in range(PER_GROUP))
              for _ in range(GROUPS)]
    return "-".join([str(issued.year)] + groups)


def looks_like_a_number(text: str) -> bool:
    """Shape only. Whether we issued it is a question for the store."""
    parts = str(text).split("-")
    if len(parts) != GROUPS + 1:
        return False
    year, groups = parts[0], parts[1:]
    if not (year.isdigit() and len(year) == 4):
        return False
    return all(len(group) == PER_GROUP and all(c in ALPHABET for c in group)
               for group in groups)


__all__ = ["tracking_number", "looks_like_a_number", "ALPHABET"]
