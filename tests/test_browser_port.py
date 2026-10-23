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

from engine.browser import rows_from_csv, sheet_from_csv
from tests.equivalence_records import shapes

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
def served(tmp_path_factory):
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
        yield "http://127.0.0.1:{}/index.html".format(port)
    finally:
        server.shutdown()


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
        produced = page.evaluate(
            "([text, number, issued]) => window.inspectCsv(text, 12, number, issued,"
            " 'live', 0.35)",
            [a_csv(), NUMBER, ISSUED.isoformat()])
        watching["on"] = False
        browser.close()

    assert asked == [], "the page reached the network while inspecting a record"
    assert produced == sheet_from_csv(a_csv(), 12, commission=0.35,
                                      report_number=NUMBER, issued=ISSUED), \
        "the browser's sheet is not the one this machine's Python renders"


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
            there[name] = page.evaluate(
                "([text, variants, number, issued, provenance, commission]) =>"
                " window.inspectCsv(text, variants, number, issued, provenance, commission)",
                [csv, variants, NUMBER, ISSUED.isoformat(), provenance, commission])
        browser.close()

    apart = sorted(name for name in wanted if here[name] != there[name])
    assert not apart, "the browser and this machine disagree on: {}".format(apart)
