"""Fills into closed positions, and the invariant that keeps the rules honest.

The one thing that must hold whatever rule is used: the TOTAL profit is
identical. FIFO and LIFO disagree about which entry a given exit belongs to,
never about how much money was made. A test on that total catches any pairing
bug that quietly creates or destroys profit, which is the failure that would
otherwise look like a result.
"""
import datetime as dt

import pytest

from engine import pairing
from engine.markets.futures import CMEFuturesCost, ONE_TICK
from engine.browser import FILLS, ROUND_TRIP, _withheld_for_open_volume, measure_rows
from engine.pairing import (FIFO, FILLED, LEFT_OPEN, LIFO, MOST_LEFT_OPEN, Fill,
                            as_record, inspected_both_ways, open_share, pair,
                            read_fills, too_much_left_open)
from engine.render import sheet_html
from engine.record import FROM_FILE, LIVE, LONG, SHORT, Unusable
from engine.sheet import ADVISORIES, CHECKS, GATES, PASS, Finding, Sheet

DAY = dt.datetime(2025, 6, 2, 9, 30)


def fill(minute, side, size, price, symbol="ESZ5", **extra):
    row = {
        "symbol": symbol,
        "at": DAY + dt.timedelta(minutes=minute),
        "side": side,
        "size": size,
        "price": price,
    }
    row.update(extra)
    return row


def profit(rows):
    """What the paired rows say was made, in points."""
    total = 0.0
    for row in rows:
        moved = row["exit_price"] - row["entry_price"]
        if row["direction"] == SHORT:
            moved = -moved
        total += moved * row["size"]
    return total


# --- the rules disagree about which entry, never about how much -----------


LADDER = [fill(0, "buy", 1, 5300.0), fill(5, "buy", 1, 5310.0),
          fill(10, "sell", 1, 5320.0), fill(15, "sell", 1, 5290.0)]


def test_first_in_first_out_closes_the_oldest_lot_first():
    fills, _ = read_fills(LADDER)
    rows, left, opened = pair(fills, FIFO)
    assert [row["entry_price"] for row in rows] == [5300.0, 5310.0]
    assert [row["exit_price"] for row in rows] == [5320.0, 5290.0]
    assert left == 0 and opened == 2


def test_last_in_first_out_closes_the_newest_and_gets_different_trades():
    fills, _ = read_fills(LADDER)
    rows, _, _ = pair(fills, LIFO)
    assert [row["entry_price"] for row in rows] == [5310.0, 5300.0]


def test_the_total_profit_is_the_same_under_both_rules():
    """The invariant. The rules reassign trades; they do not make money."""
    fills, _ = read_fills(LADDER)
    first, _, _ = pair(fills, FIFO)
    last, _, _ = pair(fills, LIFO)
    assert profit(first) == pytest.approx(profit(last))
    assert profit(first) == pytest.approx((5320 - 5300) + (5290 - 5310))


def test_an_unknown_rule_is_refused_rather_than_defaulted():
    fills, _ = read_fills(LADDER)
    with pytest.raises(ValueError, match="pairing rule"):
        pair(fills, "cheapest")


# --- partials, flips and what is left open -------------------------------


def test_a_partial_close_makes_a_trade_of_the_size_that_closed():
    fills, _ = read_fills([fill(0, "buy", 3, 5300.0), fill(5, "sell", 1, 5310.0)])
    rows, left, opened = pair(fills, FIFO)
    assert len(rows) == 1
    assert rows[0]["size"] == 1
    assert left == 2 and opened == 3


def test_a_fill_that_closes_a_position_and_flips_it_opens_the_other_side():
    fills, _ = read_fills([fill(0, "buy", 1, 5300.0), fill(5, "sell", 2, 5310.0)])
    rows, left, opened = pair(fills, FIFO)
    assert len(rows) == 1 and rows[0]["direction"] == LONG
    assert left == 1, "the extra contract sold is a new short, still open"
    assert opened == 2


def test_the_share_left_open_is_reported_and_has_a_threshold():
    assert open_share(2, 10) == pytest.approx(0.2)
    assert open_share(0, 0) == 0.0
    assert too_much_left_open(2, 10)
    assert not too_much_left_open(1, 100)
    assert MOST_LEFT_OPEN == pytest.approx(0.10)


def test_the_record_says_what_was_left_open_and_that_it_flatters_not_harms():
    """A trade held because it is losing has no exit here. The sheet does not
    get to be quiet about that."""
    rows = [fill(0, "buy", 10, 5300.0), fill(5, "sell", 1, 5310.0),
            fill(10, "buy", 1, 5290.0), fill(15, "sell", 1, 5295.0)]
    record = as_record(rows, provenance=LIVE, variants_tried=12)
    said = str(record.notes[-1])
    assert "still open at the end" in said
    assert "flatters a record rather than harming it" in said
    assert "PROVISIONAL" in said


def _many_fills(pairs=14, left_open=0):
    """Enough closed round trips for a sheet, plus buys nobody ever sold."""
    rows = []
    for i in range(pairs):
        minute = 60 * i
        move = 6.0 if i % 3 else -5.0
        rows.append(fill(minute, "buy", 1, 5300.0))
        rows.append(fill(minute + 30, "sell", 1, 5300.0 + move))
    for j in range(left_open):
        rows.append(fill(10_000 + j, "buy", 1, 5300.0))
    return rows


def test_a_record_mostly_still_open_is_issued_no_grade_and_not_only_told_so():
    """The promise the sheet has always made, kept since 1 November 2026.

    The share was computed, printed in a note and handed to the page from the
    day pairing was written, and `Sheet.gradeable` never saw it -- so a record
    with a quarter of its volume still open could come out PROVEN and gradeable
    while its own note promised it no grade above 10%. Found by the first real
    record that ever reached PROVEN.
    """
    kept = measure_rows(_many_fills(), LIVE, 1, "cme_futures", 0.35, FILLS).sheet
    assert LEFT_OPEN not in kept.sensitive

    thin = measure_rows(_many_fills(left_open=10), LIVE, 1,
                        "cme_futures", 0.35, FILLS).sheet
    assert LEFT_OPEN in thin.sensitive


def _cleared_sheet():
    """A sheet that passed every line, built rather than found.

    Needed because no synthetic record reaches PROVEN, and `gradeable is False`
    on a record that is NOT_PROVEN anyway proves nothing -- the same trap as the
    risk-engine guards that had never once fired.
    """
    codes = list(GATES) + list(CHECKS) + list(ADVISORIES)
    return Sheet(market="cme_futures", symbol_count=3, trade_count=400,
                 first_trade=DAY, last_trade=DAY, variants_tried=1,
                 provenance=LIVE, measured_t=4.0, bar=3.0,
                 findings=[Finding(code, PASS, "fine") for code in codes])


def test_the_open_share_is_what_takes_the_grade_off_a_record_that_cleared():
    """The property that matters, on a sheet that would otherwise be graded."""
    cleared = _cleared_sheet()
    assert cleared.verdict == "proven" and cleared.gradeable is True
    withheld = _withheld_for_open_volume(cleared, (4.0, 10.0))
    assert withheld.verdict == "proven", "the verdict is not what changes"
    assert withheld.gradeable is False
    assert withheld.sensitive == (LEFT_OPEN,)
    assert _withheld_for_open_volume(cleared, (0.5, 10.0)).gradeable is True


def test_the_open_share_withholds_a_grade_through_the_round_trip_door_too():
    """A caller that paired the fills itself -- the real-record study does, so
    it can attach a funding ledger -- hands the share in. Without that the study
    was measuring on a path the product does not have."""
    rows, left_open, opened = pair(read_fills(_many_fills(left_open=10))[0], FIFO)
    closed = measure_rows(rows, LIVE, 1, "cme_futures", 0.35, ROUND_TRIP).sheet
    withheld = measure_rows(rows, LIVE, 1, "cme_futures", 0.35, ROUND_TRIP,
                            None, (left_open, opened)).sheet
    assert LEFT_OPEN not in closed.sensitive, "nothing else can know the share"
    assert LEFT_OPEN in withheld.sensitive
    assert withheld.gradeable is False


def test_the_sheet_does_not_blame_the_open_share_on_a_verdict_that_moved():
    """Two kinds of withholding, two sentences. The old single sentence said the
    verdict changed when we changed an assumption, which is false of a record
    that is simply unfinished -- and a report that names the wrong cause is as
    bad as a broken rule."""
    thin = measure_rows(_many_fills(left_open=10), LIVE, 1,
                        "cme_futures", 0.35, FILLS).sheet
    page = sheet_html(thin, "PREVIEW", dt.date(2026, 11, 1))
    assert "ISSUED NO GRADE" in page
    assert "still open at the end of the file" in page
    assert "changed our own assumption" not in page


def test_a_file_in_which_nothing_closed_is_refused_with_a_sentence():
    with pytest.raises(Unusable, match="no completed trade"):
        as_record([fill(0, "buy", 1, 5300.0)], provenance=LIVE, variants_tried=1)


# --- a roll is two instruments ------------------------------------------


def test_a_contract_roll_is_not_paired_against_itself():
    """Selling September and buying December is a roll, not a closed position.
    Lots are kept per symbol as written, expiry code included."""
    rows = [fill(0, "buy", 1, 5300.0, symbol="ESU5"),
            fill(5, "buy", 1, 5310.0, symbol="ESZ5")]
    fills, _ = read_fills(rows)
    paired, left, opened = pair(fills, FIFO)
    assert paired == []
    assert left == 2 and opened == 2


# --- the side column, where a wrong reading reverses everything ----------


@pytest.mark.parametrize("written", ["buy", "Buy", "B", "BOT", "long", "1"])
def test_the_words_brokers_use_for_a_buy(written):
    fills, _ = read_fills([fill(0, written, 1, 5300.0), fill(5, "sell", 1, 5310.0)])
    assert fills[0].side == "buy"


def test_bid_and_ask_are_refused_because_the_platforms_disagree():
    """One export means the order sat on the bid and bought; another means it was
    filled against the bid and sold. Guessing reverses every trade in the file."""
    with pytest.raises(Unusable) as refused:
        read_fills([fill(0, "Bid", 1, 5300.0), fill(5, "Ask", 1, 5310.0)])
    said = str(refused.value)
    assert "reverse every trade" in said
    assert "we will not guess" in said


def test_a_signed_quantity_is_read_by_its_magnitude_and_the_side_column_decides():
    fills, _ = read_fills([fill(0, "buy", 1, 5300.0), fill(5, "sell", -1, 5310.0)])
    assert [f.size for f in fills] == [1, 1]
    rows, left, _ = pair(fills, FIFO)
    assert len(rows) == 1 and left == 0


def test_a_zero_size_row_is_a_sentence_not_a_trade():
    with pytest.raises(Unusable, match="nothing was filled"):
        read_fills([fill(0, "buy", 0, 5300.0)])


# --- rows that are not fills at all --------------------------------------


def test_cancelled_and_rejected_rows_are_dropped_and_counted():
    rows = [fill(0, "buy", 1, 5300.0, status="Filled"),
            fill(2, "buy", 9, 5305.0, status="Cancelled"),
            fill(3, "sell", 9, 5306.0, status="Rejected"),
            fill(5, "sell", 1, 5310.0, status="Filled")]
    fills, notes = read_fills(rows)
    assert len(fills) == 2
    assert "2 rows were not fills" in str(notes[0])


def test_every_status_word_the_exports_use_for_a_fill_is_accepted():
    for word in FILLED:
        fills, _ = read_fills([fill(0, "buy", 1, 5300.0, status=word)])
        assert len(fills) == 1


def test_a_file_of_nothing_but_cancellations_is_refused():
    with pytest.raises(Unusable, match="none of the rows in this file is a fill"):
        read_fills([fill(0, "buy", 1, 5300.0, status="Cancelled")])


# --- the commission, apportioned ----------------------------------------


def test_a_commission_is_split_across_the_trades_a_fill_was_matched_into():
    """One buy of 2 with $8 of commission, closed by two sells of 1 with $4
    each: each trade carries half the buy's commission and all of its own sell's."""
    rows = [fill(0, "buy", 2, 5300.0, commission=8.0),
            fill(5, "sell", 1, 5310.0, commission=4.0),
            fill(10, "sell", 1, 5320.0, commission=4.0)]
    fills, _ = read_fills(rows)
    paired, _, _ = pair(fills, FIFO)
    assert [row["commission"] for row in paired] == [pytest.approx(8.0),
                                                     pytest.approx(8.0)]
    assert sum(row["commission"] for row in paired) == pytest.approx(16.0)


def test_nothing_is_charged_twice_when_part_of_a_fill_stays_open():
    """Half the buy is still open, so only half its commission is charged."""
    rows = [fill(0, "buy", 2, 5300.0, commission=8.0),
            fill(5, "sell", 1, 5310.0, commission=4.0)]
    fills, _ = read_fills(rows)
    paired, _, _ = pair(fills, FIFO)
    assert paired[0]["commission"] == pytest.approx(4.0 + 4.0)


def test_a_commission_on_only_some_fills_is_used_on_none_of_the_trades():
    rows = [fill(0, "buy", 1, 5300.0, commission=4.0),
            fill(5, "sell", 1, 5310.0),
            fill(10, "buy", 1, 5290.0, commission=4.0),
            fill(15, "sell", 1, 5295.0, commission=4.0)]
    record = as_record(rows, provenance=LIVE, variants_tried=12)
    assert record.commissions != FROM_FILE
    assert all(trade.commission is None for trade in record.trades)


def test_a_record_whose_every_fill_carried_one_keeps_it():
    rows = [fill(0, "buy", 1, 5300.0, commission=4.0),
            fill(5, "sell", 1, 5310.0, commission=4.0)]
    record = as_record(rows, provenance=LIVE, variants_tried=12)
    assert record.commissions == FROM_FILE
    assert record.trades[0].commission == pytest.approx(8.0)


# --- through the reader every other file goes through --------------------


def test_the_paired_record_goes_through_the_same_reader_as_any_other_file():
    rows = [fill(0, "buy", 1, 5300.0), fill(5, "sell", 1, 5310.0)]
    record = as_record(rows, provenance=LIVE, variants_tried=12)
    assert len(record.trades) == 1
    assert record.trades[0].symbol == "ESZ5"
    assert record.trades[0].direction == LONG
    assert not record.usable_in_r, "fills carry no stop, and none is invented"


def test_a_sheet_is_produced_under_both_rules_and_compared():
    """The falsification clause in code. These fills give the same verdict both
    ways, so nothing is flagged -- which is the case that must not be flagged."""
    rows = []
    for i in range(12):
        rows.append(fill(i * 10, "buy", 1, 5300.0 + i))
        rows.append(fill(i * 10 + 5, "sell", 1, 5302.0 + i))
    under_fifo, under_lifo = inspected_both_ways(
        rows, CMEFuturesCost(), LIVE, 12,
        extras_for=lambda trade: {"spread_ticks": ONE_TICK, "commission": 0.35})
    assert under_fifo.verdict == under_lifo.verdict
    assert under_fifo.sensitive == ()


def test_a_sheet_whose_verdict_moves_with_the_rule_is_not_gradeable():
    """Constructed directly, because a record that flips is rare and the field
    has to be proved to do its job when it happens."""
    from dataclasses import replace
    rows = [fill(0, "buy", 1, 5300.0), fill(5, "sell", 1, 5310.0)]
    sheet, _ = inspected_both_ways(
        rows, CMEFuturesCost(), LIVE, 12,
        extras_for=lambda trade: {"spread_ticks": ONE_TICK, "commission": 0.35})
    flagged = replace(sheet, sensitive=("pairing",))
    assert not flagged.gradeable


# --- the three real fill exports, end to end ----------------------------
#
# Headers from docs/broker-exports-futures.md -- the ones the brokers actually
# write. The point of the three tests below is the one p2d could not deliver: a
# fill-level export going in and closed positions coming out.

TRADOVATE_ROWS = [
    {"Contract": "ESZ5", "B/S": "Buy", "Fill Time": "2025-06-02 09:30:05",
     "Filled Qty": 2, "Avg Fill Price": 5300.00, "Status": "Filled"},
    {"Contract": "ESZ5", "B/S": "Sell", "Fill Time": "2025-06-02 10:15:00",
     "Filled Qty": 1, "Avg Fill Price": 5310.00, "Status": "Filled"},
    {"Contract": "ESZ5", "B/S": "Sell", "Fill Time": "2025-06-02 11:40:00",
     "Filled Qty": 1, "Avg Fill Price": 5296.00, "Status": "Filled"},
    {"Contract": "ESZ5", "B/S": "Buy", "Fill Time": "2025-06-02 11:45:00",
     "Filled Qty": 5, "Avg Fill Price": 5299.00, "Status": "Cancelled"},
]

IBKR_ROWS = [
    {"ClientAccountID": "U1", "Symbol": "ESZ5", "Trade Date": "2025-06-02",
     "Trade Time": "09:30:05", "Quantity": 1, "Trade Price": 5300.00,
     "Buy/Sell": "BUY", "IB Commission": -2.09, "Open/Close Indicator": "O"},
    {"ClientAccountID": "U1", "Symbol": "ESZ5", "Trade Date": "2025-06-02",
     "Trade Time": "10:15:00", "Quantity": -1, "Trade Price": 5310.00,
     "Buy/Sell": "SELL", "IB Commission": -2.09, "Open/Close Indicator": "C"},
]

TOPSTEPX_ROWS = [
    {"ContractName": "MESZ5", "Side": "Buy", "Size": 3, "ExecutePrice": 5301.25,
     "FilledAt": "2025-06-02 09:31:00", "PositionDisposition": "Open"},
    {"ContractName": "MESZ5", "Side": "Sell", "Size": 3, "ExecutePrice": 5304.75,
     "FilledAt": "2025-06-02 09:55:00", "PositionDisposition": "Close"},
]


def through_the_mapping(rows):
    """Headers -> fill schema -> closed positions, with nothing done by hand."""
    from engine.mapping import apply, confirm, fills_missing, headers_of, obvious_fills

    headers = headers_of(rows)
    guess = obvious_fills(headers)
    assert fills_missing(guess) == (), (headers, guess.columns)
    return apply(rows, confirm(guess))


def test_a_tradovate_orders_export_becomes_closed_positions():
    mapped = through_the_mapping(TRADOVATE_ROWS)
    record = as_record(mapped, provenance=LIVE, variants_tried=12)
    assert len(record.trades) == 2
    assert record.trades[0].entry_price == pytest.approx(5300.0)
    assert record.trades[0].exit_price == pytest.approx(5310.0)
    assert record.trades[1].exit_price == pytest.approx(5296.0)
    assert "1 rows were not fills" in str(record.notes[0])


def test_an_ibkr_execution_report_with_a_split_stamp_becomes_a_closed_position():
    """Trade Date and Trade Time are two columns. Either one stamp or both
    halves is read; half of one is refused."""
    mapped = through_the_mapping(IBKR_ROWS)
    record = as_record(mapped, provenance=LIVE, variants_tried=12)
    assert len(record.trades) == 1
    assert record.trades[0].entry_at == dt.datetime(2025, 6, 2, 9, 30, 5)
    assert record.trades[0].exit_at == dt.datetime(2025, 6, 2, 10, 15)
    assert record.trades[0].direction == LONG
    # Written negative by this broker, read as a charge, and both legs counted.
    assert record.trades[0].commission == pytest.approx(4.18)
    assert record.commissions == FROM_FILE


def test_a_topstepx_export_becomes_a_closed_position():
    mapped = through_the_mapping(TOPSTEPX_ROWS)
    record = as_record(mapped, provenance=LIVE, variants_tried=12)
    assert len(record.trades) == 1
    assert record.trades[0].symbol == "MESZ5"
    assert record.trades[0].size == 3


def test_a_date_alone_is_a_stamp_and_a_time_alone_is_not():
    """Changed by `p5o`, deliberately.

    A date with no clock used to be half a timestamp and the file was
    refused. `p5n` measured that this is the wall on four real exports out of
    the four it could name, so such a file is now read in the order its rows
    are in -- disclosed, and tested against the reverse
    (`docs/preregistration-row-order.md`). A lone TIME is still half of one:
    a clock with no day places nothing.
    """
    from engine.mapping import fills_missing, obvious_fills

    dated = obvious_fills(["Symbol", "Trade Date", "Buy/Sell", "Quantity",
                           "Trade Price"])
    assert dated.columns["date"] == "Trade Date"
    assert fills_missing(dated) == ()

    timed = obvious_fills(["Symbol", "Trade Time", "Buy/Sell", "Quantity",
                           "Trade Price"])
    assert "at" in fills_missing(timed)
    assert "time" not in timed.columns


def test_the_fill_schema_does_not_read_a_price_as_an_entry():
    """The round-trip table and the fill table disagree about what Price means,
    which is why they are two tables."""
    from engine.mapping import obvious, obvious_fills

    headers = ["Contract", "B/S", "Fill Time", "Filled Qty", "Avg Fill Price"]
    assert obvious_fills(headers).columns["price"] == "Avg Fill Price"
    assert "entry_price" not in obvious(headers).columns


# --- funding, across the positions this module invented ------------------
#
# `docs/preregistration-real-record.md`, fixed before any record was fetched.
# A payment belongs to a coin and a MOMENT and carries the position size then;
# a paired position occupies an INTERVAL; and nothing in anybody's file says
# which of our positions a payment belongs to, because our positions are ours.


def at(day, hour=0):
    return dt.datetime(2025, 6, day, hour)


def held(symbol, opened, closed, size):
    return {"symbol": symbol, "entry_at": at(opened), "exit_at": at(closed),
            "size": size}


def test_a_payment_is_split_across_what_was_open_in_proportion_to_size():
    rows = [held("BTC", 1, 3, 2), held("BTC", 2, 4, 6)]
    out, notes = pairing.with_funding(rows, [("BTC", at(2, 12), 8.0)])
    assert [one["funding"] for one in out] == [2.0, 6.0]
    assert notes == []


def test_a_payment_only_reaches_the_market_it_was_charged_in():
    rows = [held("BTC", 1, 9, 1), held("ETH", 1, 9, 1)]
    out, _ = pairing.with_funding(rows, [("ETH", at(2), 3.0)])
    assert [one["funding"] for one in out] == [0.0, 3.0]


def test_a_payment_outside_a_position_reaches_nothing_in_it():
    rows = [held("BTC", 5, 6, 1)]
    out, notes = pairing.with_funding(rows, [("BTC", at(2), 1.0)])
    assert out[0]["funding"] == 0.0
    assert notes, "and it is not silently gone"


def test_funding_that_fits_nowhere_is_reported_rather_than_dropped():
    """It is funding somebody really paid, on a position our rule did not
    reconstruct. Discarding it quietly would make a record look better than
    it was -- the one direction a cost may not be wrong in."""
    rows = [held("BTC", 1, 2, 1)]
    out, notes = pairing.with_funding(rows, [("BTC", at(8), 4.0),
                                             ("BTC", at(9), 1.0)])
    said = str(notes[0])
    assert "2 funding payments" in said and "5.00" in said
    assert "makes this record look better than it was" in said


def test_which_way_the_orphans_move_the_record_is_computed_not_assumed():
    """The first version of this sentence asserted that leaving them out made
    the record look BETTER. On the real records the orphaned totals were
    negative -- funding RECEIVED -- so it made them look worse, and the
    sentence was confidently wrong about its own arithmetic."""
    rows = [held("BTC", 1, 2, 1)]
    _, paid = pairing.with_funding(rows, [("BTC", at(8), 4.0)])
    _, got = pairing.with_funding(rows, [("BTC", at(8), -4.0)])
    assert "look better than it was" in str(paid[0])
    assert "look worse than it was" in str(got[0])


def test_one_stray_payment_is_a_payment_and_not_a_payments():
    rows = [held("BTC", 1, 2, 1)]
    _, notes = pairing.with_funding(rows, [("BTC", at(8), 4.0)])
    said = str(notes[0])
    assert "1 funding payment totalling" in said and "it fell" in said
    assert "It is left out" in said


def test_funding_received_stays_received():
    """A short in a market where longs are paying is PAID to hold. The sign
    is carried, not flattened."""
    rows = [held("BTC", 1, 9, 1)]
    out, _ = pairing.with_funding(rows, [("BTC", at(2), -7.0)])
    assert out[0]["funding"] == -7.0


def test_every_position_starts_at_nothing_rather_than_at_absent():
    """A position that was never charged funding was charged nothing, which
    is a number. Absent would make the cost model refuse the record."""
    rows = [held("BTC", 1, 2, 1)]
    out, _ = pairing.with_funding(rows, [])
    assert out[0]["funding"] == 0.0


def test_the_rows_handed_in_are_not_changed_underneath_the_caller():
    rows = [held("BTC", 1, 2, 1)]
    pairing.with_funding(rows, [("BTC", at(1, 12), 1.0)])
    assert "funding" not in rows[0]
