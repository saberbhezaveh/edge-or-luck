"""Rounds: a series runs again on each new edition of the counts, for good.

Round 0 reads the first edition of the calibration by topic, round 1 the second
(the three months after the first), and so on. Everything a series makes in a
round that is not the first carries the round in its names (`series-nineties-r2-...`),
so what was said in an earlier round is never said again and never overwritten.
"""
import contextlib

_K = 0


def index() -> int:
    return _K


def tag() -> str:
    """"" for the first round, "-r2" for the second, and so on."""
    return "" if _K == 0 else "-r{}".format(_K + 1)


def key(slug: str, k: int) -> str:
    return slug if k == 0 else "{}-r{}".format(slug, k + 1)


def page_name(page: str) -> str:
    """series/nineties.html -> series/nineties-r2.html in a later round."""
    if _K == 0:
        return page
    stem, dot, end = page.rpartition(".")
    return "{}{}{}{}".format(stem, tag(), dot, end)


@contextlib.contextmanager
def use(k: int):
    global _K
    before, _K = _K, k
    try:
        yield
    finally:
        _K = before
