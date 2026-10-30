"""The venue's answers, turned into the shapes the engine reads.

Kept apart from the fetch on purpose (amendment 2 of
`docs/preregistration-real-record.md`): the venue's field names for a fill
were never established from any source we could read, so this is the piece
that may be wrong and re-run against the stored bytes without refetching
anything.

What the data turned out to be, read off the records themselves rather than
off documentation:

* `side` is `B` for a buy and `A` for a sell (an ask). Confirmed against
  `dir`, which says `Open Short` on every `A` that opened and `Close Short`
  on every `B` that closed.
* `dir` also distinguishes a PERPETUAL fill from a spot one: a perp fill says
  Open/Close Long/Short, or `Long > Short` for a flip; a spot fill says
  simply `Buy` or `Sell`. There were 4,453 spot fills across the 25 records,
  and a handful of `Settlement` and `Spot Dust Conversion` rows.
* `fee` is NEGATIVE where the venue paid a maker rebate, and across the 25
  records a third of all fills were rebates. `feeToken` is USDC on every
  perpetual fill; the other tokens all belong to spot fills.
* a funding payment's `usdc` is POSITIVE when funding was RECEIVED, which is
  the opposite of the engine's convention, so it is negated here.
"""
import datetime as dt
from typing import List, Mapping, Sequence, Tuple

#: What `dir` says on a fill in a perpetual. Anything else -- a spot Buy or
#: Sell, a Settlement, a dust conversion -- is not a perpetual trade and is
#: not one of these records.
PERPETUAL = ("Open Long", "Open Short", "Close Long", "Close Short",
             "Long > Short", "Short > Long")

BUY, SELL = "buy", "sell"
SIDES = {"B": BUY, "A": SELL}

MILLISECONDS = 1000


def _when(ms) -> dt.datetime:
    return dt.datetime.fromtimestamp(float(ms) / MILLISECONDS, dt.timezone.utc
                                     ).replace(tzinfo=None)


def fills(raw: Sequence[Mapping]) -> Tuple[List[Mapping], Mapping]:
    """Perpetual fills in the fill schema, and a count of what was left out.

    Nothing is silently dropped: every fill that is not a perpetual trade is
    counted under what it was, so the report can say how much of somebody's
    file this record is NOT.
    """
    out, left_out = [], {}
    for one in raw:
        kind = one.get("dir")
        if kind not in PERPETUAL:
            left_out[str(kind)] = left_out.get(str(kind), 0) + 1
            continue
        side = SIDES.get(str(one.get("side")))
        if side is None:
            left_out["side {!r}".format(one.get("side"))] = (
                left_out.get("side {!r}".format(one.get("side")), 0) + 1)
            continue
        out.append({
            "symbol": one["coin"],
            "at": _when(one["time"]),
            "side": side,
            "size": float(one["sz"]),
            "price": float(one["px"]),
            # Signed. A maker rebate is money received, and
            # `CostModel.rebates_are_real` is how the market says so.
            "commission": float(one["fee"]),
        })
    out.sort(key=lambda one: one["at"])
    return out, left_out


def payments(raw: Sequence[Mapping]) -> Tuple[List[Tuple], List[str]]:
    """`(symbol, when, paid)` for `engine.pairing.with_funding`.

    `usdc` is positive when funding was RECEIVED; the engine counts a cost as
    positive, so the sign is turned over here. Getting this backwards would
    make every payer look like a receiver, so it is checked against the rate:
    a positive funding rate means longs pay, and a short's `szi` is negative.
    """
    out, said = [], []
    for one in raw:
        delta = one.get("delta") or {}
        if delta.get("type") != "funding":
            said.append("a ledger entry of type {!r} is not funding".format(
                delta.get("type")))
            continue
        try:
            out.append((delta["coin"], _when(one["time"]),
                        -float(delta["usdc"])))
        except (KeyError, TypeError, ValueError) as broke:
            said.append("a funding entry could not be read: {}".format(broke))
    return out, said


def sign_is_right(raw: Sequence[Mapping]) -> Tuple[int, int]:
    """How many funding entries agree with "a positive rate means longs pay".

    Returns `(agreed, checked)`. Not a conversion and not used by anything
    that computes a cost -- it exists so that a sign convention taken from a
    sentence in somebody's documentation is checked against the arithmetic of
    the records themselves before any number rests on it.
    """
    agreed = checked = 0
    for one in raw:
        delta = one.get("delta") or {}
        try:
            rate, size, usdc = (float(delta["fundingRate"]),
                                float(delta["szi"]), float(delta["usdc"]))
        except (KeyError, TypeError, ValueError):
            continue
        if not rate or not size or not usdc:
            continue
        checked += 1
        # A long (size > 0) in a market with a positive rate PAYS, so the
        # venue's `usdc` should be negative. The product of the three is
        # therefore negative whenever the convention holds.
        if rate * size * usdc < 0:
            agreed += 1
    return agreed, checked


__all__ = ["fills", "payments", "sign_is_right", "PERPETUAL", "SIDES"]
