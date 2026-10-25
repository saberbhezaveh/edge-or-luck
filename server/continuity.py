"""How a later report can be shown to be the same record, grown.

`p6d`. A record goes stale: a sheet issued in March says what was true in
March. The product is worth something over time only if a submitter can issue
the same record again with the trades since, and a reader can see the verdict
move. Which needs an answer to a question we deliberately made hard for
ourselves: **we do not keep the record, so how do we know it is the same one?**

The weak answer is to take the submitter's word -- they name the earlier
report and we write "they say this continues it". It is weak in the one
direction that matters: somebody could hang a poor record off a good one's
history, and the history is the thing being shown.

The answer here keeps nothing and checks something: a HASH CHAIN over the
trades. Each report stores the chain's root and the number of trades it was
computed over. A renewal has to contain those trades, unchanged, as its
beginning -- recompute the chain over the first N trades of the new record and
it must come out at the old root. A submitter who quietly drops the losing
months breaks the chain; so does one who revises a price.

Two properties fall out of that, and both of them are the product:

* the history is APPEND-ONLY -- the past cannot be edited once a report has
  been issued on it;
* we store 64 hexadecimal characters per report and not one trade.

The order is OURS, not the file's. Trades are sorted by exit time before they
are chained, so a broker that exports newest-first and a broker that exports
oldest-first give the same root for the same trades. A trade whose exit time
falls BEFORE the end of the earlier report arrives in the middle of the chain
rather than at the end and breaks it -- which is correct, because that is a
change to a period somebody has already been shown a report on.

What this will not tell apart: a broker restating an old fill from a submitter
editing one. Both break the chain. `server/page.py` says so in words rather
than implying the second.
"""
import hashlib
import json
from typing import Iterable, Sequence

#: Bumped if the shape below ever changes. A root computed under one version
#: and checked under another would be a false break.
SCHEME = "trades-v1"

#: Exit time first, so that trades arrive in the order they finished and a
#: later trade lands at the end of the chain rather than in the middle of it.
FIELDS = ("exit_at", "entry_at", "symbol", "direction", "entry_price",
          "exit_price", "size", "stop_price", "commission")


def _text(value) -> str:
    """Everything becomes a string, so the sort is total and the bytes are the
    same bytes on every machine. `None` and absent are the same thing here."""
    if value is None:
        return ""
    if isinstance(value, float):
        return repr(value)
    return str(value)


def canonical(trade) -> list:
    return [_text(getattr(trade, name, None)) for name in FIELDS]


def in_order(trades: Iterable) -> list:
    """The trades in our order, which is the same for every export of them."""
    return sorted((canonical(trade) for trade in trades))


def root_of(ordered: Sequence[Sequence[str]]) -> str:
    """The chain over however many of them there are. Empty has a root too."""
    running = hashlib.sha256(SCHEME.encode("utf-8")).digest()
    for one in ordered:
        leaf = hashlib.sha256(
            json.dumps(list(one), ensure_ascii=False,
                       separators=(",", ":")).encode("utf-8")).digest()
        running = hashlib.sha256(running + leaf).digest()
    return running.hex()


def root_of_trades(trades: Iterable) -> str:
    return root_of(in_order(trades))


def continues(trades: Iterable, previous_root: str,
              previous_count: int) -> bool:
    """Does this record begin with the record that report was issued on?

    A bool, and deliberately only a bool. It would be kinder to tell a
    submitter WHERE their chain broke -- "the first 412 are the same" -- and
    that cannot be done from one root: locating the divergence needs the
    earlier record's trades, or a root per trade, and we keep neither. Saying
    "we cannot tell you where" is the true answer, and inventing a number that
    looked like a position would have been worse than not having one.
    """
    ordered = in_order(trades)
    previous_count = int(previous_count)
    if len(ordered) < previous_count:
        return False
    return root_of(ordered[:previous_count]) == previous_root


__all__ = ["root_of_trades", "root_of", "in_order", "canonical", "continues",
           "SCHEME", "FIELDS"]
