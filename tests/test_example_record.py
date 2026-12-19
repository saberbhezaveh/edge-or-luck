"""The invented record the page offers somebody who has no record of their own.

Task `p5h`. The first stranger who opened the published page saw it, had no
broker export on hand, and left -- which left `p5g` (one stranger, no help,
gets a sheet) with no way to happen at all. So the page carries twenty-four
trades nobody made.

Two things about it are not decoration and are tested here.

IT IS IN THE PAGE, NOT BEHIND A FETCH. `engine.browser.PRIVACY` invites the
reader to leave their network tab open and see no requests at all. An example
that arrived over the network would break the one promise it exists to let
people check.

IT IS VOID. We invented the trades, so there is nothing in them to measure, and
`engine/gates.py` has already said why no figure may be printed beside the word
void: the figure gets quoted without the word. The example demonstrates the
PATH -- choose a file, confirm the columns, press the button -- and not an
output. A public example that carries real numbers has to come from a
consenting submitter, which is gate G3 and is not this.
"""
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from engine.browser import (as_numbers, cells_from_csv, look_at_csv,
                            measure_rows, sheet_from_mapping)
from engine.mapping import apply, headers_of, told
from engine.gates import EXAMPLE_BANNER, voided
from engine.record import BACKTEST, EXAMPLE, LIVE, NOT_A_RECORD, read
from engine.sheet import VOID

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "web" / "inspect.html"
ISSUED = dt.date(2026, 11, 14)


def example_csv():
    """The file, read out of the page, because the page is where it lives."""
    page = PAGE.read_text(encoding="utf-8")
    found = re.search(
        r'<script type="text/plain" id="example-csv">(.*?)</script>',
        page, re.S)
    assert found, "the page no longer carries an example record"
    return found.group(1).strip() + "\n"


def mapped():
    return json.loads(look_at_csv(example_csv()))


def a_sheet():
    looked = mapped()
    answer = json.loads(sheet_from_mapping(
        example_csv(), looked["columns"], 1, provenance=EXAMPLE,
        market="us_equity", spread_cents=1.0, report_number="PREVIEW",
        issued=ISSUED))
    assert answer["ok"], answer
    return answer


# --- the file ------------------------------------------------------------


def test_the_example_is_a_file_this_engine_can_actually_read():
    looked = mapped()
    assert looked["ok"], looked
    assert looked["rows"] == 24
    assert looked["unused"] == []
    # Closed positions, not single executions: the example must not also be a
    # lesson in a pairing rule the reader did not ask about.
    assert looked["pairing_decides"] is False


def test_every_column_the_engine_needs_is_guessed_without_the_reader_helping():
    """The point of the example is that somebody with nothing can press two
    buttons. A guess they have to correct first is a worse demonstration than
    no example."""
    guessed = mapped()["columns"]
    for ours in ("symbol", "entry_at", "exit_at", "direction",
                 "entry_price", "exit_price", "size"):
        assert guessed.get(ours), ours


def test_nothing_in_the_example_can_be_mistaken_for_a_real_instrument():
    """No US ticker is seven letters long. A reader who screenshots this sheet
    screenshots a name that does not trade anywhere."""
    rows = example_csv().strip().splitlines()[1:]
    names = {row.split(",")[0] for row in rows}
    assert names, "no rows"
    for name in names:
        assert len(name) > 5, name


# --- what it produces ----------------------------------------------------


def test_the_example_produces_a_void_sheet_and_not_a_result():
    text = example_csv()
    cells = cells_from_csv(text)
    rows = as_numbers(apply(cells, told(dict(mapped()["columns"]),
                                        list(headers_of(cells)))))
    sheet = measure_rows(rows, EXAMPLE, 1, market="us_equity",
                         spread_cents=1.0).sheet
    assert sheet.verdict == VOID
    assert len(sheet.findings) == 1
    assert sheet.findings[0].code == "G1"
    assert sheet.findings[0].says == EXAMPLE_BANNER
    assert sheet.findings[0].measured == {}
    # Nothing to quote: the three numbers a sheet puts beside its bar are all
    # absent, which is the arrangement `engine/gates.voided` exists to keep.
    assert sheet.measured_t is None
    assert sheet.bar is None
    assert sheet.trades_needed is None


def test_the_rendered_sheet_says_it_is_void_and_says_who_invented_it():
    html = a_sheet()["sheet"]
    assert "VOID" in html
    assert "invented" in html


def test_the_example_provenance_is_not_a_name_the_reader_could_have_typed():
    """`live`, `backtest`, `example` and nothing else -- a file that claims
    some fourth thing is refused rather than guessed at."""
    assert EXAMPLE in NOT_A_RECORD
    assert BACKTEST in NOT_A_RECORD
    assert LIVE not in NOT_A_RECORD
    with pytest.raises(Exception):
        read([{"symbol": "NOTREAL"}], provenance="demo", variants_tried=1)


def test_voiding_is_for_the_two_provenances_that_are_not_records():
    record = read(
        [{"symbol": "NOTREAL", "entry_at": "2026-03-02 10:05",
          "exit_at": "2026-03-02 11:16", "direction": "long",
          "entry_price": "40.51", "exit_price": "40.45", "size": "100"}],
        provenance=LIVE, variants_tried=1)
    with pytest.raises(ValueError):
        voided(record, "us_equity")


def test_the_verdict_does_not_spell_a_provenance_out_for_itself():
    """The regression this file was written beside.

    `engine/sheet.py` decided VOID by comparing against the literal
    "backtest", so the day a third provenance arrived the sheet carried the
    invented-example banner AND the NOT PASSED stamp -- a sheet that said in
    words that it counted for nothing and in its stamp that it had been
    inspected and failed. The names live in `engine.record` now, and a copy
    here would be a copy that disagrees again.
    """
    code = [line for line in
            (ROOT / "engine" / "sheet.py").read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("#")]
    # The docstring and the comments are allowed to say the words; the code is
    # not, and this reads the code.
    source = "\n".join(code[code.index('from dataclasses import dataclass, field'):])
    for name in ('"backtest"', "'backtest'", '"example"', "'example'"):
        assert name not in source, name


# --- where it lives ------------------------------------------------------


def test_the_example_is_carried_by_the_page_and_never_fetched():
    """PRIVACY promises an empty network tab. An example the page downloads
    would put one request in it -- the one request a reader who took us up on
    that invitation would be looking straight at."""
    page = PAGE.read_text(encoding="utf-8")
    assert 'id="example-csv"' in page
    assert 'getElementById("example-csv")' in page or "example-csv" in page
    # No file to go and get: not a path, not a fetch, nothing in the bundle.
    assert "example-record.csv" not in page
    assert not re.search(r'fetch\(\s*["\'][^"\']*example', page)


def test_the_page_offers_the_example_and_says_what_comes_back():
    """A reader who presses it gets VOID. Saying so first is the difference
    between a demonstration and a disappointment."""
    page = PAGE.read_text(encoding="utf-8")
    flat = " ".join(page.split())
    assert 'id="try-example"' in flat
    assert "No file?" in flat
    assert "VOID and carries no numbers" in flat
    assert 'value="example"' in flat
