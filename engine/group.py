"""Many records, read as a group -- without inventing a top of the list.

`ppc`, and `docs/group-report-decision.md` is the decisions.

The problem this module exists for, stated once more because every line of it
is shaped by it: a firm that screens 500 applicants and keeps the best has made
500 LOOKS. Every bar on those 500 sheets was built for the applicant's own
search, and none of them knows about the firm's. A table sorted by anything,
with PASSES at the top, invites the reader to treat the top as proven -- the
error this product exists to prevent, committed by the product.

So:

  * FOUR GROUPS AND ONE ORDER. Only the cleared group is ordered, by
    `measured_t / bar`. Failures are grouped by WHERE they stopped and
    deliberately not ranked -- an order over failures would be a ladder of
    goodness we have no basis for.

  * THE SELECTION HAS ITS OWN BAR, from the research's own functions:
    `sidak_threshold(n)` for what the top of a list of n has to clear, and
    `expected_best_t(n)` for what the luckiest of n would score with nothing
    there at all. A record can clear its own bar and not the selection bar, and
    then both answers are printed.

  * NO SCORE, NO BAND, NO PREDICTION. There are no grades, `pbc` could not
    find that records we pass do better afterwards, and a group report that
    implied otherwise would be claiming the one thing our only external check
    came back against us on.
"""
from typing import Mapping, Optional, Sequence

from analysis.robustness import expected_best_t, sidak_threshold
from engine.sheet import NOT_PROVEN, PROVEN, VOID

CLEARED = "cleared"
NO_GRADE = "no_grade"
STOPPED = "stopped"
UNREADABLE = "unreadable"

#: What the top of the list cannot be read as, printed with the numbers rather
#: than left to the reader's goodwill.
ABOUT_THE_BAR = (
    "The bar on each sheet is the one that record's own variant count asks "
    "for. Choosing the best of {n} records is {n} looks of your own, and "
    "nothing on an individual sheet knows about them. {bar:.2f} is what a "
    "record has to clear for {n} looks together to keep the error rate, and "
    "{luck:.2f} is what the luckiest of {n} records would score with no edge "
    "at all. A record above its own bar and below {bar:.2f} has not been shown "
    "to be the best of this group; it has been shown to be worth reading on "
    "its own.")

NOT_A_PREDICTION = (
    "Nothing here says a record in the first group will do better from now on. "
    "The one study that asked whether records this report passes go on to beat "
    "records it fails could not settle it, and what it did measure pointed the "
    "other way.")

WHY_NO_ORDER = (
    "Records that stopped are grouped by where they stopped and are not "
    "ranked. An order over failures would be a ladder of goodness we have no "
    "basis for: failing the luck floor is not two places better than failing "
    "the direction mirror.")


def money(sheet) -> Optional[float]:
    """Net money, read off C1's own measured numbers and computed nowhere else.

    None when the record could not be priced -- not 0.0, which would read as a
    record that made nothing rather than one we cannot put a number on.
    """
    if sheet is None:
        return None
    priced = sheet.by_code("C1").measured or {}
    if "gross_total" not in priced or "cost_total" not in priced:
        return None
    return float(priced["gross_total"]) - float(priced["cost_total"])


def _where(one) -> str:
    if one.sheet is None:
        return UNREADABLE
    if one.sheet.verdict == VOID:
        return UNREADABLE
    if one.sheet.verdict == PROVEN:
        return NO_GRADE if one.sheet.sensitive else CLEARED
    return STOPPED


def _one(one, bar: float) -> Mapping:
    sheet = one.sheet
    told = {"record_id": one.record_id, "net_money": money(sheet)}
    if sheet is None:
        told.update({"verdict": None, "stage": None,
                     "refused": list(one.refused), "broke": one.broke or None})
        return told
    told.update({
        "verdict": sheet.verdict,
        "stage": sheet.stage,
        "share_of_bar": sheet.share_of_bar,
        "measured_t": sheet.measured_t,
        "own_bar": sheet.bar,
        "no_grade_because": list(sheet.sensitive),
        "failed": [f.code for f in sheet.findings if f.outcome == "fail"],
        "trades": sheet.trade_count,
    })
    # The two answers, and both of them, because a record can clear its own bar
    # and not the bar its being chosen out of a group asks for.
    told["clears_own_bar"] = (sheet.measured_t is not None and sheet.bar
                              and abs(sheet.measured_t) >= sheet.bar)
    told["clears_selection_bar"] = (sheet.measured_t is not None
                                    and abs(sheet.measured_t) >= bar)
    return told


def report(told: Sequence, looked_at: Optional[int] = None) -> Mapping:
    """The group, grouped. `told` is `engine.batch.inspect_many`'s answer.

    `looked_at` defaults to every record in the call INCLUDING the ones nobody
    could read: a record the firm looked at and could not use was still a look,
    and counting it makes the bar higher, which is the only direction an error
    of ours is allowed to move.
    """
    n = len(told) if looked_at is None else int(looked_at)
    bar = sidak_threshold(n)
    luck = expected_best_t(n)

    groups = {CLEARED: [], NO_GRADE: [], STOPPED: [], UNREADABLE: []}
    for one in told:
        groups[_where(one)].append(_one(one, bar))

    # The one order in the whole report, and it is two measured numbers divided.
    groups[CLEARED].sort(key=lambda row: (row["share_of_bar"] is None,
                                          -(row["share_of_bar"] or 0.0)))
    # Not an order: failures are gathered by where they stopped, which is read
    # off the findings. Sorted by the stage's name so the output is stable.
    groups[STOPPED].sort(key=lambda row: (str(row["stage"]), row["record_id"]))

    return {
        "looked_at": n,
        "selection_bar": bar,
        "best_by_luck_alone": luck,
        "says": ABOUT_THE_BAR.format(n=n, bar=bar, luck=luck),
        "not_a_prediction": NOT_A_PREDICTION,
        "why_failures_are_not_ranked": WHY_NO_ORDER,
        "groups": groups,
        "counts": {name: len(rows) for name, rows in groups.items()},
        "by_money": by_money(told),
    }


def by_money(told: Sequence) -> Mapping:
    """The ranking a buyer would have made without us, and where it lands here.

    Reported so the difference can be seen rather than asserted: the largest
    record by money, the group it is actually in, and the lines that put it
    there. If those are ever the same ranking, this says so too.
    """
    priced = [(money(one.sheet), one) for one in told if money(one.sheet) is not None]
    if not priced:
        return {"records": 0}
    priced.sort(key=lambda pair: -pair[0])
    best, one = priced[0]
    return {
        "records": len(priced),
        "largest_net_money": best,
        "largest_is_in": _where(one),
        "largest_record_id": one.record_id,
        "largest_failed": ([f.code for f in one.sheet.findings
                            if f.outcome == "fail"] if one.sheet else []),
        "same_order_as_verdict": _where(one) == CLEARED,
    }


__all__ = ["report", "by_money", "money", "CLEARED", "NO_GRADE", "STOPPED",
           "UNREADABLE", "ABOUT_THE_BAR", "NOT_A_PREDICTION", "WHY_NO_ORDER"]
