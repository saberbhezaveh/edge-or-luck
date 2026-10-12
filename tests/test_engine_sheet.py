"""The result as data: read without rendering anything.

Every test here asks the structure a question. None of them render HTML, which
is the point of the task -- if the verdict can only be obtained by reading
English, the signing server and the verification page cannot obtain it.
"""
import datetime as dt

import pytest

from engine.sheet import (ADVISORIES, CHECKS, FAIL, GATES, NAMES, NOT_PROVEN,
                          NOT_RUN, NOTE, PASS, PROVEN, STAGE_BELOW_BAR,
                          STAGE_BELOW_LUCK, STAGE_CLEARED, STAGE_TOO_LITTLE,
                          STAGE_UNREADABLE, STAGE_VOID, VOID, Finding, Sheet,
                          counts)

FIRST = dt.date(2023, 3, 6)
LAST = dt.date(2026, 8, 28)


def sheet(outcomes=None, provenance="live", measured_t=3.80, bar=3.12, **over):
    """A sheet where everything passes, unless `outcomes` says otherwise."""
    base = {code: PASS for code in GATES + CHECKS}
    base.update({code: NOTE for code in ADVISORIES})
    base.update(outcomes or {})
    findings = [Finding(code, outcome, NAMES[code])
                for code, outcome in base.items()]
    fields = dict(market="us_equity", symbol_count=37, trade_count=214,
                  first_trade=FIRST, last_trade=LAST, variants_tried=40,
                  provenance=provenance, findings=findings,
                  measured_t=measured_t, bar=bar, trades_needed=1980)
    fields.update(over)
    return Sheet(**fields)


# --- the verdict is derived, never stored ---------------------------------


def test_everything_passing_is_proven():
    assert sheet().verdict == PROVEN


def test_one_failed_gate_ends_it_whatever_the_checks_did():
    """The hygiene-rating shape: rats do not cost two stars, they close you."""
    assert sheet({"G3": FAIL}).verdict == NOT_PROVEN


def test_one_failed_check_also_ends_it():
    assert sheet({"C3": FAIL}).verdict == NOT_PROVEN


def test_a_backtest_is_void_even_when_every_line_passed():
    void = sheet(provenance="backtest")
    assert all(f.outcome == PASS for f in void.gates + void.checks)
    assert void.verdict == VOID


def test_a_check_that_could_not_run_is_not_a_pass():
    """No stops means no R, and the honest answer is a gap, not a pass."""
    assert sheet({"C2": NOT_RUN}).verdict == NOT_PROVEN
    assert len(sheet({"C2": NOT_RUN}).not_run) == 1


def test_an_advisory_does_not_change_the_verdict():
    assert sheet({"A1": NOTE, "A2": NOTE}).verdict == PROVEN


# --- there is no score ----------------------------------------------------


def test_the_only_number_is_two_measured_quantities_divided():
    assert sheet(measured_t=1.81, bar=3.12).share_of_bar == pytest.approx(1.81 / 3.12)


def test_an_unknown_share_is_none_and_never_zero():
    """Zero would read as a result. This is an absence."""
    assert sheet(measured_t=None).share_of_bar is None
    assert sheet(bar=None).share_of_bar is None


def test_a_failed_record_is_not_gradeable_however_high_its_ratio():
    """The thing a weighted score would get wrong: the mirror fails, the
    direction carries no information, and yet the ratio looks fine."""
    strong_but_mirrored = sheet({"G3": FAIL}, measured_t=9.0, bar=3.12)
    assert strong_but_mirrored.share_of_bar > 2
    assert not strong_but_mirrored.gradeable


def test_a_cleared_record_with_a_known_ratio_is_gradeable():
    assert sheet().gradeable


# --- the stage is read off the findings -----------------------------------


def test_stage_names_what_stopped_the_record():
    assert sheet().stage == STAGE_CLEARED
    assert sheet({"C3": FAIL}).stage == STAGE_BELOW_BAR
    assert sheet({"G2": FAIL}).stage == STAGE_BELOW_LUCK
    assert sheet({"A1": FAIL}).stage == STAGE_TOO_LITTLE
    assert sheet(provenance="backtest").stage == STAGE_VOID


def test_too_little_data_outranks_the_bar_it_could_not_reach():
    """With too few trades the bar was never reachable, so saying 'below the
    bar' would blame the record for a property of the sample."""
    assert sheet({"A1": FAIL, "G2": FAIL}).stage == STAGE_TOO_LITTLE


# --- counting, which is the only summary that is honest -------------------


def test_counts_are_counting_and_nothing_else():
    numbers = counts(sheet({"G3": FAIL, "C4": FAIL, "C5": FAIL}))
    assert numbers["gates_passed"] == 2 and numbers["gates_total"] == 3
    assert numbers["checks_passed"] == 3 and numbers["checks_total"] == 5
    assert numbers["advisories"] == 2


# --- addressable --------------------------------------------------------


def test_every_line_is_addressable_by_code():
    result = sheet()
    for code in GATES + CHECKS + ADVISORIES:
        assert result.by_code(code).name == NAMES[code]
    with pytest.raises(KeyError):
        result.by_code("C9")


def test_the_failed_lines_can_be_listed_without_reading_prose():
    failed = sheet({"G3": FAIL, "C5": FAIL}).failed
    assert {f.code for f in failed} == {"G3", "C5"}


def test_the_sheet_carries_no_rendered_text():
    """If a renderer is ever needed to get the verdict, this has gone wrong."""
    result = sheet()
    assert not hasattr(result, "html")
    assert isinstance(result.verdict, str) and result.verdict in (PROVEN, NOT_PROVEN, VOID)


def test_a_line_that_could_not_be_read_is_not_called_below_the_bar():
    """Nothing fell short; something was unmeasurable. The two are not the same
    sentence, and the second one is a claim the sheet has not earned."""
    assert sheet({"G3": NOT_RUN}).stage == STAGE_UNREADABLE
    assert sheet({"C3": NOT_RUN}).stage == STAGE_UNREADABLE
    assert sheet({"C3": NOT_RUN, "C2": FAIL}).stage == STAGE_BELOW_BAR
