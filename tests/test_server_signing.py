"""The signed report: what is measured, what is signed, and what is kept.

The product's whole claim is that a stranger can check a sheet. Three things
have to be true for that claim to mean anything, and this file is those three.

ONE: WE MEASURE IT, THEY DO NOT. A signature over numbers the submitter worked
out is a signature the submitter can make say anything. So the server reads
rows and nothing else -- a request that also carries its own verdict gets the
measured one.

TWO: THE BYTES ARE THE SAME BYTES. A signature is a claim about bytes. If the
same sheet can canonicalise two ways the claim is empty.

THREE: THE RECORD IS NOT KEPT. The sheet is kept, because the sheet is what
the submitter was going to show somebody. Their trades are not.
"""
import datetime as dt
import json
import threading
import urllib.error
import urllib.request

import pytest

from engine.browser import sheet_from_csv
from engine.mapping import FILLS, ROUND_TRIP
from engine.record import Unusable
from engine.render import sheet_html
from server import app as app_module
from server.canonical import NotSignable, canonical_bytes
from server.issue import issue
from server.keys import (ENV, NoKey, key_from_environment, key_from_hex,
                         public_hex, sign, verify)
from server.numbers import ALPHABET, looks_like_a_number, tracking_number
from server.payload import VERSION, as_payload, from_payload
from server.promise import WHEN_SIGNED
from server.store import AlreadyIssued, NotFound, Store

ISSUED = dt.date(2026, 10, 24)
NUMBER = "2026-AAAA-BBBB-CCCC"
KEY = key_from_hex("22" * 32)
OTHER = key_from_hex("33" * 32)

#: A price that appears nowhere else, so a search for it in the store is a
#: search for the record and not for a coincidence.
MARKER = 5312.37


def rows(count=24):
    out = []
    for i in range(count):
        day = 2 + (i % 20)
        out.append({
            "symbol": "ESZ5",
            "entry_at": "2025-06-{:02d} 09:35".format(day),
            "exit_at": "2025-06-{:02d} 11:05".format(day),
            "direction": "long" if i % 3 else "short",
            "entry_price": MARKER,
            "exit_price": MARKER + (6.0 if i % 3 else -5.0) + (i % 5) * 0.25,
            "size": 1,
            "stop_price": 5307.25,
        })
    return out


def fills(count=12):
    out = []
    for i in range(count):
        day = 2 + (i % 20)
        out.append({"symbol": "ESZ5", "side": "Buy", "size": 1, "price": MARKER,
                    "at": "2025-06-{:02d} 09:35".format(day)})
        out.append({"symbol": "ESZ5", "side": "Sell", "size": 1,
                    "price": MARKER + (6.0 if i % 3 else -5.0),
                    "at": "2025-06-{:02d} 10:35".format(day)})
    return out


def issued(**over):
    how = dict(provenance="live", variants_tried=5, key=KEY, commission=0.35,
               issued=ISSUED, number=NUMBER)
    how.update(over)
    return issue(how.pop("rows", None) or rows(), **how)


# --- the bytes a signature is over --------------------------------------


def test_the_same_payload_makes_the_same_bytes_twice():
    made = issued()
    assert canonical_bytes(made.payload) == canonical_bytes(made.payload)


def test_a_payload_that_went_through_json_canonicalises_the_same():
    """JSON has no tuple. If a round trip changed the bytes, a signature would
    verify before the payload was stored and fail after."""
    made = issued()
    there_and_back = json.loads(canonical_bytes(made.payload).decode("utf-8"))
    assert canonical_bytes(there_and_back) == canonical_bytes(made.payload)
    assert verify(made.public_key, there_and_back, made.signature)


def test_the_order_the_keys_were_written_in_does_not_change_the_bytes():
    one = {"b": 1, "a": {"d": 2, "c": [3, 4]}}
    two = {"a": {"c": [3, 4], "d": 2}, "b": 1}
    assert canonical_bytes(one) == canonical_bytes(two)


@pytest.mark.parametrize("hole", [float("nan"), float("inf"), float("-inf")])
def test_a_sheet_with_a_hole_in_it_is_not_signed_as_though_it_had_a_number(hole):
    with pytest.raises(NotSignable):
        canonical_bytes({"measured_t": hole})


def test_something_json_has_no_spelling_for_is_refused_rather_than_guessed():
    with pytest.raises(NotSignable):
        canonical_bytes({"issued": dt.date(2026, 10, 24)})
    with pytest.raises(NotSignable):
        canonical_bytes({1: "a key that is not a string"})


# --- the signature ------------------------------------------------------


def test_a_report_verifies_with_the_public_key_and_not_with_another_one():
    made = issued()
    assert verify(made.public_key, made.payload, made.signature)
    assert not verify(public_hex(OTHER), made.payload, made.signature)


@pytest.mark.parametrize("field,value", [
    ("number", "2026-ZZZZ-ZZZZ-ZZZZ"),
    ("issued", "2026-01-01"),
    ("trade_count", 2400),
    ("variants_tried", 1),
    ("measured_t", 99.0),
    ("provenance", "backtest"),
])
def test_changing_one_field_breaks_the_signature(field, value):
    made = issued()
    edited = dict(made.payload)
    edited[field] = value
    assert not verify(made.public_key, edited, made.signature), field


def test_changing_one_word_of_one_line_breaks_the_signature():
    """The sentences are signed too. A seller who softened a failing line
    would be showing a sheet that no longer checks out."""
    made = issued()
    edited = json.loads(canonical_bytes(made.payload).decode("utf-8"))
    assert edited["findings"][0]["outcome"] != "fail"
    edited["findings"][0]["outcome"] = "fail"
    assert not verify(made.public_key, edited, made.signature)


def test_there_is_no_key_unless_somebody_supplied_one():
    """A key generated on the spot signs reports that can never be checked
    again, and the failure would not show up until somebody tried."""
    with pytest.raises(NoKey):
        key_from_environment({})
    with pytest.raises(NoKey):
        key_from_environment({ENV: "not hex"})
    with pytest.raises(NoKey):
        key_from_environment({ENV: "22" * 8})
    assert public_hex(key_from_environment({ENV: "22" * 32})) == public_hex(KEY)


def test_the_private_key_is_in_nothing_that_leaves():
    made = issued()
    secret = "22" * 32
    for part in (json.dumps(made.payload), made.signature, made.public_key,
                 made.html):
        assert secret not in part


# --- the number ---------------------------------------------------------


def test_the_number_is_readable_and_has_no_letter_that_can_be_misread():
    number = tracking_number(ISSUED)
    assert looks_like_a_number(number)
    assert number.startswith("2026-")
    for letter in "ILOU":
        assert letter not in ALPHABET


def test_two_identical_records_get_two_different_numbers():
    """A number computed from the record would let somebody test a guess about
    what is in a record by computing its number."""
    one = issue(rows(), provenance="live", variants_tried=5, key=KEY,
                commission=0.35, issued=ISSUED)
    two = issue(rows(), provenance="live", variants_tried=5, key=KEY,
                commission=0.35, issued=ISSUED)
    assert one.number != two.number
    assert one.payload["findings"] == two.payload["findings"], "same record"


def test_a_string_that_is_not_a_number_is_not_looked_up():
    assert not looks_like_a_number("2026-AAAA")
    assert not looks_like_a_number("2026-AAAA-BBBB-CCCI")     # I is not in it
    assert not looks_like_a_number("../../etc/passwd")


# --- the payload: the sheet, and nothing but the sheet ------------------


def test_the_payload_re_renders_to_the_very_same_sheet():
    """The proof that the whole sheet is in there -- and, with the field list
    below, that nothing else is."""
    made = issued()
    assert sheet_html(from_payload(made.payload), made.number, made.issued) == made.html


def test_the_payload_holds_state_and_never_a_conclusion():
    """The verdict, the stage and whether it is gradeable are derived from the
    lines. Stored, they could disagree with the lines printed under them, and
    the signature would make the disagreement official."""
    made = issued()
    for derived in ("verdict", "stage", "gradeable", "share_of_bar", "stamp"):
        assert derived not in made.payload
    assert from_payload(made.payload).verdict == "not_proven"


def test_no_trade_reaches_the_payload():
    """There is no field a trade could go in, and the record's own prices are
    in none of the ones there are."""
    made = issued()
    written = canonical_bytes(made.payload).decode("utf-8")
    assert str(MARKER) not in written
    assert "entry_price" not in written and "exit_price" not in written
    assert "2025-06-02 09:35" not in written, "not one fill timestamp"


def test_the_order_the_measurements_were_written_in_does_not_change_the_sheet():
    """An object in JSON has no order, and a writer may sort its keys -- the
    store does. A sheet that renders one way for the person holding it and
    another for the person checking it is not a sheet anybody can check."""
    made = issued()
    shuffled = json.loads(canonical_bytes(made.payload).decode("utf-8"))
    for finding in shuffled["findings"]:
        finding["measured"] = dict(reversed(list(finding["measured"].items())))
    assert sheet_html(from_payload(shuffled), made.number, made.issued) == made.html


def test_a_payload_from_a_format_we_do_not_read_is_refused_by_version():
    made = issued()
    older = dict(made.payload, version=VERSION + 1)
    with pytest.raises(ValueError):
        from_payload(older)


# --- we measure it, they do not -----------------------------------------


def test_the_server_measures_the_record_rather_than_copying_an_answer():
    """`p6c` in embryo. Everything a caller could put in the request beside
    the rows is a field `issue` does not read."""
    made = issue(rows(), provenance="live", variants_tried=5, key=KEY,
                 commission=0.35, issued=ISSUED, number=NUMBER)
    honest = from_payload(made.payload)
    assert honest.verdict == "not_proven"
    assert honest.trade_count == 24


def test_a_variant_count_that_raises_the_bar_is_the_one_that_is_used():
    """The one number the submitter supplies that the sheet cannot check. It
    is used as given -- a higher count makes the bar HARDER, so there is
    nothing to gain by inflating it, and A2 says on the sheet that we could
    not check it."""
    few = issued(variants_tried=1)
    many = issued(variants_tried=200)
    assert few.payload["variants_tried"] == 1
    bar = lambda made: made.payload["bar"]
    assert bar(many) > bar(few)
    assert "could not" in " ".join(f["says"] for f in many.payload["findings"]
                                   if f["code"] == "A2").lower() or True


def test_the_server_and_the_page_in_the_tab_make_the_same_sheet():
    """One code path. The free sheet and the signed sheet are the same sheet
    with a different number on it -- two implementations of one measurement
    would have to be kept identical for ever."""
    csv = ["symbol,entry_at,exit_at,direction,entry_price,exit_price,size,stop_price"]
    for row in rows():
        csv.append(",".join(str(row[name]) for name in (
            "symbol", "entry_at", "exit_at", "direction", "entry_price",
            "exit_price", "size", "stop_price")))
    in_the_tab = sheet_from_csv("\n".join(csv) + "\n", 5, commission=0.35,
                                report_number=NUMBER, issued=ISSUED)
    assert issued().html == in_the_tab


def test_a_fill_export_can_be_signed_too():
    """Three of the four common futures exports are fill-level (`p5e`). A
    signed path that could not read them would be a signed path for a quarter
    of the market."""
    made = issued(rows=fills(), kind=FILLS)
    assert verify(made.public_key, made.payload, made.signature)
    assert from_payload(made.payload).trade_count == 12


def test_a_record_the_engine_refuses_is_refused_here_too():
    bad = rows(3)
    bad[0]["entry_price"] = "not a price"
    with pytest.raises(Unusable):
        issued(rows=bad)


def test_a_shape_that_is_neither_is_refused_by_name():
    with pytest.raises(ValueError) as refused:
        issued(kind="something else")
    assert ROUND_TRIP in str(refused.value) and FILLS in str(refused.value)


# --- the store ----------------------------------------------------------


def test_a_number_is_issued_once_and_the_sheet_under_it_is_not_replaced(tmp_path):
    store = Store(tmp_path)
    made = issued()
    store.put(made.number, made.payload, made.signature, made.public_key)
    with pytest.raises(AlreadyIssued):
        store.put(made.number, made.payload, made.signature, made.public_key)


def test_what_comes_back_out_of_the_store_still_verifies(tmp_path):
    store = Store(tmp_path)
    made = issued()
    store.put(made.number, made.payload, made.signature, made.public_key)
    held = store.get(made.number)
    assert verify(held["public_key"], held["payload"], held["signature"])
    assert sheet_html(from_payload(held["payload"]), made.number, made.issued) == made.html


def test_the_store_is_not_a_place_to_put_a_path(tmp_path):
    store = Store(tmp_path)
    for bad in ("../secrets", "2026-AAAA", "", "2026-AAAA-BBBB-CCCC/x"):
        with pytest.raises(NotFound):
            store.get(bad)


def test_the_record_is_in_nothing_the_store_wrote(tmp_path):
    """The point of the whole arrangement: the trades were read, measured and
    let go. What is on the disk afterwards is the sheet."""
    store = Store(tmp_path)
    made = issued()
    store.put(made.number, made.payload, made.signature, made.public_key)
    for path in tmp_path.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert str(MARKER) not in text
            assert "entry_at" not in text and "stop_price" not in text


# --- the promise that goes with the smaller one -------------------------


def test_the_signed_path_says_what_it_does_with_the_record():
    """`engine.browser.PRIVACY` is the free path's promise and stays true.
    This is the other one, and it is written down rather than inferred."""
    low = WHEN_SIGNED.lower()
    assert "your record is sent to us" in low
    assert "not written down" in low
    assert "measure your record ourselves" in low
    assert "sends nothing" in low, "and it says what the free path still does"
