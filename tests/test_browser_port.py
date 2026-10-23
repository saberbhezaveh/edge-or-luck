"""The engine in a browser, and the claim the free tier rests on.

Two kinds of test. The first kind runs everywhere and pins what
`engine/browser.py` does with a file: blanks, a market it does not know, a
variant count it will not invent. The second kind builds the real bundle,
serves it, drives it with a browser and watches the network, and is skipped
unless `RUN_BROWSER_TESTS=1` -- it needs Playwright and a Chromium, which not
every machine this repository is checked out on will have.

The second kind is the one that matters. "Nothing leaves your computer" is a
sentence on a public page, and the only honest way to keep it true is to put a
record through the page with the network under watch and count the requests.
"""
import datetime as dt
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from engine.browser import (PRIVACY, look_at_csv, rows_from_csv, sheet_from_csv,
                            sheet_from_mapping, sheet_or_refusal)
from engine.mapping import ROUND_TRIP
from engine.record import Unusable
from tests.equivalence_records import REFUSED, shapes

ROOT = Path(__file__).resolve().parents[1]
ISSUED = dt.date(2026, 10, 23)
NUMBER = "2026-0001"


def a_csv(count=24):
    rows = ["symbol,entry_at,exit_at,direction,entry_price,exit_price,size,stop_price"]
    for i in range(count):
        day, move = 2 + (i % 20), (6.0 if i % 3 else -5.0)
        rows.append("ES{},2025-06-{:02d} 09:35,2025-06-{:02d} 11:05,{},5312.25,{},1,5307.25"
                    .format("Z5" if i % 4 else "H6", day, day,
                            "long" if i % 3 else "short", 5312.25 + move + (i % 5) * 0.25))
    return "\n".join(rows) + "\n"


# --- what the seam does with a file -------------------------------------


def test_an_empty_cell_is_an_absent_one_not_an_empty_string():
    """A record with no stop column and one with an empty stop column are the
    same record, and the reader is entitled to say so in its own words rather
    than failing on a float conversion."""
    rows = rows_from_csv("symbol,entry_price,stop_price\nESZ5,5312.25,\n")
    assert "stop_price" not in rows[0]
    assert rows[0]["entry_price"] == 5312.25
    assert rows[0]["symbol"] == "ESZ5"


def test_a_market_with_no_cost_model_is_refused_by_name():
    with pytest.raises(ValueError) as refused:
        sheet_from_csv(a_csv(), 1, market="lunar_futures")
    assert "lunar_futures" in str(refused.value)
    assert "cme_futures" in str(refused.value), "and it says what it does know"


def test_the_variant_count_has_to_be_supplied_rather_than_defaulted():
    """A missing count silently becomes a bar for one trial, which is the most
    generous bar there is. It is a positional argument for that reason."""
    with pytest.raises(TypeError):
        sheet_from_csv(a_csv())


def test_without_a_commission_nothing_is_priced_and_the_sheet_says_so():
    """The futures model will not invent what a broker charges. A sheet that
    reported a cost nobody supplied would be worse than one that says it could
    not measure the cost lines, so that is what comes back."""
    silent = sheet_from_csv(a_csv(), 12, report_number=NUMBER, issued=ISSUED)
    assert "There were no priced trades to measure." in silent
    paid = sheet_from_csv(a_csv(), 12, commission=0.35, report_number=NUMBER, issued=ISSUED)
    assert "There were no priced trades to measure." not in paid
    assert len(paid) > len(silent), "a priced sheet carries the numbers"


def test_a_commission_in_the_file_beats_the_one_the_page_was_given():
    """A fact out of the submitter's own file beats one supplied by whoever is
    calling -- the rule engine/checks.py already applies, reached from here."""
    rows = a_csv().rstrip("\n").splitlines()
    rows[0] += ",commission"
    rows[1:] = [row + ",4.00" for row in rows[1:]]
    from_file = sheet_from_csv("\n".join(rows) + "\n", 12, commission=0.35,
                               report_number=NUMBER, issued=ISSUED)
    from_caller = sheet_from_csv(a_csv(), 12, commission=0.35,
                                 report_number=NUMBER, issued=ISSUED)
    assert from_file != from_caller


def test_the_sheet_the_page_shows_is_the_sheet_the_engine_renders():
    page = sheet_from_csv(a_csv(), 12, commission=0.35,
                          report_number=NUMBER, issued=ISSUED)
    assert "What this report does not establish" in page
    assert "the bars are ours" in page, "the p3d admission survives the port"
    assert NUMBER in page


# --- the bundle, in a browser, with the network watched -----------------

RUN = os.getenv("RUN_BROWSER_TESTS") == "1"
WHY = "browser test; set RUN_BROWSER_TESTS=1 (needs playwright and a chromium)"


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    pytest.importorskip("playwright.sync_api")
    out = tmp_path_factory.mktemp("dist")
    built = subprocess.run([sys.executable, str(ROOT / "web" / "build.py"),
                            "--out", str(out)], cwd=ROOT, capture_output=True, text=True)
    assert built.returncode == 0, built.stderr[-3000:]

    port = _free_port()
    handler = type("Quiet", (SimpleHTTPRequestHandler,),
                   {"log_message": lambda *a, **k: None,
                    "directory_root": str(out)})
    server = ThreadingHTTPServer(("127.0.0.1", port),
                                 lambda *a, **k: handler(*a, directory=str(out), **k))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:{}/".format(port)
    finally:
        server.shutdown()


@pytest.fixture(scope="module")
def served(built):
    return built + "index.html"


@pytest.fixture(scope="module")
def door_one(built):
    return built + "door-one.html"


@pytest.mark.skipif(not RUN, reason=WHY)
def test_the_page_makes_no_request_at_all_while_it_produces_a_sheet(served):
    """The whole claim, measured. Everything the page fetches it fetches at
    load, from its own origin; once it says it is ready it asks for nothing,
    and the record stays in the tab."""
    from playwright.sync_api import sync_playwright

    asked, watching = [], {"on": False}
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("request", lambda request: asked.append(request.url)
                if watching["on"] else None)
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)

        watching["on"] = True
        produced = json.loads(page.evaluate(
            "([text, number, issued]) => window.inspectCsv(text, 12, number, issued,"
            " 'live', 0.35)",
            [a_csv(), NUMBER, ISSUED.isoformat()]))["sheet"]
        watching["on"] = False
        browser.close()

    assert asked == [], "the page reached the network while inspecting a record"
    assert produced == sheet_from_csv(a_csv(), 12, commission=0.35,
                                      report_number=NUMBER, issued=ISSUED), \
        "the browser's sheet is not the one this machine's Python renders"


# --- a record the report has no rates for -------------------------------


def test_an_instrument_we_have_no_rates_for_is_refused_by_name():
    """p3e. Without a point value the gross is unknown too -- the move is in
    points and the result is in money -- so nothing about the trade can be
    measured. Measuring the rest would be a result over the trades we happened
    to understand, which is a subset the submitter did not choose."""
    with pytest.raises(Unusable) as refused:
        sheet_from_csv(REFUSED["an instrument the report has no rates for"], 3,
                       commission=0.35)
    said = str(refused.value)
    assert "CLZ5" in said, "it names the instrument"
    assert "row 1" in said or "row " in said, "and where it is"
    assert "ES" in said, "and what it does know"


def test_every_unknown_instrument_is_named_once_not_just_the_first():
    with pytest.raises(Unusable) as refused:
        sheet_from_csv(REFUSED["two instruments it has never heard of"], 3,
                       commission=0.35)
    assert len(refused.value.problems) == 2
    said = str(refused.value)
    assert "CLZ5" in said and "GCZ5" in said


def test_a_trade_outside_the_rate_window_is_unpriced_rather_than_fatal():
    """The other half of p3e, and the opposite answer: the gross is known and
    only the cost is not, so the record gets its sheet and C1 says how many
    trades could not be priced."""
    csv, variants, provenance, commission = shapes()["nothing the model can price"]
    page = sheet_from_csv(csv, variants, provenance=provenance, commission=commission,
                          report_number=NUMBER, issued=ISSUED)
    assert "There were no priced trades to measure." in page


def test_the_seam_hands_a_refusal_over_as_an_answer_not_a_stack_trace():
    """A browser shows an exception as a trace with our source in it. The page
    gets sentences instead, and a bug of ours still raises -- which is right,
    because a bug is not a message to a stranger."""
    answer = json.loads(sheet_or_refusal(
        REFUSED["nothing in it that the report knows"], 3, commission=0.35))
    assert answer["ok"] is False
    assert any("CLZ5" in line for line in answer["refused"])

    fine = json.loads(sheet_or_refusal(a_csv(), 12, commission=0.35,
                                       report_number=NUMBER, issued=ISSUED))
    assert fine["ok"] is True
    assert fine["sheet"] == sheet_from_csv(a_csv(), 12, commission=0.35,
                                           report_number=NUMBER, issued=ISSUED)

    with pytest.raises(ValueError):
        sheet_or_refusal(a_csv(), 12, market="lunar_futures")


def test_the_shapes_are_really_different_records():
    """p4b is worth nothing if the twenty are one record twenty times. This is
    the cheap guard, and it runs everywhere."""
    rendered = {name: sheet_from_csv(csv, variants, provenance=provenance,
                                     commission=commission, report_number=NUMBER,
                                     issued=ISSUED)
                for name, (csv, variants, provenance, commission) in shapes().items()}
    assert len(rendered) >= 20, "p4b asked for twenty"
    assert len(set(rendered.values())) == len(rendered), "two shapes render the same sheet"
    kinds = {"void": 0, "priced": 0, "unpriced": 0}
    for page in rendered.values():
        kinds["void" if "THIS SHEET IS NOT VALID" in page else
              ("unpriced" if "There were no priced trades to measure." in page
               else "priced")] += 1
    assert all(kinds.values()), "the set does not reach all three shapes of sheet: {}".format(kinds)


@pytest.mark.skipif(not RUN, reason=WHY)
def test_every_shape_renders_the_same_in_the_browser_as_it_does_here(served):
    """p4b. The same source over a different libm can differ in the last place,
    and the places it would show are the awkward records rather than the
    plausible one -- a book nothing could price, an error that does not exist,
    a price that needs every digit. One page load, every shape through it, and
    the comparison is on the bytes."""
    from playwright.sync_api import sync_playwright

    wanted = shapes()
    here = {name: sheet_from_csv(csv, variants, provenance=provenance,
                                 commission=commission, report_number=NUMBER,
                                 issued=ISSUED)
            for name, (csv, variants, provenance, commission) in wanted.items()}

    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        there = {}
        for name, (csv, variants, provenance, commission) in wanted.items():
            answer = json.loads(page.evaluate(
                "([text, variants, number, issued, provenance, commission]) =>"
                " window.inspectCsv(text, variants, number, issued, provenance, commission)",
                [csv, variants, NUMBER, ISSUED.isoformat(), provenance, commission]))
            assert answer["ok"], (name, answer)
            there[name] = answer["sheet"]
        browser.close()

    apart = sorted(name for name in wanted if here[name] != there[name])
    assert not apart, "the browser and this machine disagree on: {}".format(apart)


@pytest.mark.skipif(not RUN, reason=WHY)
def test_a_refused_record_is_refused_the_same_way_in_the_browser(served):
    """p3e in the place it matters. The sentences are the product too, and a
    page that showed a stack trace instead would be telling a stranger about
    our source rather than about their file."""
    from playwright.sync_api import sync_playwright

    here = {name: json.loads(sheet_or_refusal(csv, 3, commission=0.35,
                                              report_number=NUMBER, issued=ISSUED))
            for name, csv in REFUSED.items()}
    assert all(not answer["ok"] for answer in here.values())

    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        there = {name: json.loads(page.evaluate(
            "([text, number, issued]) =>"
            " window.inspectCsv(text, 3, number, issued, 'live', 0.35)",
            [csv, NUMBER, ISSUED.isoformat()])) for name, csv in REFUSED.items()}
        browser.close()

    assert there == here


# --- door one, in the same browser --------------------------------------


@pytest.mark.skipif(not RUN, reason=WHY)
def test_door_one_answers_six_questions_and_asks_for_nothing(door_one):
    """p5a and p5c together: the page that takes no file still takes no
    network either, and the number it shows is the one `how_long` computes
    here -- the bar is the research's sidak_threshold and a number computed
    twice disagrees with itself one day."""
    from playwright.sync_api import sync_playwright
    from engine.door_one import how_long

    asked, watching = [], {"on": False}
    six = [(True, 200, 55, 2.0, 1.0, 1), (True, 1000, 52, 1.0, 1.0, 50),
           (False, 200, 55, 2.0, 1.0, 1), (True, 200, 40, 1.0, 1.0, 1),
           (True, 2, 51, 1.0, 1.0, 1), (True, 200, 100, 1.0, 1.0, 1)]

    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("request", lambda request: asked.append(request.url)
                if watching["on"] else None)
        page.goto(door_one)
        page.wait_for_function("window.ready === true", timeout=180000)
        watching["on"] = True
        there = [json.loads(page.evaluate(
            "([a, b, c, d, e, f]) => window.askSix(a, b, c, d, e, f)", list(answers)))
            for answers in six]
        watching["on"] = False
        browser.close()

    assert asked == [], "door one reached the network"
    for answers, told in zip(six, there):
        here = how_long(*answers)
        assert told["says"] == here.says
        assert told["trades_needed"] == here.trades_needed
        assert told["bar"] == here.bar


# --- door two: a file whose headers are the broker's -------------------


def broker_csv(count=10):
    """NinjaTrader's own names, from docs/broker-exports-futures.md."""
    rows = ["Account,Instrument,Entry time,Exit time,Market pos.,"
            "Entry price,Exit price,Qty"]
    for i in range(count):
        day, move = 2 + (i % 20), (6.0 if i % 3 else -5.0)
        rows.append("Sim101,ESZ5,2025-06-{:02d} 09:35,2025-06-{:02d} 10:35,{},5312.25,{},1"
                    .format(day, day, "Long" if i % 3 else "Short", 5312.25 + move))
    return "\n".join(rows) + "\n"


def test_the_file_is_looked_at_before_anything_is_measured():
    """Step one reads headers and nothing else: what the file is, which column
    we think is which, and the first row's values so a header called Px means
    something to the person checking it."""
    looked = json.loads(look_at_csv(broker_csv()))
    assert looked["ok"] and looked["kind"] == ROUND_TRIP
    assert looked["columns"]["entry_price"] == "Entry price"
    assert looked["columns"]["symbol"] == "Instrument"
    assert looked["missing"] == []
    assert looked["unused"] == ["Account"], "a column nothing maps to is shown, not read"
    assert looked["first_row"]["Entry price"] == "5312.25"
    assert "stop_price" in looked["wanted"], "the optional ones are offered too"


def test_a_file_of_fills_is_turned_away_with_the_report_to_export():
    fills = "Symbol,Side,Qty,Price,Fill time\nESZ5,Buy,1,5312.25,2025-06-02 09:35\n"
    looked = json.loads(look_at_csv(fills))
    assert not looked["ok"]
    assert "fill is not a trade" in " ".join(looked["refused"])


def test_a_file_that_is_neither_says_so():
    looked = json.loads(look_at_csv("a,b,c\n1,2,3\n"))
    assert not looked["ok"]
    assert "could not find an entry and an exit" in " ".join(looked["refused"])


def test_an_empty_file_is_not_a_record():
    assert not json.loads(look_at_csv("symbol,entry_at\n"))["ok"]


def test_the_confirmed_mapping_produces_the_same_sheet_as_our_own_names():
    """The mapping supplies a key and never a value, so a record under the
    broker's names and the same record under ours are the same record."""
    broker = json.loads(sheet_from_mapping(
        broker_csv(), json.loads(look_at_csv(broker_csv()))["columns"], 5,
        commission=0.35, report_number=NUMBER, issued=ISSUED))
    assert broker["ok"]

    ours = ["symbol,entry_at,exit_at,direction,entry_price,exit_price,size"]
    for line in broker_csv().splitlines()[1:]:
        ours.append(line.split(",", 1)[1].replace("Long", "long").replace("Short", "short"))
    plain = sheet_from_csv("\n".join(ours) + "\n", 5, commission=0.35,
                           report_number=NUMBER, issued=ISSUED)
    assert broker["sheet"] == plain


def test_a_correction_naming_a_column_the_file_does_not_have_is_refused():
    """Corrections go through the same gate the model's answer went through.
    A mapping is only worth confirming if confirming it cannot invent a column."""
    answer = json.loads(sheet_from_mapping(
        broker_csv(), {"symbol": "Instrument", "entry_at": "Entry time",
                       "exit_at": "Exit time", "direction": "Market pos.",
                       "entry_price": "Fantasy", "exit_price": "Exit price",
                       "size": "Qty"}, 5, commission=0.35))
    assert not answer["ok"]


def test_a_column_pointed_at_the_wrong_kind_of_cell_is_an_answer_not_a_crash():
    """Somebody maps entry_price onto the account name. It is their mistake and
    it gets a sentence, because a browser would show ours as a trace."""
    columns = json.loads(look_at_csv(broker_csv()))["columns"]
    columns["entry_price"] = "Account"
    answer = json.loads(sheet_from_mapping(broker_csv(), columns, 5, commission=0.35))
    assert not answer["ok"]
    assert "number" in " ".join(answer["refused"])


def test_dropping_a_required_column_is_refused_by_name():
    columns = json.loads(look_at_csv(broker_csv()))["columns"]
    del columns["exit_price"]
    answer = json.loads(sheet_from_mapping(broker_csv(), columns, 5, commission=0.35))
    assert not answer["ok"]
    assert "exit_price" in " ".join(answer["refused"])


@pytest.mark.skipif(not RUN, reason=WHY)
def test_door_two_goes_from_a_broker_file_to_a_sheet_in_the_browser(served):
    """p5b, in the place it happens: headers in, mapping shown, sheet out, and
    the network silent for all of it."""
    from playwright.sync_api import sync_playwright

    asked, watching = [], {"on": False}
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("request", lambda request: asked.append(request.url)
                if watching["on"] else None)
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        watching["on"] = True
        looked = json.loads(page.evaluate("([text]) => window.lookAt(text)",
                                          [broker_csv()]))
        made = json.loads(page.evaluate(
            "([text, columns, number, issued]) =>"
            " window.sheetFrom(text, columns, 5, 'live', 0.35, number, issued)",
            [broker_csv(), looked["columns"], NUMBER, ISSUED.isoformat()]))
        watching["on"] = False
        browser.close()

    assert asked == [], "door two reached the network"
    assert looked == json.loads(look_at_csv(broker_csv()))
    assert made == json.loads(sheet_from_mapping(
        broker_csv(), looked["columns"], 5, commission=0.35,
        report_number=NUMBER, issued=ISSUED))


# --- p5c: the promise, and the way to check it --------------------------


def test_the_promise_lives_in_one_place():
    """A promise written twice is a promise that will disagree with itself.
    Both pages ask the engine for it; neither carries its own copy."""
    for name in ("index.html", "door-one.html"):
        page = (ROOT / "web" / name).read_text()
        assert 'id="privacy"' in page
        assert "from engine.browser import PRIVACY" in page
        assert "not sent anywhere" not in page, "the page must not carry its own wording"


def test_the_promise_says_how_to_check_it():
    """A claim about the network that cannot be checked from the outside is a
    claim the reader has to take on trust, which is the thing this whole
    product refuses to ask of anybody."""
    assert "network tab" in PRIVACY
    assert "no requests at all" in PRIVACY
    assert "came from our server" in PRIVACY, "and it does not overclaim"


@pytest.mark.skipif(not RUN, reason=WHY)
def test_rendering_the_sheet_into_the_page_fetches_nothing(served):
    """The test p4a should have been. It compared the sheet as a string and
    never put it in a frame -- so two Google Fonts links sat in every sheet for
    days, fetched by the submitter's browser the moment they looked at their
    own record. This one renders it the way the page does and watches."""
    from playwright.sync_api import sync_playwright

    asked, watching = [], {"on": False}
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("request", lambda request: asked.append(request.url)
                if watching["on"] else None)
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)

        shown = page.text_content("#privacy")

        watching["on"] = True
        page.evaluate(
            "([text, columns]) => {"
            " const answer = JSON.parse(window.sheetFrom(text, columns, 5, 'live', 0.35));"
            " const frame = document.createElement('iframe');"
            " document.getElementById('out').replaceChildren(frame);"
            " frame.srcdoc = answer.sheet; }",
            [broker_csv(), json.loads(look_at_csv(broker_csv()))["columns"]])
        page.wait_for_timeout(1500)      # time for a frame to ask for anything
        watching["on"] = False
        browser.close()

    assert asked == [], "looking at a sheet fetched: {}".format(asked)
    assert shown.strip() == PRIVACY, "the page shows the engine's own sentence"
