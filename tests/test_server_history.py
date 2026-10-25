"""A record, inspected again later, and the verdict over time.

`p6d`. A sheet issued in March says what was true in March, and a product that
can only say that is a product somebody buys once. What makes it worth
renewing is the sequence -- and the sequence is only worth looking at if the
past cannot be edited on the way.

We keep no trades, so "is this the same record" is answered by a hash chain:
each report stores the chain's root and how many trades it was computed over,
and a renewal has to contain those trades, unchanged, as its beginning. The
file here is mostly the ways that can fail.
"""
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest

from server import history as history_module
from server.continuity import continues, in_order, root_of_trades
from server.issue import DID_NOT_CONTINUE, issue
from server.keys import key_from_hex, verify
from server.page import HISTORY, NEWEST, SUPERSEDED
from server.payload import from_payload

KEY = key_from_hex("22" * 32)
ISSUED = dt.date(2026, 10, 24)
MARKER = 5312.37


def trade(day, exit_price=None):
    """One closed position, a day long, on its own day."""
    when = dt.date(2025, 6, 1) + dt.timedelta(days=day)
    return SimpleNamespace(
        symbol="ESZ5", direction="long" if day % 3 else "short",
        entry_at="{} 09:35".format(when), exit_at="{} 11:05".format(when),
        entry_price=MARKER,
        exit_price=MARKER + (6.0 if day % 3 else -5.0) if exit_price is None
        else exit_price,
        size=1, stop_price=5307.25, commission=None)


def trades(count=24):
    return [trade(day) for day in range(count)]


# --- the chain itself ---------------------------------------------------


def test_a_record_that_grew_still_begins_with_the_record_it_grew_from():
    was = trades(24)
    assert continues(trades(30), root_of_trades(was), len(was))


def test_the_order_the_broker_exported_them_in_does_not_matter():
    """One platform exports newest first and another oldest first. The order
    is ours, so the same trades give the same root either way."""
    was = trades(24)
    root = root_of_trades(was)
    assert continues(list(reversed(trades(30))), root, len(was))
    assert root_of_trades(list(reversed(was))) == root


def test_dropping_a_trade_from_the_reported_past_breaks_it():
    """The property the whole thing exists for: a submitter cannot quietly
    leave out the months that went badly and keep the history."""
    was = trades(24)
    grown = trades(30)
    del grown[7]
    assert not continues(grown, root_of_trades(was), len(was))


def test_revising_a_price_in_the_reported_past_breaks_it():
    was = trades(24)
    grown = trades(30)
    grown[7] = trade(7, exit_price=9999.0)
    assert not continues(grown, root_of_trades(was), len(was))


def test_a_trade_that_arrives_late_into_a_reported_period_breaks_it():
    """Correct rather than harsh: a trade whose exit falls inside a period
    somebody has already been shown a report on is a change to that report."""
    was = trades(24)
    grown = trades(30) + [trade(11, exit_price=5200.0)]
    assert not continues(grown, root_of_trades(was), len(was))


def test_a_record_shorter_than_the_one_before_is_not_a_continuation():
    was = trades(24)
    assert not continues(trades(12), root_of_trades(was), len(was))


def test_the_same_record_again_with_nothing_new_still_continues_itself():
    was = trades(24)
    assert continues(trades(24), root_of_trades(was), len(was))


def test_the_root_is_not_a_trade():
    """Sixty-four characters, and no price of anybody's in them."""
    root = root_of_trades(trades(24))
    assert len(root) == 64 and str(MARKER) not in root
    assert "2025-06" not in root


def test_two_different_records_do_not_share_a_root():
    assert root_of_trades(trades(24)) != root_of_trades(trades(25))


# --- issuing a renewal --------------------------------------------------


def rows(count=24):
    return [{"symbol": t.symbol, "entry_at": t.entry_at, "exit_at": t.exit_at,
             "direction": t.direction, "entry_price": t.entry_price,
             "exit_price": t.exit_price, "size": t.size,
             "stop_price": t.stop_price} for t in trades(count)]


def issued(rows_in, previous=None, number=None, on=None):
    return issue(rows_in, provenance="live", variants_tried=5, key=KEY,
                 commission=0.35, issued=on or ISSUED, number=number,
                 previous=previous)


def test_a_renewal_is_linked_and_the_link_is_inside_the_signature():
    first = issued(rows(24), number="2026-AAAA-AAAA-AAAA")
    second = issued(rows(30), previous=first.payload,
                    number="2026-BBBB-BBBB-BBBB")
    assert second.payload["continues"] == first.payload["number"]
    assert verify(second.public_key, second.payload, second.signature)

    redirected = dict(second.payload, continues="2026-ZZZZ-ZZZZ-ZZZZ")
    assert not verify(second.public_key, redirected, second.signature), (
        "a link that could be redirected afterwards is not a link")


def test_a_renewal_whose_past_changed_is_issued_but_not_linked():
    """It gets its report -- the record in front of us is a record. What it
    does not get is somebody else's history."""
    first = issued(rows(24), number="2026-AAAA-AAAA-AAAA")
    changed = rows(30)
    del changed[7]
    second = issued(changed, previous=first.payload,
                    number="2026-BBBB-BBBB-BBBB")
    assert second.payload["continues"] is None
    said = " ".join(second.payload["notes"])
    assert first.payload["number"] in said
    assert "not shown as one" in said
    assert said in second.html or "not shown as one" in second.html


def test_the_sentence_about_a_broken_chain_blames_nobody():
    """The honest reading is usually the broker: a restated fill, or a
    commission column that appeared in a later export."""
    low = DID_NOT_CONTINUE.lower()
    assert "often the broker rather than the submitter" in low
    assert "we cannot say which it was or where" in low
    assert "the earlier one is untouched" in low


def test_a_first_report_continues_nothing_and_says_so_with_a_field():
    first = issued(rows(24))
    assert first.payload["continues"] is None
    assert len(first.payload["trades_root"]) == 64


# --- the history a stranger sees ----------------------------------------


class Pretend:
    """A store, in memory, so the walk can be driven into every shape."""

    def __init__(self):
        self.reports, self.nexts = {}, {}

    def put_issued(self, made):
        self.reports[made.number] = {"payload": made.payload,
                                     "signature": made.signature,
                                     "public_key": made.public_key}
        if made.payload.get("continues"):
            self.nexts[made.payload["continues"]] = made.number

    def get(self, number):
        from server.store import NotFound
        if number not in self.reports:
            raise NotFound("no report was issued under {}".format(number))
        return self.reports[number]

    def next_after(self, number):
        return self.nexts.get(number)


def a_chain(length=3):
    store = Pretend()
    made, previous = [], None
    for step in range(length):
        one = issued(rows(24 + step * 6), previous=previous,
                     number="2026-{0}{0}{0}{0}-AAAA-AAAA".format(chr(65 + step)),
                     on=ISSUED + dt.timedelta(days=90 * step))
        store.put_issued(one)
        made.append(one)
        previous = one.payload
    return store, made


def test_the_history_comes_back_oldest_first_with_this_one_marked():
    store, made = a_chain(3)
    walked = history_module.chain(store, made[1].number)
    assert [one.number for one in walked] == [m.number for m in made]
    assert [one.is_this_one for one in walked] == [False, True, False]
    assert [one.trade_count for one in walked] == [24, 30, 36]


def test_one_report_on_its_own_is_a_history_of_one():
    store, made = a_chain(1)
    assert len(history_module.chain(store, made[0].number)) == 1


def test_a_forward_hint_is_not_enough_on_its_own():
    """The index beside a report is not signed -- anyone with the disk could
    write one -- so the report it points at has to name this one back."""
    store, made = a_chain(2)
    stray = issued(rows(24), number="2026-ZZZZ-ZZZZ-ZZZZ")
    store.put_issued(stray)
    store.nexts[made[0].number] = stray.number

    walked = history_module.chain(store, made[0].number)
    assert [one.number for one in walked] == [made[0].number]


def test_a_report_in_the_middle_that_does_not_check_out_ends_the_chain():
    """A history is worth as much as its weakest link, and skipping a bad one
    quietly would hide the thing a reader came for."""
    store, made = a_chain(3)
    store.reports[made[0].number]["payload"] = dict(
        made[0].payload, trade_count=9999)
    walked = history_module.chain(store, made[2].number)
    assert [one.number for one in walked] == [made[1].number, made[2].number]


def test_a_chain_that_points_at_itself_is_not_walked_for_ever():
    store, made = a_chain(1)
    store.nexts[made[0].number] = made[0].number
    assert len(history_module.chain(store, made[0].number)) == 1


def test_a_report_nobody_issued_has_no_history():
    store, _ = a_chain(1)
    assert history_module.chain(store, "2026-ZZZZ-ZZZZ-ZZZZ") == []


def test_what_the_page_says_about_standing_in_the_chain():
    """The three sentences a reader needs: what a history is, that this one
    has been superseded, or that it has not."""
    for said in (HISTORY, SUPERSEDED, NEWEST):
        assert said and said[0].isupper()
    assert "had to contain the report before it unchanged" in HISTORY
    assert "it moves even in a run of reports that all say the same word" in HISTORY


def test_the_history_carries_the_number_that_moves_when_the_word_does_not():
    """Three reports in a row saying NOT PASSED tell a reader nothing about
    which way the record is going. The multiple of the bar does."""
    from server.page import _multiple

    store, made = a_chain(3)
    walked = history_module.chain(store, made[0].number)
    shown = [_multiple(one) for one in walked]
    assert all(one.endswith("x") for one in shown), shown
    assert len(set(shown)) > 1, "and it is not the same number three times"
    assert _multiple(walked[0]._replace(bar=None)) == "not measured"
    assert "the newer one is the one to ask for" in SUPERSEDED
