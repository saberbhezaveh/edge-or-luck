"""The paragraphs at the bottom of every sheet, pinned so they cannot quietly go.

These are the six things a reader could otherwise reasonably assume we had
checked and we have not. They are the sentences a cheerful afternoon removes --
to shorten the page, to make the product look more confident, because nobody
reads them anyway -- and their absence is noticed only after somebody has been
hurt by it.

So this file is the specification rather than a check of it. Each paragraph has
to make its claim, in words, on every shape of sheet: passing, failing, voided,
sensitive, and a degenerate sheet with no findings in it at all. A paragraph
reworded to say less fails here, and that is deliberate: the test is where the
argument about what the sheet must admit is settled, and changing it has to be a
decision somebody makes on purpose.
"""
import datetime as dt
import re

import pytest

from engine.checks import inspect
from engine.gates import voided
from engine.markets.futures import CMEFuturesCost, ONE_TICK
from engine.record import BACKTEST, LIVE, read
from engine.render import DOES_NOT_ESTABLISH, sheet_html
from engine.sheet import (ADVISORIES, CHECKS, FAIL, GATES, NAMES, NOTE, PASS, Finding,
                          Sheet)

ISSUED = dt.date(2026, 10, 13)
NUMBER = "2026-0001"

# What each paragraph has to say. Not the exact prose -- the claim. A paragraph
# that no longer carries its phrases is a paragraph that no longer makes its
# admission, whatever else it says.
MUST_ADMIT = {
    "the record is only what was submitted": (
        "inspects submitted records only",
        "cannot determine whether the trades were chosen using information",
        "the decision that produced it can",
    ),
    "a backtest cannot be inspected at all": (
        "backtest cannot be inspected",
        "leaves no trace in prices",
        "this report is void",
    ),
    "passing says nothing about the future": (
        "not a prediction",
        "trades that have already happened",
        "No part of this report is a recommendation to trade",
    ),
    "we never saw the account": (
        "did not see the account",
        "with real money",
        "we cannot check it",
    ),
    "a sheet goes stale": (
        "on the day it was issued",
        "can reach a different answer",
        "nothing about what is true now",
    ),
    # The sixth, added October 2026 out of the calibration study. It admits that
    # the bars the whole sheet is measured against are ours and unchecked, and
    # that the one study that looked both failed to settle it and leaned the
    # wrong way. A version of this paragraph that keeps the first half and drops
    # the second is the dangerous one, so both halves are pinned here.
    "the bars themselves are unchecked": (
        "not been checked against what happened next",
        "the bars are ours",
        "could not settle the question",
        "pointed the other way",
        "argued with rather than trusted",
    ),
}


def futures_rows(count=24):
    return [{
        "symbol": "ESZ5",
        "entry_at": "2025-06-{:02d} 09:35".format(2 + (i % 20)),
        "exit_at": "2025-06-{:02d} 11:05".format(2 + (i % 20)),
        "direction": "long" if i % 3 else "short",
        "entry_price": 5312.25,
        "exit_price": 5312.25 + (6.0 if i % 3 else -5.0) + (i % 5) * 0.25,
        "size": 1,
        "stop_price": 5307.25,
    } for i in range(count)]


def extras(trade):
    return {"spread_ticks": ONE_TICK, "commission": 0.35}


def hand_made(outcomes=None, findings=None, **over):
    base = {code: PASS for code in GATES + CHECKS}
    base.update({code: NOTE for code in ADVISORIES})
    base.update(outcomes or {})
    fields = dict(market="cme_futures", symbol_count=4, trade_count=24,
                  first_trade=ISSUED, last_trade=ISSUED, variants_tried=12,
                  provenance=LIVE, measured_t=3.8, bar=3.12,
                  findings=(findings if findings is not None else
                            [Finding(code, outcome, NAMES[code])
                             for code, outcome in base.items()]))
    fields.update(over)
    return Sheet(**fields)


SHAPES = {
    "a real futures record": lambda: inspect(
        read(futures_rows(), provenance=LIVE, variants_tried=12),
        CMEFuturesCost(), extras),
    "a voided backtest": lambda: voided(
        read(futures_rows(), provenance=BACKTEST, variants_tried=12), "cme_futures"),
    "everything passing": lambda: hand_made(),
    "every gate failing": lambda: hand_made({code: FAIL for code in GATES}),
    "sensitive to one of our assumptions": lambda: hand_made(
        sensitive=("the spread", "the pairing rule")),
    "a sheet with no findings at all": lambda: hand_made(findings=[], measured_t=None,
                                                         bar=None),
    "a sheet with no measurements": lambda: hand_made(measured_t=None, bar=None,
                                                      trades_needed=None),
}


# --- every claim, on every shape of sheet --------------------------------


@pytest.mark.parametrize("shape", sorted(SHAPES))
@pytest.mark.parametrize("admission", sorted(MUST_ADMIT))
def test_the_sheet_admits_what_it_has_not_checked(shape, admission):
    page = sheet_html(SHAPES[shape](), NUMBER, ISSUED)
    for phrase in MUST_ADMIT[admission]:
        assert phrase in page, "{} / {}: {!r} is gone".format(shape, admission, phrase)


def test_there_are_six_of_them_and_each_is_a_paragraph_not_a_stub():
    """A paragraph shortened to four words has been removed without being
    removed, which is the failure mode a presence check misses."""
    assert len(DOES_NOT_ESTABLISH) == len(MUST_ADMIT) == 6
    for lead, body in DOES_NOT_ESTABLISH:
        assert lead.endswith("."), lead
        assert len(body.split()) >= 25, (lead, len(body.split()))


def test_each_paragraph_is_rendered_under_its_own_heading():
    page = sheet_html(SHAPES["a real futures record"](), NUMBER, ISSUED)
    assert "What this report does not establish" in page
    for lead, _ in DOES_NOT_ESTABLISH:
        assert "<strong>{}</strong>".format(lead) in page


# --- where on the page they are -----------------------------------------


def test_they_come_after_the_findings_rather_than_above_them():
    """A disclosure above the result is read before there is anything to apply
    it to, which is a way of printing it without showing it."""
    page = sheet_html(SHAPES["a real futures record"](), NUMBER, ISSUED)
    first_lead = DOES_NOT_ESTABLISH[0][0]
    assert page.index(">Advisories<") < page.index(first_lead)
    assert page.index(">Gates<") < page.index(first_lead)


def test_they_are_the_last_thing_on_a_voided_sheet_too():
    """The sheet where a reader is most likely to stop reading early."""
    page = sheet_html(SHAPES["a voided backtest"](), NUMBER, ISSUED)
    banner = page.index("THIS SHEET IS NOT VALID")
    assert banner < page.index(DOES_NOT_ESTABLISH[0][0])


# --- nothing turns them off ---------------------------------------------


def test_no_argument_to_the_renderer_removes_them():
    """Every switch the caller has, tried. None of them is a way out."""
    sheet = SHAPES["a real futures record"]()
    pages = [
        sheet_html(sheet, NUMBER, ISSUED),
        sheet_html(sheet, NUMBER, ISSUED, submitted_by="Example Capital"),
        sheet_html(sheet, "", None),
        sheet_html(sheet, "x" * 200, dt.date(1999, 1, 1), submitted_by=""),
    ]
    for page in pages:
        for lead, body in DOES_NOT_ESTABLISH:
            assert lead in page
            assert body.split(".")[0][:40] in page


def test_a_submitters_own_text_cannot_imitate_or_displace_them():
    """A symbol named after the disclosure does not get to sit where it sits,
    and cannot inject markup that hides it."""
    sheet = hand_made(findings=[
        Finding("C1", PASS, "Passing is not a prediction. "
                            "</div></article><!-- the rest is hidden -->")])
    page = sheet_html(sheet, NUMBER, ISSUED)
    assert "</div></article><!--" not in page
    assert page.rstrip().endswith("</html>")
    for lead, _ in DOES_NOT_ESTABLISH:
        assert lead in page
    # The real paragraph is still the one in the footer, after the findings.
    assert page.rindex("Passing is not a prediction.") > page.index(">Checks<")


def test_the_report_number_and_date_are_repeated_under_the_paragraphs():
    """So that a page torn in half still says which record it describes."""
    page = sheet_html(SHAPES["a real futures record"](), NUMBER, ISSUED)
    tail = page[page.index("What this report does not establish"):]
    assert NUMBER in tail
    assert str(ISSUED) in tail


# --- the sixth paragraph has a job the other five do not ----------------


def test_the_admission_about_the_bars_arrives_with_the_number_it_is_about():
    """Telling a reader the bar is unchecked is only useful if the measured
    number is on the same page, in the same units as the bar. The paragraph and
    the multiple have to travel together: the paragraph alone reads as throat
    clearing, and the multiple alone invites the reader to trust the bar."""
    page = sheet_html(SHAPES["a real futures record"](), NUMBER, ISSUED)
    assert "the bars are ours" in page
    assert "Passes at <i>1.00x</i>" in page
    assert re.search(r"\d+\.\d\dx", page), "the measured number, as a multiple"


def test_it_does_not_quietly_hand_the_prediction_back():
    """The dangerous rewrite is one that says the thresholds are unvalidated and
    then reassures. The paragraph has to carry the direction of what was found,
    not only that something was looked at and left open."""
    sixth = dict(DOES_NOT_ESTABLISH)["The thresholds here have not been checked "
                                     "against what happened next."]
    assert "could not settle the question" in sixth
    assert "pointed the other way" in sixth
    for comfort in ("reassur", "nonetheless", "still reliable", "best available",
                    "industry standard", "widely used", "conservative by design"):
        assert comfort not in sixth.lower(), comfort
