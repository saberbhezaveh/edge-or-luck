"""The three routes, driven over a real socket.

The module above this one proves what is signed. This one proves what the
outside world can and cannot get the server to do: post numbers instead of a
record, post a record the size of a disk, ask for a report that was never
issued, or make it answer with our own stack trace.
"""
import datetime as dt
import io
import json
import os
import sys
import threading
import urllib.error
import urllib.request

import pytest
from typing import NamedTuple

from server import app as app_module
from server.app import MOST_BYTES, OURS, serve
from server.keys import key_from_hex, public_hex, verify
from server.payload import from_payload
from server.store import Store
from server.tokens import Tokens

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
    """A server, a store, and a gate with one token in it.

    The reports and the token fingerprints go in two directories, because the
    tests below walk the report directory looking for things that must not be
    in it and a fingerprint is not one of them.
    """
    sheets, minted = tmp_path / "sheets", tmp_path / "tokens"
    tokens = Tokens(minted)
    httpd = serve(KEY, Store(sheets), tokens, port=0, today=lambda: ISSUED)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[0], httpd.server_address[1]
    try:
        yield Running("http://{}:{}".format(host, port), sheets, tokens)
    finally:
        httpd.shutdown()


#: `run.post(...)` mints a fresh token unless one is named. Every test that
#: wanted a report before `p6c1` wants a report and a token now.
MINT = object()


class Running(NamedTuple):
    """What the fixture hands over: an address, a report store, a gate."""
    where: str
    store: object
    tokens: Tokens

    def token(self):
        return self.tokens.mint("a test")

    def post(self, body, path="/issue", raw=None, length=None, token=MINT):
        return post(self.where + path, body, raw=raw, length=length,
                    token=self.token() if token is MINT else token)

    def __iter__(self):
        return iter((self.where, self.store))


def post(where, body, raw=None, length=None, token=None):
    data = raw if raw is not None else json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = "Bearer {}".format(token)
    request = urllib.request.Request(where, data=data, method="POST",
                                     headers=headers)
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
    run = running
    where = run.where
    code, got = run.post(a_record())
    assert code == 200 and got["ok"]
    assert verify(got["public_key"], got["payload"], got["signature"])
    assert got["issued"] == ISSUED.isoformat()
    assert got["number"] in got["sheet"], "the number is on the sheet"
    assert from_payload(got["payload"]).trade_count == 24


def test_what_comes_back_includes_the_link_to_send_to_a_stranger(running):
    """The thing the submitter is really buying: an address somebody who does
    not believe them can open."""
    run = running
    where = run.where
    _, made = run.post(a_record())
    assert made["verify"].endswith("/verify/" + made["number"])
    code, page = html_get(made["verify"])
    assert code == 200 and made["number"] in page


def test_the_report_can_be_fetched_again_by_its_number(running):
    run = running
    where = run.where
    _, made = run.post(a_record())
    code, held = get(where + "/report/" + made["number"])
    assert code == 200
    assert held["payload"] == made["payload"]
    assert verify(held["public_key"], held["payload"], held["signature"])


def test_a_number_nobody_issued_is_not_found(running):
    run = running
    where = run.where
    code, said = get(where + "/report/2026-ZZZZ-ZZZZ-ZZZZ")
    assert code == 404 and "no report was issued" in " ".join(said["refused"])


def test_the_public_key_is_served_and_the_private_one_is_not(running):
    run = running
    where = run.where
    code, got = get(where + "/key")
    assert code == 200 and got["public_key"] == public_hex(KEY)
    assert SECRET not in json.dumps(got)
    assert "record is sent to us" in got["when_signed"]


# --- what the outside world cannot do -----------------------------------


def test_posting_an_answer_instead_of_a_record_gets_the_measured_one(running):
    """The whole reason the record is sent at all. A caller who puts a verdict,
    a t and a set of findings in the request is putting them in fields nothing
    reads."""
    run = running
    where = run.where
    code, got = run.post(a_record(
        verdict="proven", measured_t=99.0, bar=0.1,
        findings=[{"code": "G1", "outcome": "pass", "says": "trust me",
                   "measured": {}}]))
    assert code == 200
    sheet = from_payload(got["payload"])
    assert sheet.verdict == "not_proven"
    assert "trust me" not in got["sheet"]
    assert got["payload"]["measured_t"] != 99.0


def test_a_record_with_no_version_count_is_refused_by_name(running):
    run = running
    where = run.where
    body = a_record()
    del body["variants_tried"]
    code, said = run.post(body)
    assert code == 400 and "versions were tried" in " ".join(said["refused"])


def test_a_request_with_no_rows_in_it_is_refused(running):
    run = running
    where = run.where
    for body in ({"provenance": "live", "variants_tried": 5},
                 a_record(rows=[])):
        code, said = run.post(body)
        assert code == 400 and "no rows" in " ".join(said["refused"])


def test_something_that_is_not_json_is_a_sentence_and_not_a_crash(running):
    run = running
    where = run.where
    code, said = run.post(None, raw=b"\xff\xfe not json")
    assert code == 400 and "not JSON" in " ".join(said["refused"])


def test_a_record_bigger_than_the_endpoint_takes_is_refused_by_size(running):
    run = running
    where = run.where
    code, said = run.post(None, raw=b"x" * 32,
                      length=MOST_BYTES + 1)
    assert code == 413
    assert "{:,}".format(MOST_BYTES) in " ".join(said["refused"])


def test_a_record_the_engine_refuses_comes_back_as_its_own_sentences(running):
    run = running
    where = run.where
    bad = rows(3)
    bad[0]["entry_price"] = "not a price"
    code, said = run.post(a_record(rows=bad))
    assert code == 400
    joined = " ".join(said["refused"])
    assert "not a price" in joined
    assert "Traceback" not in joined and "server/" not in joined


def test_there_is_nothing_at_any_other_address(running):
    run = running
    where = run.where
    assert get(where + "/")[0] == 404
    assert get(where + "/store")[0] == 404
    assert post(where + "/sign", a_record(), token=run.token())[0] == 404


def test_a_bug_of_ours_is_not_a_message_to_a_stranger(running, monkeypatch):
    """`p3e`'s rule, at the edge of the network. Our mistake gets a sentence
    we wrote; it does not get our source code."""
    run = running
    where = run.where

    def broken(*args, **kwargs):
        raise RuntimeError("the inside of our server, which is not their business")

    monkeypatch.setattr(app_module, "issue", broken)
    code, said = run.post(a_record())
    assert code == 500
    assert said["refused"] == [OURS]
    assert "not their business" not in json.dumps(said)


# --- and what is not left behind ----------------------------------------


def test_the_record_is_not_written_to_the_store(running):
    run = running
    where, store = run.where, run.store
    run.post(a_record())
    written = [path for path in store.rglob("*") if path.is_file()]
    assert written, "the report itself is kept"
    for path in written:
        text = path.read_text(encoding="utf-8")
        assert str(MARKER) not in text and "entry_at" not in text


def test_nothing_from_the_request_reaches_the_log(running, capfd):
    """A request body here IS somebody's trading record, and the handler's
    default is to log the request line to stderr."""
    run = running
    where = run.where
    _, got = run.post(a_record())
    get(where + "/report/" + got["number"])
    out, err = capfd.readouterr()
    assert str(MARKER) not in out + err
    assert got["number"] not in out + err, "nor the number that fetches it"


# --- p6c1: the gate in front of issuing ---------------------------------
#
# Until this, anybody who could reach /issue could have a signed report. The
# gate goes in before the seller does, so that when Stripe arrives it calls
# `mint` and nothing else -- and so that nothing in a browser can grant itself
# a report, which is p6c's criterion.


def test_a_report_needs_a_token_and_says_so_without_being_rude(running):
    run = running
    code, said = run.post(a_record(), token=None)
    assert code == 401
    assert said["refused"] == [app_module.NO_TOKEN]
    assert "free report" in app_module.NO_TOKEN, "and it names what is free"
    assert not list(run.store.glob("*")) if run.store.exists() else True


def test_a_token_nobody_minted_buys_nothing(running):
    run = running
    code, said = run.post(a_record(), token="a token I made up myself")
    assert code == 402 and said["refused"] == [app_module.NOT_A_TOKEN]


def test_a_scheme_that_is_not_bearer_is_not_a_token(running):
    run = running
    code, _ = run.post(a_record(), token=None)
    assert code == 401
    request = urllib.request.Request(
        run.where + "/issue", data=json.dumps(a_record()).encode(),
        method="POST", headers={"Authorization": "Basic " + run.token()})
    try:
        urllib.request.urlopen(request, timeout=30)
        raise AssertionError("a Basic header bought a report")
    except urllib.error.HTTPError as refused:
        assert refused.code == 401


def test_one_token_is_one_report(running):
    run = running
    token = run.token()
    first, made = run.post(a_record(), token=token)
    assert first == 200
    again, said = run.post(a_record(), token=token)
    assert again == 402 and said["refused"] == [app_module.SPENT]
    assert len(list(run.store.glob("*.json"))) == 1


def test_a_token_in_the_address_is_not_read(running):
    """An address ends up in logs, in history and in the Referer of whatever
    it links to. A credential in an address is a credential that has been
    copied."""
    run = running
    code, said = post(run.where + "/issue?token=" + run.token(), a_record(),
                      token=None)
    assert code == 401 and said["refused"] == [app_module.NO_TOKEN]


def test_a_record_we_refused_does_not_cost_a_token(running):
    """Somebody whose export has a bad row has made a mistake, not a
    purchase."""
    run = running
    token = run.token()
    bad = rows(3)
    bad[0]["entry_price"] = "not a price"
    refused, _ = run.post(a_record(rows=bad), token=token)
    assert refused == 400

    code, made = run.post(a_record(), token=token)
    assert code == 200, "the same token still works"
    assert made["number"]


def test_a_bug_of_ours_does_not_cost_a_token_either(running, monkeypatch):
    run = running
    token = run.token()

    def broken(*args, **kwargs):
        raise RuntimeError("ours")

    monkeypatch.setattr(app_module, "issue", broken)
    assert run.post(a_record(), token=token)[0] == 500
    monkeypatch.undo()
    assert run.post(a_record(), token=token)[0] == 200


def test_the_token_is_in_nothing_that_is_kept_or_shown(running):
    run = running
    token = run.token()
    _, made = run.post(a_record(), token=token)
    _, page = html_get(run.where + "/verify/" + made["number"])
    _, held = get(run.where + "/report/" + made["number"])
    assert token not in json.dumps(made)
    assert token not in page and token not in json.dumps(held)
    for path in run.store.rglob("*"):
        if path.is_file():
            assert token not in path.read_text(encoding="utf-8")
    for path in run.tokens.directory.rglob("*"):
        assert token not in path.read_text(encoding="utf-8"), (
            "not even in the gate's own files: what is kept is a fingerprint")


def test_reading_a_report_needs_no_token_at_all(running):
    """The page a stranger opens is the product. Asking them for anything
    would be asking the wrong person for it."""
    run = running
    _, made = run.post(a_record())
    assert html_get(run.where + "/verify/" + made["number"])[0] == 200
    assert get(run.where + "/report/" + made["number"])[0] == 200
    assert get(run.where + "/key")[0] == 200


# --- p6b: the page a stranger opens -------------------------------------
#
# "the verification link opens in a private window and shows the same
# verdict" -- the
# verification link opens in a browser that has never been here, with no
# account and nothing stored, and shows the same verdict. These drive it over
# the socket; tests/test_browser_port.py opens it in a real browser.


def html_get(where):
    try:
        with urllib.request.urlopen(where, timeout=30) as answer:
            return answer.status, answer.read().decode("utf-8")
    except urllib.error.HTTPError as refused:
        return refused.code, refused.read().decode("utf-8")


def test_the_page_shows_the_same_verdict_the_report_was_issued_with(running):
    run = running
    where = run.where
    _, made = run.post(a_record())
    code, page = html_get(where + "/verify/" + made["number"])
    assert code == 200
    assert made["number"] in page
    assert "NOT PASSED" in page, "the stamp, in the HTML itself"
    assert from_payload(made["payload"]).verdict == "not_proven"


def test_the_verdict_is_in_the_html_and_does_not_need_a_script(running):
    """A page that needs JavaScript to say what it says cannot be read with
    scripts off and cannot be saved and shown later."""
    run = running
    where = run.where
    _, made = run.post(a_record())
    _, page = html_get(where + "/verify/" + made["number"])
    assert "<script" not in page.lower()


def test_the_page_fetches_nothing_from_anywhere(running):
    """No font, no stylesheet, no analytics. Opening a report must not tell
    anybody it was opened beyond the request that fetched it."""
    run = running
    where = run.where
    _, made = run.post(a_record())
    _, page = html_get(where + "/verify/" + made["number"])
    import re

    for attribute in re.findall(r'(?:src|href)="([^"]*)"', page):
        assert attribute.startswith("/"), attribute
    for outside in ("<link", "<script", "@import", "url(", "<img"):
        assert outside not in page.lower(), outside
    # The only address written out is inside the copyable command, which is a
    # <pre> somebody reads, not something the browser fetches.
    outside_the_recipe = re.sub(r"<pre>.*?</pre>", "", page, flags=re.S)
    assert "http" not in outside_the_recipe


def test_the_sheet_served_to_the_stranger_is_the_sheet_that_was_issued(running):
    run = running
    where = run.where
    _, made = run.post(a_record())
    code, sheet = html_get(where + "/verify/{}/sheet".format(made["number"]))
    assert code == 200
    assert sheet == made["sheet"], "byte for byte, not a re-rendering"


def test_a_number_nobody_issued_gets_a_page_and_not_a_stack_trace(running):
    run = running
    where = run.where
    code, page = html_get(where + "/verify/2026-ZZZZ-ZZZZ-ZZZZ")
    assert code == 404
    assert "No report was issued under that number" in page
    assert "Traceback" not in page


def test_the_form_sends_the_visitor_to_a_link_they_can_keep(running):
    run = running
    where = run.where
    _, made = run.post(a_record())
    code, page = html_get(where + "/verify?number=" + made["number"].lower())
    assert code == 200, "the redirect is followed"
    assert made["number"] in page, "and upper-cased on the way"


def test_the_empty_form_asks_for_a_number(running):
    run = running
    where = run.where
    code, page = html_get(where + "/verify")
    assert code == 200
    assert "Report number" in page and "What the signature means" in page


def test_a_report_whose_signature_does_not_check_out_is_not_shown(running):
    """The most important one here. A stored copy that was altered is not
    rendered with a warning beside it -- our own page is the last place a
    forgery should be shown legibly."""
    run = running
    where, store = run.where, run.store
    _, made = run.post(a_record())
    path = store / "{}.json".format(made["number"])
    held = json.loads(path.read_text(encoding="utf-8"))
    held["payload"]["trade_count"] = 2400
    path.write_text(json.dumps(held), encoding="utf-8")

    code, page = html_get(where + "/verify/" + made["number"])
    assert "DOES NOT CHECK OUT" in page
    assert "NOT PASSED" not in page and "2,400" not in page
    assert "<iframe" not in page, "and the sheet is not drawn at all"

    code, sheet = html_get(where + "/verify/{}/sheet".format(made["number"]))
    assert "DOES NOT CHECK OUT" in sheet, "nor served on its own"


def test_the_page_says_how_to_check_it_without_the_page(running):
    """The whole claim. A page that asks to be believed instead is worth
    nothing to the person reading it."""
    run = running
    where = run.where
    _, made = run.post(a_record())
    _, page = html_get(where + "/verify/" + made["number"])
    assert made["public_key"] in page
    assert made["signature"] in page
    assert "/report/{}".format(made["number"]) in page
    assert "sort_keys=True" in page, "the exact bytes, not a description of them"


def test_the_public_page_is_not_addressed_to_the_submitter(running):
    """`p5d` found this exact mistake on door one: a sentence that is true on
    one page and addressed to nobody on the other. Whoever opens this link was
    handed a report by a stranger. They have no record, so nothing here may
    say "your record"."""
    run = running
    where = run.where
    _, made = run.post(a_record())
    for which in ("/verify/" + made["number"], "/verify"):
        _, page = html_get(where + which)
        assert "your record" not in page.lower(), which
        assert "What the signature means" in page


def test_nothing_on_the_public_page_gives_away_the_record(running):
    run = running
    where = run.where
    _, made = run.post(a_record())
    _, page = html_get(where + "/verify/" + made["number"])
    assert str(MARKER) not in page


# --- and in a browser that has never been here --------------------------

RUN = os.getenv("RUN_BROWSER_TESTS") == "1"
WHY = "browser test; set RUN_BROWSER_TESTS=1 (needs playwright and a chromium)"


@pytest.mark.skipif(not RUN, reason=WHY)
def test_the_link_opens_in_a_fresh_browser_and_shows_the_same_verdict(running):
    """`p6b`'s criterion, literally. A context Playwright has just made has no
    cookie, no storage and no history -- which is what a buyer opening a link
    from a stranger has. Scripts are off as well, because the page is not
    allowed to need them."""
    from playwright.sync_api import sync_playwright

    run = running
    where = run.where
    _, made = run.post(a_record())
    issued_verdict = from_payload(made["payload"]).verdict

    asked = []
    with sync_playwright() as play:
        browser = play.chromium.launch()
        context = browser.new_context(java_script_enabled=False)
        page = context.new_page()
        page.on("request", lambda request: asked.append(request.url))
        page.goto("{}/verify/{}".format(where, made["number"]))
        shown = page.text_content("body")
        stamp = page.text_content(".stamp").strip()
        # The sheet arrives in a frame of its own, from the same server.
        frames = [frame.url for frame in page.frames]
        page.wait_for_timeout(800)
        inside = page.frames[-1].text_content("body")
        context.close()
        browser.close()

    assert stamp == "NOT PASSED" and issued_verdict == "not_proven"
    assert made["number"] in shown
    assert "signature on this report is valid" in shown
    assert "/verify/{}/sheet".format(made["number"]) in " ".join(frames)
    assert "What this report does not establish" in inside, "the sheet itself"
    assert all(url.startswith(where) for url in asked), asked
    assert str(MARKER) not in shown + inside


# --- p6d: the same record, later ----------------------------------------


def growing(count=24):
    """Trades on consecutive days, so that a longer record really is the
    shorter one with more on the end."""
    out = []
    for day in range(count):
        when = dt.date(2025, 6, 1) + dt.timedelta(days=day)
        out.append({
            "symbol": "ESZ5", "direction": "long" if day % 3 else "short",
            "entry_at": "{} 09:35".format(when), "exit_at": "{} 11:05".format(when),
            "entry_price": MARKER,
            "exit_price": MARKER + (6.0 if day % 3 else -5.0),
            "size": 1, "stop_price": 5307.25,
        })
    return out


def test_a_record_inspected_again_later_is_linked_to_the_first_report(running):
    run = running
    _, first = run.post(a_record(rows=growing(24)))
    _, second = run.post(a_record(rows=growing(30), continues=first["number"]))
    assert second["continues"] == first["number"]
    assert verify(second["public_key"], second["payload"], second["signature"])
    assert second["payload"]["trade_count"] == 30


def test_the_older_report_says_a_later_one_exists_and_lists_both(running):
    """The point of the whole task: a verdict over time, and a reader who was
    handed last spring's number finding out there is a newer one."""
    run = running
    _, first = run.post(a_record(rows=growing(24)))
    _, second = run.post(a_record(rows=growing(30), continues=first["number"]))

    _, old_page = html_get(run.where + "/verify/" + first["number"])
    assert "A later report has been issued" in old_page
    assert second["number"] in old_page, "and it links to it"
    assert "This record's reports" in old_page

    _, new_page = html_get(run.where + "/verify/" + second["number"])
    assert "most recent report issued on this record" in new_page
    assert first["number"] in new_page


def test_a_single_report_is_not_given_a_history_table(running):
    run = running
    _, only = run.post(a_record(rows=growing(24)))
    _, page = html_get(run.where + "/verify/" + only["number"])
    assert "This record's reports" not in page
    assert "A later report has been issued" not in page


def test_a_renewal_that_revised_its_past_is_issued_and_not_linked(running):
    run = running
    _, first = run.post(a_record(rows=growing(24)))
    changed = growing(30)
    del changed[7]
    code, second = run.post(a_record(rows=changed, continues=first["number"]))
    assert code == 200
    assert second["continues"] is None

    _, page = html_get(run.where + "/verify/" + second["number"])
    assert "This record's reports" not in page, "it is a chain of one"
    assert first["number"] in second["sheet"], "but the sheet says what was claimed"

    _, old_page = html_get(run.where + "/verify/" + first["number"])
    assert "A later report has been issued" not in old_page, "the first is untouched"


def test_continuing_a_report_nobody_issued_is_refused_and_costs_nothing(running):
    run = running
    token = run.token()
    code, said = run.post(a_record(continues="2026-ZZZZ-ZZZZ-ZZZZ"), token=token)
    assert code == 400 and "no report was issued" in " ".join(said["refused"])
    assert run.post(a_record(), token=token)[0] == 200, "the token survived"


def test_nothing_of_the_record_is_in_the_thing_that_links_them(running):
    """What links two reports is sixty-four characters. The period the record
    covers is on the sheet, because the sheet says what it covers; a price and
    the moment a trade closed are not."""
    run = running
    _, first = run.post(a_record(rows=growing(24)))
    run.post(a_record(rows=growing(30), continues=first["number"]))
    for path in run.store.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert str(MARKER) not in text
            assert "09:35" not in text and "11:05" not in text
            assert "entry_at" not in text and "exit_price" not in text
