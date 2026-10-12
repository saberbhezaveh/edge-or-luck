"""Gate 1, and the one thing a voided sheet must not do: carry numbers."""
import pytest

from engine.gates import BACKTEST, LIVE, VOID_BANNER, g1_provenance, voided
from engine.record import read
from engine.sheet import FAIL, PASS, VOID, counts


def rows(count=3):
    return [{
        "symbol": "AAPL" if i % 2 else "MSFT",
        "entry_at": "2025-03-1{} 10:30".format(i + 2),
        "exit_at": "2025-03-1{} 15:45".format(i + 2),
        "direction": "long",
        "entry_price": 182.40, "exit_price": 184.10,
        "size": 100, "stop_price": 180.50,
    } for i in range(count)]


def a_record(provenance=LIVE):
    return read(rows(), provenance=provenance, variants_tried=40)


def test_live_fills_pass_the_gate():
    finding = g1_provenance(a_record(LIVE))
    assert finding.outcome == PASS
    assert "cannot verify it from the file" in finding.says


def test_a_backtest_fails_the_gate_and_the_sheet_says_not_valid():
    sheet = voided(a_record(BACKTEST), market="us_equity")
    assert sheet.verdict == VOID
    assert sheet.by_code("G1").outcome == FAIL
    assert "THIS SHEET IS NOT VALID" in sheet.by_code("G1").says


def test_a_voided_sheet_carries_no_number_that_could_be_screenshotted():
    """The whole point of stopping rather than printing: a figure beside the
    word void gets quoted without the word."""
    sheet = voided(a_record(BACKTEST), market="us_equity")
    assert sheet.measured_t is None
    assert sheet.bar is None
    assert sheet.trades_needed is None
    assert sheet.share_of_bar is None
    assert len(sheet.findings) == 1
    numbers = counts(sheet)
    assert numbers["checks_total"] == 0


def test_a_voided_sheet_still_says_what_was_submitted():
    """Refusing to measure is not refusing to describe."""
    sheet = voided(a_record(BACKTEST), market="us_equity")
    assert sheet.trade_count == 3
    assert sheet.symbol_count == 2
    assert sheet.variants_tried == 40


def test_voided_refuses_a_live_record_rather_than_voiding_it_quietly():
    with pytest.raises(ValueError):
        voided(a_record(LIVE), market="us_equity")


def test_the_banner_names_why_a_backtest_cannot_be_checked():
    assert "Look-ahead leaves no trace in prices" in VOID_BANNER
    assert "including us" in VOID_BANNER
