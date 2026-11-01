"""Reading a stranger's export: what is accepted, and how a refusal reads.

The criterion for this task was a sentence, not a stack trace: a file with an
incomplete stop column must produce something a non-technical person can act
on. Several tests here assert the WORDING, not just the failure, because the
wording is the deliverable.
"""
import datetime as dt

import pytest

from engine.record import (ABSENT, BACKTEST, FROM_FILE, LIVE, LONG, PER_TRADE, RULE,
                           SHORT, Unusable, read)


def rows(count=3, **overrides):
    out = []
    for i in range(count):
        row = {
            "symbol": "AAPL",
            "entry_at": "2025-03-1{} 10:30".format(i + 2),
            "exit_at": "2025-03-1{} 15:45".format(i + 2),
            "direction": "long",
            "entry_price": 182.40,
            "exit_price": 184.10,
            "size": 100,
            "stop_price": 180.50,
        }
        row.update(overrides)
        out.append(row)
    return out


def test_a_clean_file_is_read():
    record = read(rows(), provenance=LIVE, variants_tried=40)
    assert len(record.trades) == 3
    assert record.stops == PER_TRADE
    assert record.usable_in_r
    assert record.trades[0].stop_distance == pytest.approx(1.90)


def test_every_problem_is_reported_at_once_not_the_first_one():
    """Someone with a 900-row export should not have to upload nine times."""
    bad = rows(3)
    bad[0]["entry_price"] = "not a price"
    bad[1]["exit_at"] = "13/40/2025"
    bad[2]["size"] = -5
    with pytest.raises(Unusable) as raised:
        read(bad, provenance=LIVE, variants_tried=1)
    assert len(raised.value.problems) == 3
    assert {p.row for p in raised.value.problems} == {1, 2, 3}


def test_a_refusal_reads_as_a_sentence_a_person_can_act_on():
    bad = rows(1)
    bad[0]["exit_at"] = "2025-03-12 09:00"      # before the entry
    with pytest.raises(Unusable) as raised:
        read(bad, provenance=LIVE, variants_tried=1)
    said = str(raised.value)
    assert said == "row 1: the exit time is before the entry time, which cannot have happened"


def test_an_unreadable_date_says_what_a_readable_one_looks_like():
    bad = rows(1)
    bad[0]["entry_at"] = "sometime tuesday"
    with pytest.raises(Unusable) as raised:
        read(bad, provenance=LIVE, variants_tried=1)
    assert "2025-03-12 10:30" in str(raised.value)


def test_a_missing_column_is_named_rather_than_crashing():
    bare = [{"symbol": "AAPL", "entry_at": "2025-03-12 10:30"}]
    with pytest.raises(Unusable) as raised:
        read(bare, provenance=LIVE, variants_tried=1)
    said = str(raised.value)
    for column in ("exit_at", "direction", "entry_price", "exit_price", "size"):
        assert column in said


# --- the stop ladder, which is the point of this task --------------------


def test_no_stop_anywhere_is_accepted_and_declared_not_refused():
    record = read(rows(stop_price=""), provenance=LIVE, variants_tried=1)
    assert record.stops == ABSENT
    assert not record.usable_in_r
    assert "no stop price" in str(record.notes[0])
    # The note used to promise that the checks needing a stop would be skipped.
    # Since 1 November 2026 none is: the record is measured against position
    # size throughout, and the note has to say that instead of the old promise.
    assert "measured against the size of the position" in str(record.notes[0])
    assert "No check is skipped" in str(record.notes[0])


def test_a_stop_rule_fills_the_gap_and_says_how_many_it_filled():
    partial = rows(3)
    partial[1]["stop_price"] = ""
    partial[2]["stop_price"] = ""
    record = read(partial, provenance=LIVE, variants_tried=1,
                  stop_rule=lambda price, direction: price * 0.99)
    assert record.stops == RULE
    assert record.usable_in_r
    assert "2 of 3 trades had no stop" in str(record.notes[0])
    assert record.trades[1].stop_price == pytest.approx(182.40 * 0.99)


def test_a_full_stop_column_beats_a_rule_that_was_also_given():
    record = read(rows(), provenance=LIVE, variants_tried=1,
                  stop_rule=lambda price, direction: price * 0.5)
    assert record.stops == PER_TRADE
    assert record.trades[0].stop_price == pytest.approx(180.50)


# --- the two questions that are not in any file --------------------------


def test_the_record_must_say_whether_it_is_live_or_a_backtest():
    with pytest.raises(Unusable) as raised:
        read(rows(), provenance="probably real", variants_tried=1)
    assert "real fills from a broker or the output of a backtest" in str(raised.value)


def test_a_backtest_is_accepted_here_and_judged_later():
    """Reading is not judging. The sheet voids a backtest; the reader does not
    refuse it, or we would never see one to void."""
    record = read(rows(), provenance=BACKTEST, variants_tried=1)
    assert record.provenance == BACKTEST


def test_zero_versions_tried_is_refused_with_the_reason():
    with pytest.raises(Unusable) as raised:
        read(rows(), provenance=LIVE, variants_tried=0)
    assert "at least 1 -- the one you are showing us" in str(raised.value)


def test_a_fractional_version_count_is_refused():
    with pytest.raises(Unusable) as raised:
        read(rows(), provenance=LIVE, variants_tried=2.5)
    assert "whole number" in str(raised.value)


# --- shapes brokers actually export --------------------------------------


def test_money_with_commas_and_a_dollar_sign_is_read():
    record = read(rows(entry_price="$1,182.40"), provenance=LIVE, variants_tried=1)
    assert record.trades[0].entry_price == pytest.approx(1182.40)


def test_sell_and_bought_are_understood_as_directions():
    assert read(rows(direction="SELL"), provenance=LIVE, variants_tried=1).trades[0].direction == SHORT
    assert read(rows(direction="Bought"), provenance=LIVE, variants_tried=1).trades[0].direction == LONG


def test_an_unknown_direction_word_is_refused_in_plain_words():
    with pytest.raises(Unusable) as raised:
        read(rows(direction="X"), provenance=LIVE, variants_tried=1)
    assert "Write long or short" in str(raised.value)


def test_an_empty_file_says_so():
    with pytest.raises(Unusable) as raised:
        read([], provenance=LIVE, variants_tried=1)
    assert "no trades in it" in str(raised.value)


# --- the commission column, when the broker's export carries one ---------


def test_a_commission_in_the_file_is_read_and_declared():
    record = read(rows(stop_price=180.50, commission=4.18), provenance=LIVE,
                  variants_tried=40)
    assert record.commissions == FROM_FILE
    assert all(trade.commission == pytest.approx(4.18) for trade in record.trades)


def test_a_file_with_no_commission_column_says_so_rather_than_assuming_zero():
    """Zero would be a claim about the broker. Absent is a fact about the file."""
    record = read(rows(), provenance=LIVE, variants_tried=40)
    assert record.commissions == ABSENT
    assert all(trade.commission is None for trade in record.trades)


def test_a_broker_that_writes_the_commission_negative_is_read_as_a_charge():
    """An Interactive Brokers flex query writes it negative and NinjaTrader
    positive. The magnitude is taken, so a rebate would read as a charge -- an
    error that can only make a record look worse."""
    record = read(rows(commission=-4.18), provenance=LIVE, variants_tried=40)
    assert all(trade.commission == pytest.approx(4.18) for trade in record.trades)


def test_a_commission_on_some_trades_and_not_others_is_used_on_none_of_them():
    """A cost charged to part of a record is not a cost model."""
    mixed = rows(3, commission=4.18)
    mixed[1]["commission"] = ""
    record = read(mixed, provenance=LIVE, variants_tried=40)
    assert record.commissions == ABSENT
    assert all(trade.commission is None for trade in record.trades)
    assert "not a cost model" in str(record.notes[-1])


def test_a_commission_that_is_not_a_number_is_a_sentence_not_a_crash():
    bad = rows(2, commission="four dollars")
    with pytest.raises(Unusable) as refused:
        read(bad, provenance=LIVE, variants_tried=1)
    assert "commission" in str(refused.value)
