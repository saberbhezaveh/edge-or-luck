"""The three routes, driven over a real socket.

The module above this one proves what is signed. This one proves what the
outside world can and cannot get the server to do: post numbers instead of a
record, post a record the size of a disk, ask for a report that was never
issued, or make it answer with our own stack trace.
"""
import datetime as dt
import io
import json
import sys
import threading
import urllib.error
import urllib.request

import pytest

from server import app as app_module
from server.app import MOST_BYTES, OURS, serve
from server.keys import key_from_hex, public_hex, verify
from server.payload import from_payload
from server.store import Store

#: Every test here talks to a server it started itself, in this process, on
#: the loopback interface. `tests/conftest.py` narrows its offline guard for
#: that and leaves the rest of the internet shut.
pytestmark = pytest.mark.loopback

ISSUED = dt.date(2026, 10, 24)
KEY = key_from_hex("22" * 32)
SECRET = "22" * 32
MARKER = 5312.37


def rows(count=24):
    return [{
        "symbol": "ESZ5",
        "entry_at": "2025-06-{:02d} 09:35".format(2 + (i % 20)),
        "exit_at": "2025-06-{:02d} 11:05".format(2 + (i % 20)),
        "direction": "long" if i % 3 else "short",
        "entry_price": MARKER,
        "exit_price": MARKER + (6.0 if i % 3 else -5.0) + (i % 5) * 0.25,
        "size": 1, "stop_price": 5307.25,
    } for i in range(count)]


@pytest.fixture
def running(tmp_path):
    httpd = serve(KEY, Store(tmp_path), port=0, today=lambda: ISSUED)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[0], httpd.server_address[1]
    try:
        yield "http://{}:{}".format(host, port), tmp_path
    finally:
        httpd.shutdown()


def post(where, body, raw=None, length=None):
    data = raw if raw is not None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(where, data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
    if length is not None:
        request.add_header("Content-Length", str(length))
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return answer.status, json.loads(answer.read().decode("utf-8"))
    except urllib.error.HTTPError as refused:
        return refused.code, json.loads(refused.read().decode("utf-8"))


def get(where):
    try:
        with urllib.request.urlopen(where, timeout=30) as answer:
            return answer.status, json.loads(answer.read().decode("utf-8"))
    except urllib.error.HTTPError as refused:
        return refused.code, json.loads(refused.read().decode("utf-8"))


def a_record(**over):
    body = {"rows": rows(), "provenance": "live", "variants_tried": 5,
            "commission": 0.35}
    body.update(over)
    return body


# --- the thing working --------------------------------------------------


def test_a_record_goes_in_and_a_signed_numbered_sheet_comes_out(running):
    where, _ = running
    code, got = post(where + "/issue", a_record())
    assert code == 200 and got["ok"]
    assert verify(got["public_key"], got["payload"], got["signature"])
    assert got["issued"] == ISSUED.isoformat()
    assert got["number"] in got["sheet"], "the number is on the sheet"
    assert from_payload(got["payload"]).trade_count == 24


def test_the_report_can_be_fetched_again_by_its_number(running):
    where, _ = running
    _, made = post(where + "/issue", a_record())
    code, held = get(where + "/report/" + made["number"])
    assert code == 200
    assert held["payload"] == made["payload"]
    assert verify(held["public_key"], held["payload"], held["signature"])


def test_a_number_nobody_issued_is_not_found(running):
    where, _ = running
    code, said = get(where + "/report/2026-ZZZZ-ZZZZ-ZZZZ")
    assert code == 404 and "no report was issued" in " ".join(said["refused"])


def test_the_public_key_is_served_and_the_private_one_is_not(running):
    where, _ = running
    code, got = get(where + "/key")
    assert code == 200 and got["public_key"] == public_hex(KEY)
    assert SECRET not in json.dumps(got)
    assert "record is sent to us" in got["when_signed"]


# --- what the outside world cannot do -----------------------------------


def test_posting_an_answer_instead_of_a_record_gets_the_measured_one(running):
    """The whole reason the record is sent at all. A caller who puts a verdict,
    a t and a set of findings in the request is putting them in fields nothing
    reads."""
    where, _ = running
    code, got = post(where + "/issue", a_record(
        verdict="proven", measured_t=99.0, bar=0.1,
        findings=[{"code": "G1", "outcome": "pass", "says": "trust me",
                   "measured": {}}]))
    assert code == 200
    sheet = from_payload(got["payload"])
    assert sheet.verdict == "not_proven"
    assert "trust me" not in got["sheet"]
    assert got["payload"]["measured_t"] != 99.0


def test_a_record_with_no_version_count_is_refused_by_name(running):
    where, _ = running
    body = a_record()
    del body["variants_tried"]
    code, said = post(where + "/issue", body)
    assert code == 400 and "versions were tried" in " ".join(said["refused"])


def test_a_request_with_no_rows_in_it_is_refused(running):
    where, _ = running
    for body in ({"provenance": "live", "variants_tried": 5},
                 a_record(rows=[])):
        code, said = post(where + "/issue", body)
        assert code == 400 and "no rows" in " ".join(said["refused"])


def test_something_that_is_not_json_is_a_sentence_and_not_a_crash(running):
    where, _ = running
    code, said = post(where + "/issue", None, raw=b"\xff\xfe not json")
    assert code == 400 and "not JSON" in " ".join(said["refused"])


def test_a_record_bigger_than_the_endpoint_takes_is_refused_by_size(running):
    where, _ = running
    code, said = post(where + "/issue", None, raw=b"x" * 32,
                      length=MOST_BYTES + 1)
    assert code == 413
    assert "{:,}".format(MOST_BYTES) in " ".join(said["refused"])


def test_a_record_the_engine_refuses_comes_back_as_its_own_sentences(running):
    where, _ = running
    bad = rows(3)
    bad[0]["entry_price"] = "not a price"
    code, said = post(where + "/issue", a_record(rows=bad))
    assert code == 400
    joined = " ".join(said["refused"])
    assert "not a price" in joined
    assert "Traceback" not in joined and "server/" not in joined


def test_there_is_nothing_at_any_other_address(running):
    where, _ = running
    assert get(where + "/")[0] == 404
    assert get(where + "/store")[0] == 404
    assert post(where + "/sign", a_record())[0] == 404


def test_a_bug_of_ours_is_not_a_message_to_a_stranger(running, monkeypatch):
    """`p3e`'s rule, at the edge of the network. Our mistake gets a sentence
    we wrote; it does not get our source code."""
    where, _ = running

    def broken(*args, **kwargs):
        raise RuntimeError("the inside of our server, which is not their business")

    monkeypatch.setattr(app_module, "issue", broken)
    code, said = post(where + "/issue", a_record())
    assert code == 500
    assert said["refused"] == [OURS]
    assert "not their business" not in json.dumps(said)


# --- and what is not left behind ----------------------------------------


def test_the_record_is_not_written_to_the_store(running):
    where, store = running
    post(where + "/issue", a_record())
    written = [path for path in store.rglob("*") if path.is_file()]
    assert written, "the report itself is kept"
    for path in written:
        text = path.read_text(encoding="utf-8")
        assert str(MARKER) not in text and "entry_at" not in text


def test_nothing_from_the_request_reaches_the_log(running, capfd):
    """A request body here IS somebody's trading record, and the handler's
    default is to log the request line to stderr."""
    where, _ = running
    _, got = post(where + "/issue", a_record())
    get(where + "/report/" + got["number"])
    out, err = capfd.readouterr()
    assert str(MARKER) not in out + err
    assert got["number"] not in out + err, "nor the number that fetches it"
