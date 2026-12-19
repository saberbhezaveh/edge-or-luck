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

from engine.browser import (MARKETS, PRIVACY, WHAT_THIS_IS, as_numbers, cells_from_csv,
                            look_at_csv, rows_from_csv, sheet_from_csv,
                            sheet_from_fills, sheet_from_mapping, sheet_or_refusal)
from engine.mapping import (FILL_WANTED, FILLS, ROUND_TRIP, apply, headers_of,
                            told)
from engine.pairing import MOST_LEFT_OPEN, inspected_both_ways
from engine.render import sheet_html
from engine.dates import DAY_FIRST
from engine.record import Unusable, _moment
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


#: Where `built` put the bundle, so a second server can serve the SAME files
#: with a different opinion about their types. A module global rather than a
#: changed fixture contract, because every other test here wants the URL.
_BUILT_AT = {}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    pytest.importorskip("playwright.sync_api")
    out = tmp_path_factory.mktemp("dist")
    built = subprocess.run([sys.executable, str(ROOT / "web" / "build.py"),
                            "--out", str(out)], cwd=ROOT, capture_output=True, text=True)
    assert built.returncode == 0, built.stderr[-3000:]

    _BUILT_AT["dist"] = out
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
    return built + "inspect.html"


@pytest.fixture(scope="module")
def door_one(built):
    return built + "door-one.html"


@pytest.fixture(scope="module")
def mistyped(built):
    """The same bundle, served by a host that calls WebAssembly a blob.

    Not hypothetical: the first host this product was published to served
    `pyodide.asm.wasm` as `application/octet-stream`, and a browser REFUSES to
    compile WebAssembly that did not arrive as `application/wasm`, so the page
    loaded, drew itself and never started. `_headers` asks a host to do better
    and this fixture is the host that does not listen.
    """
    out = _BUILT_AT["dist"]

    class Wrong(SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass

        def guess_type(self, path):
            if str(path).endswith(".wasm"):
                return "application/octet-stream"
            return SimpleHTTPRequestHandler.guess_type(self, path)

    port = _free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port),
                                 lambda *a, **k: Wrong(*a, directory=str(out), **k))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:{}/inspect.html".format(port)
    finally:
        server.shutdown()


@pytest.mark.skipif(not RUN, reason=WHY)
def test_the_page_starts_even_where_the_host_mistypes_the_runtime(mistyped):
    """The guard that can fire, on the condition that actually happened.

    A page must not depend on a host's MIME table. Without the fallback in the
    page this times out -- which is exactly what a visitor would have seen,
    forever, with one line in a console they will never open.
    """
    from playwright.sync_api import sync_playwright

    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.goto(mistyped)
        page.wait_for_function("window.ready === true", timeout=180000)
        asked = page.evaluate(
            "performance.getEntriesByType('resource')"
            ".filter(e => e.name.endsWith('.wasm')).length")
        browser.close()

    assert asked >= 2, "the refused streaming attempt and the re-fetched bytes"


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
        shown = page.text_content("#privacy")
        forwhat = page.text_content("#what")
        watching["on"] = True
        there = [json.loads(page.evaluate(
            "([a, b, c, d, e, f]) => window.askSix(a, b, c, d, e, f)", list(answers)))
            for answers in six]
        watching["on"] = False
        browser.close()

    assert asked == [], "door one reached the network"
    assert shown.strip() == PRIVACY
    assert forwhat.strip() == WHAT_THIS_IS, "both doors say the same thing it is for"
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


def test_a_file_that_is_neither_says_so():
    """And says what it looked for, which it did not until `p5n`: twenty of
    the twenty-nine real exports measured there got one sentence that told
    them nothing."""
    looked = json.loads(look_at_csv("a,b,c\n1,2,3\n"))
    assert not looked["ok"]
    said = " ".join(" ".join(looked["refused"]).split())
    assert "could not read this file as a record of trades" in said
    # what was wanted, both ways round
    assert "closed positions" in said and "single fills" in said
    assert "when the position was opened" in said
    # and the file's own columns, so they can point at one themselves
    assert "This file's columns are: a, b, c" in said
    # and that the file may simply not be a record of trades
    assert "no fault of the file" in said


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


# --- p5h: the example, pressed the way a stranger would press it --------


@pytest.mark.skipif(not RUN, reason=WHY)
def test_a_visitor_with_no_file_can_press_one_button_and_get_a_sheet(served):
    """The whole of `p5h`, in a browser, with the network watched.

    The first stranger who opened the published page had no broker export on
    hand and left with nothing. So the page carries twenty-four trades nobody
    made, and this is the path that reader takes: press the button, see the
    mapping already filled in, press the other button, read a sheet. What
    comes back is VOID -- we invented the trades -- and the network tab stays
    as empty as `engine.browser.PRIVACY` says it will, because the example is
    inside the page rather than a file the page goes and fetches.
    """
    from playwright.sync_api import sync_playwright

    asked, watching = [], {"on": False}
    broke = []
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("request", lambda request: asked.append(request.url)
                if watching["on"] else None)
        page.on("pageerror", lambda error: broke.append(str(error)))
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        watching["on"] = True

        page.click("#try-example")
        page.wait_for_selector("#mapping:not(.hidden)", timeout=30000)
        # The example answers the page's own questions as well as supplying
        # the rows: a reader who has never seen a trading record is not being
        # asked what spread they crossed.
        chosen = {name: page.input_value("#" + name)
                  for name in ("provenance", "market", "spread_cents", "variants")}
        guessed = page.eval_on_selector_all(
            "#rows select", "all => all.map(one => one.dataset.ours + '=' + one.value)")

        page.click("#go")
        page.wait_for_selector("#out iframe", timeout=60000)
        inside = page.frame_locator("#out iframe").locator("body").inner_text()
        watching["on"] = False
        browser.close()

    assert asked == [], "the example reached the network"
    assert broke == [], broke
    assert chosen == {"provenance": "example", "market": "us_equity",
                      "spread_cents": "1", "variants": "1"}
    for ours in ("symbol=Symbol", "entry_at=Opened", "exit_at=Closed",
                 "direction=Side", "entry_price=Open Price",
                 "exit_price=Close Price", "size=Quantity"):
        assert ours in guessed, ours
    assert "VOID" in inside
    assert "The trades in this file were invented" in " ".join(inside.split())


def test_a_file_whose_broker_cancelled_some_rows_is_read_and_not_refused():
    """Found in `p5k`, and it had been true for as long as the fill path has.

    `read_fills` RAISES what is wrong with a file and RETURNS what its
    submitter should be told about one it could read -- rows the broker marked
    cancelled, for one. `sheet_from_fills` treated the second as the first, so
    a perfectly readable export was refused, with the note about those rows
    printed as the refusal. The note belongs on the sheet, which is where it
    goes.
    """
    text = ("Symbol,Side,Qty,Price,Fill time,Status\n"
            "ESZ5,Buy,1,5312.25,2025-06-02 09:35,Filled\n"
            "ESZ5,Sell,1,5318.25,2025-06-02 10:35,Filled\n"
            "ESZ5,Buy,1,5300.00,2025-06-03 09:35,Cancelled\n"
            "ESZ5,Buy,1,5312.25,2025-06-04 09:35,Filled\n"
            "ESZ5,Sell,1,5318.25,2025-06-04 10:35,Filled\n")
    columns = json.loads(look_at_csv(text))["columns"]
    answer = json.loads(sheet_from_fills(text, columns, 1, commission=0.35))
    assert answer["ok"] is True, answer
    flat = " ".join(answer["sheet"].split())
    assert "1 rows were not fills" in flat


# --- p5j: what the page does with a real broker's column names ----------


@pytest.mark.skipif(not RUN, reason=WHY)
def test_the_page_says_why_a_dated_fill_file_is_not_enough_and_refuses_a_repeat(served):
    """Two files from `analysis/mapping_survey.py`, dropped on the real page.

    The first has Charles Schwab's columns: a date, no time of day. It is a
    fill export, it is not unreadable, and the page has to say which -- so the
    mapping table comes up and the engine's own sentence comes up with it.

    The second is the shape MetaTrader writes, two columns called Price. The
    page must show no mapping table at all for that one: a reader who got as
    far as confirming a mapping would be confirming a mapping in which our
    entry price points at the closing price.
    """
    from playwright.sync_api import sync_playwright

    dated = ("Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount\n"
             "03/02/2026,Buy,NOTREAL,NOT A REAL COMPANY,100,40.51,0.00,-4051.00\n"
             "03/02/2026,Sell,NOTREAL,NOT A REAL COMPANY,100,40.95,0.00,4095.00\n")
    twice = ("Item,Open Time,Close Time,Type,Price,Price,Size\n"
             "NOTREAL,2026-03-02 10:05,2026-03-02 11:16,Buy,40.51,40.95,100\n")

    broke = []
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("pageerror", lambda error: broke.append(str(error)))
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)

        page.set_input_files("#file", files=[{
            "name": "transactions.csv", "mimeType": "text/csv",
            "buffer": dated.encode()}])
        page.wait_for_selector("#mapping:not(.hidden)", timeout=30000)
        said = page.text_content("#said")
        pairing_shown = page.is_visible("#pairing")

        page.set_input_files("#file", files=[{
            "name": "statement.csv", "mimeType": "text/csv",
            "buffer": twice.encode()}])
        page.wait_for_selector("#mapping", state="hidden", timeout=30000)
        refused = " ".join(page.text_content("#out").split())
        browser.close()

    assert broke == [], broke
    assert pairing_shown
    assert "no time of day" in " ".join(said.split())
    assert "the same column name more than once: Price" in refused
    assert "Rename one of each pair" in refused


# --- p5k: which way round the dates are, asked on the page --------------


@pytest.mark.skipif(not RUN, reason=WHY)
def test_the_page_asks_which_way_round_the_dates_are_and_uses_the_answer(served):
    """The control, in the real page, doing the thing it exists for.

    A file of slashed dates that nothing in it settles: the page must show the
    question, refuse to measure while it is unanswered, and -- once answered --
    produce a sheet that says on its face which way round it read them. The
    two options are built from `engine.dates.READ_AS`, so this also checks that
    the page and the reader use one vocabulary.
    """
    from playwright.sync_api import sync_playwright

    text = ("symbol,entry_at,exit_at,direction,entry_price,exit_price,size\n"
            "NOTREAL,03/02/2026 10:05,03/02/2026 11:16,long,40.51,40.95,100\n"
            "NOTREAL,04/02/2026 10:05,04/02/2026 11:16,long,41.10,41.60,100\n")
    broke = []
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("pageerror", lambda error: broke.append(str(error)))
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        page.select_option("#market", "us_equity")
        page.fill("#spread_cents", "1")
        page.set_input_files("#file", files=[{
            "name": "slashes.csv", "mimeType": "text/csv", "buffer": text.encode()}])
        page.wait_for_selector("#mapping:not(.hidden)", timeout=30000)

        asked = page.is_visible("#date-order-field")
        offered = page.eval_on_selector_all(
            "#date_order option", "all => all.map(one => one.value)")
        said = " ".join(page.text_content("#said").split())

        # Unanswered, the page must not produce a sheet.
        page.click("#go")
        page.wait_for_selector("#out .said", timeout=30000)
        refused = " ".join(page.text_content("#out").split())

        page.select_option("#date_order", "month first")
        page.click("#go")
        page.wait_for_selector("#out iframe", timeout=60000)
        inside = " ".join(
            page.frame_locator("#out iframe").locator("body").inner_text().split())
        browser.close()

    assert broke == [], broke
    assert asked
    assert sorted(offered) == ["", "day first", "month first"], offered
    assert "nothing in this file settles which" in said
    assert "nothing in this file settles which" in refused
    assert "read as month/day/year" in inside
    # March, not February: the answer was used.
    assert "2026-03-02" in inside


# --- p5l: a comma, and a file that is not commas at all -----------------


@pytest.mark.skipif(not RUN, reason=WHY)
def test_the_page_reads_a_european_export_and_asks_when_a_comma_is_either(served):
    """Two files, in the real page.

    The first is what a European export actually is: semicolons between the
    columns, commas inside the numbers. Read as commas it looked like a
    one-column file, and `40,5` read as 405 before that. Nothing should be
    asked about it -- `40,5` can only be a decimal comma -- and the sheet
    should say how it was read.

    The second has `1,000` and nothing to settle it, so the page must ask, and
    must not produce a sheet until it is answered.
    """
    from playwright.sync_api import sync_playwright

    european = ("symbol;entry_at;exit_at;direction;entry_price;exit_price;size\n"
                "NOTREAL;2026-03-02 10:05;2026-03-02 11:16;long;40,5;40,95;100\n"
                "NOTREAL;2026-03-03 10:05;2026-03-03 11:16;long;41,1;41,6;100\n")
    either = ('symbol,entry_at,exit_at,direction,entry_price,exit_price,size\n'
              'NOTREAL,2026-03-02 10:05,2026-03-02 11:16,long,"1,000","2,000",100\n')

    broke = []
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("pageerror", lambda error: broke.append(str(error)))
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        page.select_option("#market", "us_equity")
        page.fill("#spread_cents", "1")

        page.set_input_files("#file", files=[{
            "name": "export.csv", "mimeType": "text/csv",
            "buffer": european.encode()}])
        page.wait_for_selector("#mapping:not(.hidden)", timeout=30000)
        asked_about_the_good_one = page.is_visible("#number-format-field")
        page.click("#go")
        page.wait_for_selector("#out iframe", timeout=60000)
        inside = " ".join(
            page.frame_locator("#out iframe").locator("body").inner_text().split())

        page.set_input_files("#file", files=[{
            "name": "either.csv", "mimeType": "text/csv", "buffer": either.encode()}])
        page.wait_for_selector("#mapping:not(.hidden)", timeout=30000)
        asked = page.is_visible("#number-format-field")
        offered = page.eval_on_selector_all(
            "#number_format option", "all => all.map(one => one.value)")
        page.click("#go")
        page.wait_for_selector("#out .said", timeout=30000)
        refused = " ".join(page.text_content("#out").split())
        page.select_option("#number_format", "comma")
        page.click("#go")
        page.wait_for_selector("#out iframe", timeout=60000)
        browser.close()

    assert broke == [], broke
    assert asked_about_the_good_one is False
    assert "read as 1.000,50" in inside
    # 40,5 and 40,95 were read as a price of forty and a half, not 405.
    assert "405" not in inside
    assert asked
    assert sorted(offered) == ["", "comma", "dot"], offered
    assert "either a thousand or it is one" in refused


# --- p5m: a transactions export, with other business in it --------------


@pytest.mark.skipif(not RUN, reason=WHY)
def test_a_transactions_export_with_a_dividend_in_it_produces_a_sheet(served):
    """What a real US stock export is, on the real page.

    A transactions file always has rows that are not executions in among the
    ones that are. Until `p5m` one dividend refused the whole file, with three
    sentences per row telling its owner to write `buy` on a dividend. Now the
    file is read, the rows that are not executions are counted, and the count
    is on the sheet -- because the trade count sets the bar.
    """
    from playwright.sync_api import sync_playwright

    text = ("Date,Action,Symbol,Quantity,Price\n"
            "2026-03-02 10:05,Buy,NOTREAL,100,$40.51\n"
            "2026-03-02 11:16,Sell,NOTREAL,100,$40.95\n"
            "2026-03-05 00:00,Qualified Dividend,NOTREAL,,\n"
            "2026-03-06 00:00,MoneyLink Transfer,,,\n"
            "2026-03-13 10:05,Buy,NOTREAL,100,$41.10\n"
            "2026-03-13 11:16,Sell,NOTREAL,100,$41.60\n")
    broke = []
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("pageerror", lambda error: broke.append(str(error)))
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        page.select_option("#market", "us_equity")
        page.fill("#spread_cents", "1")
        page.set_input_files("#file", files=[{
            "name": "transactions.csv", "mimeType": "text/csv",
            "buffer": text.encode()}])
        page.wait_for_selector("#mapping:not(.hidden)", timeout=30000)
        # Since `p5o` the lookup takes the Date column as the stamp itself,
        # clock and all, so nothing has to be pointed at by hand. Pointing
        # `at` at it as well would now be refused, and rightly: one column
        # cannot be two quantities.
        page.click("#go")
        page.wait_for_selector("#out iframe", timeout=60000)
        inside = " ".join(
            page.frame_locator("#out iframe").locator("body").inner_text().split())
        browser.close()

    assert broke == [], broke
    assert "2 rows in this file had neither a price nor a size" in inside
    assert "do not count toward the trades on this sheet" in inside
    assert "2 of 2 trades" in inside


# --- p5o: a statement with a date and no clock, on the page -------------


@pytest.mark.skipif(not RUN, reason=WHY)
def test_a_statement_with_no_time_of_day_is_read_and_the_page_says_whose_order(served):
    """The wall `p5n` measured four times out of four, in the real page.

    Such a file is read in the order of its rows -- pre-registered, disclosed
    before anything is measured, and tested against the reverse. Both
    sentences have to reach the reader: the one that says the order is ours,
    and the one that says what reversing it did.
    """
    from playwright.sync_api import sync_playwright

    text = ("Date,Action,Symbol,Quantity,Price\n"
            "2026-03-02,Buy,NOTREAL,100,$40.51\n"
            "2026-03-02,Sell,NOTREAL,100,$40.95\n"
            "2026-03-13,Buy,NOTREAL,100,$41.10\n"
            "2026-03-13,Sell,NOTREAL,100,$41.60\n")
    broke = []
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("pageerror", lambda error: broke.append(str(error)))
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        page.select_option("#market", "us_equity")
        page.fill("#spread_cents", "1")
        page.set_input_files("#file", files=[{
            "name": "statement.csv", "mimeType": "text/csv",
            "buffer": text.encode()}])
        page.wait_for_selector("#mapping:not(.hidden)", timeout=30000)
        before = " ".join(page.text_content("#said").split())
        page.click("#go")
        page.wait_for_selector("#out iframe", timeout=60000)
        inside = " ".join(
            page.frame_locator("#out iframe").locator("body").inner_text().split())
        browser.close()

    assert broke == [], broke
    # Said before a number is shown, and again on the sheet.
    assert "carried no time of day" in before
    assert "nobody was asked" in before
    assert "carried no time of day" in inside
    assert "with the rows reversed inside each date" in inside
    assert "2 of 2 trades" in inside


# --- p5p: the same date, read the same way in the browser ---------------


@pytest.mark.skipif(not RUN, reason=WHY)
def test_the_browser_reads_the_awkward_stamps_the_same_way_this_check_does(served):
    """The cross-version worry, pinned where it would bite.

    `datetime.fromisoformat` learned to read a trailing `Z` in Python 3.11.
    This check runs on whatever Python is here, the Mac runs 3.13 and the page
    runs Pyodide 3.14 -- so an engine that left the offset to the standard
    library would read a file one way here and another in the reader's tab.
    The offset is stripped by `engine/dates.py` instead, and this asserts the
    browser agrees with this process, stamp for stamp.
    """
    from playwright.sync_api import sync_playwright

    stamps = ["2024-04-18T18:09:12Z", "2023-06-02 16:06:47-04:00",
              "20230522", "02-Apr-2025", "19-12-2022", "18.01.2025 15:18:55",
              "May 5, 2020, 10:10:57 PM", "23/12/24"]
    here = []
    for one in stamps:
        problems = []
        got = _moment(one, "the time", 1, problems, DAY_FIRST)
        here.append(None if problems else got.isoformat())

    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        there = page.evaluate(
            "([cells]) => window.momentsFor(cells)", [stamps])
        browser.close()

    assert json.loads(there) == here


# --- p8b and p8c: two new markets, on the page --------------------------


@pytest.mark.skipif(not RUN, reason=WHY)
def test_the_two_new_market_doors_work_in_the_browser(served):
    """Forex and UK shares, through the real page.

    Both ask for the spread in the units of the price -- there is no minor
    unit true of pips, pence, yen and reais at once -- and both put a sentence
    on the sheet that nobody can read as a number: the forex one says the
    dealer was the counterparty, the UK one says which statutory charge was
    applied and where the rate was read.
    """
    from playwright.sync_api import sync_playwright

    fx = ("symbol,entry_at,exit_at,direction,entry_price,exit_price,size\n"
          "EURUSD,2026-03-02 10:00,2026-03-02 15:00,long,1.0850,1.0875,10000\n"
          "EURUSD,2026-03-03 10:00,2026-03-03 15:00,long,1.0860,1.0840,10000\n")
    uk = ("symbol,entry_at,exit_at,direction,entry_price,exit_price,size\n"
          "VOD,2026-03-02 10:00,2026-03-05 15:00,long,0.75,0.78,10000\n"
          "VOD,2026-03-09 10:00,2026-03-10 15:00,long,0.76,0.77,10000\n")

    broke, said = [], {}
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("pageerror", lambda error: broke.append(str(error)))
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        offered = page.eval_on_selector_all(
            "#market option", "all => all.map(one => one.value)")
        for market, text in (("forex", fx), ("listed_equity.uk", uk)):
            page.select_option("#market", market)
            page.fill("#spread_price", "0.0005" if market != "forex" else "0.00008")
            page.set_input_files("#file", files=[{
                "name": "record.csv", "mimeType": "text/csv",
                "buffer": text.encode()}])
            page.wait_for_selector("#mapping:not(.hidden)", timeout=30000)
            page.click("#go")
            page.wait_for_selector("#out iframe", timeout=60000)
            said[market] = " ".join(
                page.frame_locator("#out iframe").locator("body")
                .inner_text().split())
            page.evaluate("document.getElementById('out').replaceChildren()")
        browser.close()

    assert broke == [], broke
    assert "forex" in offered and "listed_equity.uk" in offered
    assert "no exchange and no central clearing house" in said["forex"]
    assert "dealer was the counterparty" in said["forex"]
    assert "0.5% on a purchase" in said["listed_equity.uk"]
    assert "gov.uk" in said["listed_equity.uk"]


@pytest.mark.skipif(not RUN, reason=WHY)
def test_every_sourced_market_has_a_door_that_works_in_the_browser(served):
    """One record, every statutory market, through the real page.

    The point is not that four doors open. It is that each one charges its own
    market's rate and says so on the sheet -- and that the three markets whose
    authorities tax a same-day round trip differently say which side of the
    day boundary this record fell on. The record below is held overnight, so
    every one of them should be on the expensive side of it and should say so.
    """
    from engine.markets.listed_equity import STATUTORY, _as_percent, markets
    from playwright.sync_api import sync_playwright

    # One name, 1,000 shares at 100, bought on a Monday and sold on a
    # Thursday: the price makes each market's rate a round number and the
    # dates put it past a day boundary in all four.
    text = ("symbol,entry_at,exit_at,direction,entry_price,exit_price,size\n"
            "XXXXXXX,2026-11-02 10:00,2026-11-05 15:00,long,100.00,101.00,1000\n"
            "XXXXXXX,2026-11-09 10:00,2026-11-12 15:00,long,100.00,99.00,1000\n")

    broke, said = [], {}
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("pageerror", lambda error: broke.append(str(error)))
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        for where in markets():
            page.select_option("#market", "listed_equity." + where)
            page.fill("#spread_price", "0.0")
            page.set_input_files("#file", files=[{
                "name": "record.csv", "mimeType": "text/csv",
                "buffer": text.encode()}])
            page.wait_for_selector("#mapping:not(.hidden)", timeout=30000)
            page.click("#go")
            page.wait_for_selector("#out iframe", timeout=60000)
            said[where] = " ".join(
                page.frame_locator("#out iframe").locator("body")
                .inner_text().split())
            page.evaluate("document.getElementById('out').replaceChildren()")
        browser.close()

    assert broke == [], broke
    for where in markets():
        rates = STATUTORY[where]
        # The door names the market it priced, not the bare country.
        assert "listed_equity." + where in said[where], where
        # The rate came from this market's table and not a neighbour's: both
        # the rate and the URL it was read from are this market's own.
        assert str(rates["source"]) in said[where], where
        assert "{} on a purchase and {} on a sale".format(
            _as_percent(rates["buy_rate"]),
            _as_percent(rates["sell_rate"])) in said[where], where
        # And the charge that landed on the sheet is this market's rate times
        # this record, whatever the page rounded it to for display. The spread
        # was zero and the file carried no commission, so the whole cost is
        # the statutory charge: two trades of 1,000 shares at 100.
        assert "Cost charged" in said[where], where
        shown = said[where].split("Cost charged")[1].split()[0]
        charged = float(shown.replace(",", ""))
        expected = (rates["buy_rate"] + rates["sell_rate"]) * 100.0 * 1000 * 2
        assert charged == pytest.approx(expected, rel=0.01), (where, shown)
        if "intraday_buy_rate" in rates:
            assert "held past a day boundary" in said[where], where
        else:
            assert "held past a day boundary" not in said[where], where


# --- p5e: an export of single fills, and the decision inside it ---------
#
# A fill is not a trade. To measure anything these have to be paired up, and
# pairing is a decision of ours rather than a reading of the file -- so the
# seam is not allowed to hand the page a sheet without also handing it the
# rule, the verdict under the other rule, and the volume left open.


def fill_csv(count=12, left_open=0):
    """Tradovate-ish: one row per execution, buys and sells in no pairs."""
    rows = ["Symbol,Side,Qty,Price,Fill time"]
    for i in range(count):
        day, move = 2 + (i % 20), (6.0 if i % 3 else -5.0)
        rows.append("ESZ5,Buy,1,5312.25,2025-06-{:02d} 09:35".format(day))
        rows.append("ESZ5,Sell,1,{},2025-06-{:02d} 10:35".format(5312.25 + move, day))
    for j in range(left_open):
        rows.append("ESZ5,Buy,1,5300.00,2025-07-{:02d} 09:35".format(1 + j))
    return "\n".join(rows) + "\n"


def fill_columns(text=None):
    return json.loads(look_at_csv(fill_csv() if text is None else text))["columns"]


def test_a_file_of_fills_is_read_now_and_the_page_is_told_pairing_decides():
    """Until p5e this file was refused with "a fill is not a trade". It is read
    now -- and the sentence it used to be refused with is still true, which is
    why `pairing_decides` goes out with the mapping rather than with the sheet.
    The page has to say it before a number is on the screen."""
    looked = json.loads(look_at_csv(fill_csv()))
    assert looked["ok"] and looked["kind"] == FILLS
    assert looked["pairing_decides"] is True
    assert looked["columns"] == {"symbol": "Symbol", "at": "Fill time",
                                 "side": "Side", "size": "Qty", "price": "Price"}
    assert looked["missing"] == []
    assert looked["wanted"] == list(FILL_WANTED), "the fill schema, not the trade one"
    assert looked["first_row"]["Price"] == "5312.25"


def test_a_closed_position_export_does_not_claim_pairing_decided_anything():
    """The flag is the shape's, not a default: a file that already says where
    each trade started and ended had no pairing done to it."""
    looked = json.loads(look_at_csv(broker_csv()))
    assert looked["kind"] == ROUND_TRIP and looked["pairing_decides"] is False


def test_a_fill_export_becomes_a_sheet_and_three_sentences():
    answer = json.loads(sheet_from_fills(fill_csv(), fill_columns(), 5,
                                         commission=0.35, report_number=NUMBER,
                                         issued=ISSUED))
    assert answer["ok"]
    assert answer["rule"] == "fifo"
    assert answer["most_left_open"] == MOST_LEFT_OPEN
    assert len(answer["says"]) == 3
    said = " ".join(answer["says"])
    assert "is a decision" in said, "the page is given the words, not a flag to read"
    assert "first in, first out was used" in said
    assert "last in, first out" in said


def test_the_sheet_from_a_fill_file_is_the_one_the_engine_renders_under_fifo():
    """Nothing is special-cased for the browser. The page's sheet is the sheet
    `inspected_both_ways` makes, byte for byte, or the page is its own engine."""
    text = fill_csv()
    rows = cells_from_csv(text)
    mapped = as_numbers(apply(rows, told(fill_columns(), list(headers_of(rows)),
                                         FILL_WANTED)))
    model, extras_for = MARKETS["cme_futures"](0.35)
    under_fifo, _ = inspected_both_ways(mapped, model, "live", 5, extras_for)

    answer = json.loads(sheet_from_fills(text, fill_columns(), 5, commission=0.35,
                                         report_number=NUMBER, issued=ISSUED))
    assert answer["sheet"] == sheet_html(under_fifo, NUMBER, ISSUED)
    assert answer["verdict"] == under_fifo.verdict


def test_the_verdict_under_the_other_rule_goes_out_beside_the_sheet():
    """The falsification clause reaches the page as a value it cannot miss.
    These fills agree under both rules -- the case that must NOT be flagged."""
    answer = json.loads(sheet_from_fills(fill_csv(), fill_columns(), 5,
                                         commission=0.35))
    assert answer["verdict"] == answer["verdict_under_lifo"]
    assert answer["pairing_sensitive"] is False
    assert "same under both rules" in answer["says"][1]


def test_volume_left_open_is_a_share_and_a_threshold_and_a_sentence():
    """Six buys with no sell. Leaving them out flatters the record, so the
    share goes out as a number, against the 10% that is PROVISIONAL, and in
    words -- a flag nobody renders is a disclosure nobody reads."""
    answer = json.loads(sheet_from_fills(fill_csv(10, left_open=6),
                                         fill_columns(), 5, commission=0.35))
    assert answer["ok"]
    assert answer["left_open_share"] == pytest.approx(6 / 16)
    assert answer["too_much_left_open"] is True
    assert "37.5% of the volume" in answer["says"][2]
    assert "10%" in answer["says"][2] and "provisional" in answer["says"][2]


def test_a_file_in_which_nothing_closed_is_a_sentence_and_not_a_sheet():
    text = "Symbol,Side,Qty,Price,Fill time\n" + "".join(
        "ESZ5,Buy,1,5312.25,2025-06-{:02d} 09:35\n".format(2 + i) for i in range(5))
    answer = json.loads(sheet_from_fills(text, fill_columns(), 5, commission=0.35))
    assert not answer["ok"]
    assert "nothing in this file closed a position" in " ".join(answer["refused"])


def test_a_correction_naming_a_column_a_fill_file_does_not_have_is_refused():
    columns = fill_columns()
    columns["price"] = "Fantasy"
    answer = json.loads(sheet_from_fills(fill_csv(), columns, 5, commission=0.35))
    assert not answer["ok"]
    assert "Fantasy" in " ".join(answer["refused"])


def test_dropping_a_required_fill_column_is_refused_by_name():
    columns = fill_columns()
    del columns["price"]
    answer = json.loads(sheet_from_fills(fill_csv(), columns, 5, commission=0.35))
    assert not answer["ok"]
    assert "price" in " ".join(answer["refused"])


def test_one_column_cannot_be_both_the_side_and_the_price():
    """Pointing the price at the side column is caught by the mapping gate
    before a cell is read, which is a better sentence than a float error."""
    columns = fill_columns()
    columns["price"] = "Side"
    answer = json.loads(sheet_from_fills(fill_csv(), columns, 5, commission=0.35))
    assert not answer["ok"]
    assert "cannot be two quantities" in " ".join(answer["refused"])


def test_a_fill_column_pointed_at_the_wrong_kind_of_cell_is_an_answer():
    """Somebody maps the price onto the account name. It is their mistake and
    it gets a sentence, because a browser would show ours as a trace."""
    text = fill_csv().replace("Symbol,", "Account,Symbol,").replace("ESZ5,", "Sim101,ESZ5,")
    columns = fill_columns(text)
    columns["price"] = "Account"
    answer = json.loads(sheet_from_fills(text, columns, 5, commission=0.35))
    assert not answer["ok"]
    assert "number" in " ".join(answer["refused"])


def test_the_page_shows_the_decision_above_the_sheet_and_not_below_it():
    """Read off the page itself. The sentences and the frame go into `#out` in
    one replace, sentences first, so there is no moment in which the numbers
    are on the screen and the decision is not."""
    page = (ROOT / "web" / "inspect.html").read_text()
    assert "window.fillsFrom" in page
    assert "sheet_from_fills" in page
    assert "pairing_decides" in page, "the mapping step says it before the button"
    assert "paragraphs(answer.says), frame" in page


@pytest.mark.skipif(not RUN, reason=WHY)
def test_a_fill_export_goes_through_the_browser_with_the_network_watched(served):
    """p5e where it happens: fills in, the three sentences and a sheet out,
    browser agreeing with this machine, and not one request for any of it."""
    from playwright.sync_api import sync_playwright

    text = fill_csv()
    asked, watching = [], {"on": False}
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("request", lambda request: asked.append(request.url)
                if watching["on"] else None)
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)
        watching["on"] = True
        looked = json.loads(page.evaluate("([text]) => window.lookAt(text)", [text]))
        made = json.loads(page.evaluate(
            "([text, columns, number, issued]) =>"
            " window.fillsFrom(text, columns, 5, 'live', 0.35, number, issued)",
            [text, looked["columns"], NUMBER, ISSUED.isoformat()]))
        # And rendered the way the page renders it: the sentences, then the
        # sheet in a frame, with the network still under watch.
        shown = page.evaluate(
            "([says, sheet]) => {"
            " const said = document.createElement('div');"
            " for (const line of says) {"
            "   const one = document.createElement('p');"
            "   one.textContent = line; said.appendChild(one); }"
            " const frame = document.createElement('iframe');"
            " document.getElementById('out').replaceChildren(said, frame);"
            " frame.srcdoc = sheet;"
            " return document.getElementById('out').firstElementChild.textContent; }",
            [made["says"], made["sheet"]])
        page.wait_for_timeout(1500)      # time for the frame to ask for anything
        watching["on"] = False
        browser.close()

    assert asked == [], "a fill export reached the network: {}".format(asked)
    assert looked == json.loads(look_at_csv(text))
    assert made == json.loads(sheet_from_fills(
        text, looked["columns"], 5, commission=0.35,
        report_number=NUMBER, issued=ISSUED))
    assert "is a decision" in shown, "the decision is the first thing in #out"


# --- p5c: the promise, and the way to check it --------------------------


def test_the_promise_lives_in_one_place():
    """A promise written twice is a promise that will disagree with itself.
    Both pages ask the engine for it; neither carries its own copy.

    p5d found the copy this test was missing. It banned one phrase, and both
    pages opened with a lede that made the same promise in different words --
    "Nothing is uploaded, nothing is stored" above the engine's own paragraph
    saying it properly. So the ban is on the claim now, in the shapes a page
    would reach for, and not on one sentence.
    """
    softer = ("not sent anywhere", "nothing is uploaded", "nothing uploaded",
              "nothing is stored", "nothing stored", "leaves your computer",
              "never leaves", "is not uploaded", "stays on your computer")
    for name in ("inspect.html", "door-one.html"):
        page = (ROOT / "web" / name).read_text()
        assert 'id="privacy"' in page
        assert "from engine.browser import PRIVACY" in page
        for said in softer:
            assert said not in page.lower(), (
                "{} carries its own copy of the promise: {!r}".format(name, said))


def test_the_promise_says_how_to_check_it():
    """A claim about the network that cannot be checked from the outside is a
    claim the reader has to take on trust, which is the thing this whole
    product refuses to ask of anybody."""
    assert "network tab" in PRIVACY
    assert "no requests at all" in PRIVACY
    assert "came from our server" in PRIVACY, "and it does not overclaim"
    # p5d: it used to open "Your file is read here" and it is shown on door
    # one, which takes no file. One copy means one copy that is true on both.
    assert "your file" not in PRIVACY.lower()
    assert "your record" not in PRIVACY.lower()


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
        # p5d: the positioning is a promise too, and it comes from the engine
        # the same way, so a page cannot soften it on its own.
        forwhat = page.text_content("#what")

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
    assert forwhat.strip() == WHAT_THIS_IS, "and the engine's own positioning"
