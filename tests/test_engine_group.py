"""The group report, and the thing it refuses to be: a leaderboard.

`docs/group-report-decision.md`. The two that matter:

  * THE SELECTION HAS ITS OWN BAR. Choosing the best of n records is n looks,
    and no individual sheet knows about them. The bar and the luck floor here
    are the research's own functions, compared against them rather than against
    literals.

  * THE MONEY ORDER IS NOT THE VERDICT ORDER, demonstrated on measured records
    rather than asserted: the record with the largest net money comes out in
    the stopped group and the report names the lines that put it there.
"""
import datetime as dt

import pytest

from analysis.robustness import expected_best_t, sidak_threshold
from engine import group
from engine.batch import Outcome, inspect_many
from engine.group import (CLEARED, NO_GRADE, STOPPED, UNREADABLE, money, report)
from engine.record import LIVE
from engine.sheet import (ADVISORIES, CHECKS, FAIL, GATES, NOT_RUN, PASS,
                          Finding, Sheet)

DAY = dt.datetime(2025, 6, 2)


def trade(day, who, move, size=1, symbol="ESZ5", entry=5300.0, stop=5295.0):
    return {"who": who, "symbol": symbol,
            "entry_at": "2025-06-{:02d} 10:30".format(day),
            "exit_at": "2025-06-{:02d} 15:45".format(day),
            "direction": "long", "entry_price": entry,
            "exit_price": entry + move, "size": size,
            "stop_price": stop}


def a_whale_and_a_mouse():
    """One record with big noisy money, one with small quiet money.

    The whale's mean is positive and its spread is enormous, so it is miles
    ahead on money and nowhere on evidence. This is the shape the group report
    exists to stop a buyer reading upside down.
    """
    rows = []
    for i in range(18):
        rows.append(trade(2 + i, "whale", 20.0 if i % 2 else -18.0, size=100))
    for i in range(18):
        rows.append(trade(2 + i, "mouse", 2.0 + (i % 3) * 0.25, size=1))
    return rows


def _sheet(verdict_lines, measured_t=None, bar=None, sensitive=(), money_made=None):
    """A sheet built rather than found, so the module's own logic is what is
    under test. No synthetic record reaches PROVEN, so a cleared group cannot
    be produced by measuring one."""
    priced = {}
    if money_made is not None:
        priced = {"gross_total": money_made + 100.0, "cost_total": 100.0}
    findings = []
    for code in list(GATES) + list(CHECKS) + list(ADVISORIES):
        outcome = verdict_lines.get(code, PASS)
        findings.append(Finding(code, outcome, "because",
                                priced if code == "C1" else {}))
    return Sheet(market="cme_futures", symbol_count=3, trade_count=200,
                 first_trade=DAY, last_trade=DAY, variants_tried=1,
                 provenance=LIVE, measured_t=measured_t, bar=bar,
                 sensitive=tuple(sensitive), findings=findings)


# --- the selection bar ----------------------------------------------------


def test_the_selection_bar_and_the_luck_floor_are_the_researchs_own_numbers():
    told = [Outcome(str(i), 1, sheet=_sheet({})) for i in range(500)]
    out = report(told)
    assert out["looked_at"] == 500
    assert out["selection_bar"] == pytest.approx(sidak_threshold(500))
    assert out["best_by_luck_alone"] == pytest.approx(expected_best_t(500))
    assert "500 looks of your own" in out["says"]


def test_a_record_nobody_could_read_was_still_a_look():
    """Counting it makes the bar higher, which is the only direction an error
    of ours is allowed to move."""
    readable = [Outcome(str(i), 1, sheet=_sheet({})) for i in range(20)]
    unreadable = [Outcome("bad-{}".format(i), 1, refused=("nothing closed",))
                  for i in range(30)]
    out = report(readable + unreadable)
    assert out["looked_at"] == 50
    assert out["selection_bar"] > report(readable)["selection_bar"]
    assert out["counts"][UNREADABLE] == 30


def test_both_answers_are_printed_when_they_disagree():
    """A record can clear its own bar and still not have been shown to be the
    best of the group it was chosen out of."""
    own = 2.0
    told = [Outcome("a", 1, sheet=_sheet({}, measured_t=2.6, bar=own))] + \
           [Outcome(str(i), 1, sheet=_sheet({"G2": FAIL})) for i in range(99)]
    out = report(told)
    assert out["selection_bar"] > 2.6 > own, "the case this test exists for"
    row = out["groups"][CLEARED][0]
    assert row["clears_own_bar"] is True
    assert row["clears_selection_bar"] is False


# --- the four groups ------------------------------------------------------


def test_a_withheld_record_is_not_ranked_among_the_cleared_ones():
    cleared = Outcome("clear", 1, sheet=_sheet({}, measured_t=9.0, bar=3.0))
    withheld = Outcome("held", 1, sheet=_sheet({}, measured_t=9.0, bar=3.0,
                                               sensitive=("volume left open",)))
    out = report([cleared, withheld])
    assert [row["record_id"] for row in out["groups"][CLEARED]] == ["clear"]
    assert [row["record_id"] for row in out["groups"][NO_GRADE]] == ["held"]
    assert out["groups"][NO_GRADE][0]["no_grade_because"] == ["volume left open"]
    assert out["groups"][NO_GRADE][0]["verdict"] == "proven", \
        "it still has a verdict; what it does not have is a grade"


def test_the_cleared_group_is_ordered_by_two_measured_numbers_divided():
    told = [Outcome("low", 1, sheet=_sheet({}, measured_t=3.5, bar=3.0)),
            Outcome("high", 1, sheet=_sheet({}, measured_t=9.0, bar=3.0)),
            Outcome("mid", 1, sheet=_sheet({}, measured_t=6.0, bar=3.0))]
    out = report(told)
    assert [row["record_id"] for row in out["groups"][CLEARED]] == \
           ["high", "mid", "low"]


def test_failures_are_grouped_by_where_they_stopped_and_not_ranked():
    told = [Outcome("a", 1, sheet=_sheet({"G2": FAIL})),
            Outcome("b", 1, sheet=_sheet({"C2": NOT_RUN})),
            Outcome("c", 1, sheet=_sheet({"C4": FAIL}))]
    out = report(told)
    stopped = out["groups"][STOPPED]
    assert len(stopped) == 3
    assert all(row["stage"] for row in stopped)
    assert len({row["stage"] for row in stopped}) == 3, "three different stages"
    assert "ladder of goodness" in out["why_failures_are_not_ranked"]


# --- money ----------------------------------------------------------------


def test_the_money_order_is_not_the_verdict_order():
    """Measured, not constructed: real records through the real seam."""
    told = inspect_many(a_whale_and_a_mouse(), "who", variants_tried=1,
                        market="cme_futures", commission=0.35)
    out = report(told)
    by = out["by_money"]
    assert by["records"] == 2
    assert by["largest_record_id"] == "whale", "it is far ahead on money"
    assert by["largest_is_in"] == STOPPED
    assert by["same_order_as_verdict"] is False
    assert by["largest_failed"], "and the report names the lines that did it"

    # And the quieter record is not merely different, it is strictly better
    # evidence: every line it fails, the whale fails too, and the whale fails
    # four more -- on 35 times the money.
    rows = {one.record_id: one for one in told}
    failed = {key: {f.code for f in rows[key].sheet.findings
                    if f.outcome == "fail"} for key in rows}
    assert failed["mouse"] < failed["whale"]
    assert money(rows["whale"].sheet) > 30 * money(rows["mouse"].sheet)


def test_a_record_that_could_not_be_priced_has_no_money_rather_than_zero():
    """Zero would read as a record that made nothing instead of one we cannot
    put a number on."""
    assert money(_sheet({}, money_made=None)) is None
    assert money(_sheet({}, money_made=500.0)) == pytest.approx(500.0)
    assert money(None) is None
    out = report([Outcome("a", 1, sheet=_sheet({}))])
    assert out["by_money"] == {"records": 0}, "no money anywhere, so no ranking"


# --- what it refuses to be ------------------------------------------------


def test_there_is_no_score_no_band_and_no_prediction():
    out = report([Outcome("a", 1, sheet=_sheet({}, measured_t=9.0, bar=3.0))])
    for word in ("score", "band", "grade", "rating"):
        assert word not in out, "a group report with a score is a leaderboard"
        assert word not in out["groups"][CLEARED][0]
    # The one number a cleared record carries is a multiple of its own bar.
    assert out["groups"][CLEARED][0]["share_of_bar"] == pytest.approx(3.0)
    assert "could not settle it" in out["not_a_prediction"]
    assert "pointed the other way" in out["not_a_prediction"]
