"""The sheet as HTML: a view of the structure, and nothing but.

The failure this file exists to catch is a renderer that decides. One `if` in
the page that works out for itself what a record deserves, and the verdict lives
in two places and eventually they disagree. So the central test flips every
outcome on a sheet and asserts the page changes with it.
"""
import datetime as dt
import re

import pytest

from engine.checks import inspect
from engine.gates import VOID_BANNER, voided
from engine.markets.futures import CMEFuturesCost, ONE_TICK
from engine.record import BACKTEST, LIVE, read
from engine.render import DOES_NOT_ESTABLISH, sheet_html
from engine.sheet import (ADVISORIES, CHECKS, FAIL, GATES, NAMES, NOT_RUN, NOTE, PASS,
                          PROVEN, Finding, Sheet)

ISSUED = dt.date(2026, 10, 13)
NUMBER = "2026-0001"


def futures_rows(count=24):
    rows = []
    for i in range(count):
        rows.append({
            "symbol": "ESZ5",
            "entry_at": "2025-06-{:02d} 09:35".format(2 + (i % 20)),
            "exit_at": "2025-06-{:02d} 11:05".format(2 + (i % 20)),
            "direction": "long" if i % 3 else "short",
            "entry_price": 5312.25,
            "exit_price": 5312.25 + (6.0 if i % 3 else -5.0) + (i % 5) * 0.25,
            "size": 1,
            "stop_price": 5307.25,
        })
    return rows


def extras(trade):
    return {"spread_ticks": ONE_TICK, "commission": 0.35}


def a_sheet(provenance=LIVE, count=24):
    record = read(futures_rows(count), provenance=provenance, variants_tried=12)
    if provenance == BACKTEST:
        return voided(record, "cme_futures")
    return inspect(record, CMEFuturesCost(), extras)


def made(**over):
    """A sheet built by hand, so an outcome can be set to anything."""
    base = {code: PASS for code in GATES + CHECKS}
    base.update({code: NOTE for code in ADVISORIES})
    base.update(over)
    return Sheet(market="cme_futures", symbol_count=4, trade_count=214,
                 first_trade=dt.date(2025, 1, 2), last_trade=dt.date(2025, 12, 1),
                 variants_tried=40, provenance=LIVE,
                 findings=[Finding(code, outcome, NAMES[code], {"clustered_t": 3.8})
                           for code, outcome in base.items()],
                 measured_t=3.80, bar=3.12, trades_needed=1980)


# --- a real futures record, end to end ----------------------------------


def test_a_futures_record_renders_a_whole_sheet():
    page = sheet_html(a_sheet(), NUMBER, ISSUED)
    assert page.startswith("<!doctype html>")
    assert page.rstrip().endswith("</html>")
    assert NUMBER in page and str(ISSUED) in page
    assert "cme_futures" in page
    assert "214" not in page, "the fields come from the sheet, not from an example"
    assert "Closed trades" in page and "24" in page


def test_every_finding_reaches_the_page_with_its_code_name_and_sentence():
    sheet = a_sheet()
    page = sheet_html(sheet, NUMBER, ISSUED)
    for finding in sheet.findings:
        assert ">{}<".format(finding.code) in page
        assert finding.name.capitalize() in page
        # The sentence is the deliverable; its first clause must survive escaping.
        assert finding.says.split(",")[0][:40] in page


def test_the_three_blocks_are_present_and_in_order():
    page = sheet_html(a_sheet(), NUMBER, ISSUED)
    assert page.index(">Gates<") < page.index(">Checks<") < page.index(">Advisories<")


# --- the renderer is a view, not a second opinion ------------------------


def test_the_page_follows_the_outcomes_rather_than_deciding_them():
    """The central test. Flip the outcomes and the page has to change with them."""
    passing = sheet_html(made(), NUMBER, ISSUED)
    failing = sheet_html(made(G3=FAIL, C2=FAIL), NUMBER, ISSUED)
    assert "PASSED" in passing and "NOT PASSED" not in passing
    assert "NOT PASSED" in failing
    assert passing.count('class="chip fail"') == 0
    assert failing.count('class="chip fail"') == 2


def test_the_most_prominent_word_on_the_page_claims_the_least():
    """PROVEN is what the structure calls it. A person shown PROVEN reads "this
    makes money", which is not what any of the ten lines says."""
    passing = sheet_html(made(), NUMBER, ISSUED)
    # As a word, not as a substring: "provenance" is a different word and G1 is
    # entitled to it.
    assert not re.search(r"\bproven\b", passing, re.I)
    assert "PASSED" in passing


def test_not_passed_says_it_is_not_the_same_as_disproved():
    page = sheet_html(made(C2=FAIL), NUMBER, ISSUED)
    assert "not the same as disproved" in page
    assert "or because there is not enough of it yet" in page


def test_the_counts_on_the_page_are_the_sheets_own_counts():
    page = sheet_html(made(C1=FAIL, C2=FAIL), NUMBER, ISSUED)
    assert "<b>3 of 3</b>" in page          # gates
    assert "<b>3 of 5</b>" in page          # checks


def test_a_line_that_could_not_run_says_so_rather_than_looking_like_a_pass():
    page = sheet_html(made(C3=NOT_RUN), NUMBER, ISSUED)
    assert 'class="chip not_run"' in page
    assert "Not run" in page


# --- what it refuses to print -------------------------------------------


def test_a_voided_sheet_carries_the_banner_and_not_one_measurement():
    """A number printed beside the word void gets screenshotted without the word."""
    page = sheet_html(a_sheet(provenance=BACKTEST), NUMBER, ISSUED)
    assert "VOID" in page
    assert VOID_BANNER[:40] in page
    assert "THIS SHEET IS NOT VALID" in page
    assert "Measured against the bar" not in page
    assert "Required bar" not in page
    assert ">Gates<" not in page and ">Checks<" not in page
    assert "Clustered t" not in page


def test_a_voided_sheet_shows_no_pass_or_fail_tally():
    page = sheet_html(a_sheet(provenance=BACKTEST), NUMBER, ISSUED)
    assert "passed</span>" not in page
    assert "nothing here counts" in page


def test_the_gauge_is_absent_rather_than_empty_when_there_is_no_number():
    """An empty bar reads as a result. This is an absence."""
    page = sheet_html(made(), NUMBER, ISSUED)
    assert "Measured against the bar" in page
    blank = sheet_html(
        Sheet(market="us_equity", symbol_count=1, trade_count=3,
              first_trade=None, last_trade=None, variants_tried=4, provenance=LIVE,
              findings=[Finding(code, PASS, NAMES[code]) for code in GATES + CHECKS]
                       + [Finding(code, NOTE, NAMES[code]) for code in ADVISORIES],
              measured_t=None, bar=None),
        NUMBER, ISSUED)
    assert "Measured against the bar" not in blank
    assert "0%" not in blank


# --- the grade, and when it is withheld ---------------------------------


def test_a_sheet_sensitive_to_one_of_our_own_assumptions_says_no_grade():
    page = sheet_html(made().__class__(**dict(
        market="cme_futures", symbol_count=4, trade_count=24,
        first_trade=ISSUED, last_trade=ISSUED, variants_tried=12, provenance=LIVE,
        findings=made().findings, measured_t=3.8, bar=3.12,
        sensitive=("the spread",))), NUMBER, ISSUED)
    assert "ISSUED NO GRADE" in page
    assert "the spread" in page
    assert "would be ours and not yours" in page


def test_nothing_on_the_page_is_a_score_out_of_a_hundred():
    page = sheet_html(made(), NUMBER, ISSUED)
    assert not re.search(r"\b\d{1,3}\s*/\s*100\b", page)
    assert "out of 100" not in page


def test_the_one_number_is_a_multiple_of_the_bar_and_says_where_passing_starts():
    """A percentage reads as a score. A multiple reads as what it is: 1.22x is
    just past the bar, 0.58x is not there, and neither is a mark out of ten."""
    page = sheet_html(made(), NUMBER, ISSUED)
    assert "1.22x" in page, "3.80 measured against a bar of 3.12"
    assert "Passes at <i>1.00x</i>" in page
    assert "%" not in page.split('class="gauge"')[1].split("</div></div>")[0]


# --- the paragraphs that are always there -------------------------------


def test_what_the_report_does_not_establish_is_always_on_it():
    for sheet in (a_sheet(), a_sheet(provenance=BACKTEST), made(G1=FAIL)):
        page = sheet_html(sheet, NUMBER, ISSUED)
        for lead, body in DOES_NOT_ESTABLISH:
            assert lead in page
            assert body.split(".")[0][:50] in page


def test_the_notes_the_file_forced_on_us_reach_the_submitter():
    """A record with no stops has to be told so on its own sheet, not in a log."""
    rows = [dict(row, stop_price="") for row in futures_rows()]
    record = read(rows, provenance=LIVE, variants_tried=12)
    page = sheet_html(inspect(record, CMEFuturesCost(), extras), NUMBER, ISSUED)
    assert "What we had to tell you about this file" in page
    assert "no stop price" in page


# --- the page itself -----------------------------------------------------


def test_everything_from_the_record_is_escaped():
    sheet = made()
    nasty = Finding("C1", PASS, '<script>alert("x")</script> & co')
    sheet = sheet.__class__(**dict(
        market='us_equity"><script>', symbol_count=1, trade_count=1,
        first_trade=ISSUED, last_trade=ISSUED, variants_tried=1, provenance=LIVE,
        findings=[nasty] + [f for f in sheet.findings if f.code != "C1"],
        measured_t=1.0, bar=2.0))
    page = sheet_html(sheet, '2026-0001"><script>', ISSUED)
    assert "<script>" not in page
    assert "&lt;script&gt;" in page


def test_the_page_is_self_contained_apart_from_the_font():
    page = sheet_html(a_sheet(), NUMBER, ISSUED)
    hosts = re.findall(r'https?://([^/"]+)', page)
    assert set(hosts) <= {"fonts.gstatic.com", "fonts.googleapis.com"}, hosts
    assert "<script" not in page, "a sheet that needs javascript cannot be a document"
