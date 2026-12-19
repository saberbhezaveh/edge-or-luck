"""A US stock record, from the file somebody exports to the sheet. `p8a`.

The model (`engine/markets/us_equity.py`) was the FIRST implementation of the
cost interface and has passed the contract test since the day the interface
existed -- which is what `p8a`'s criterion asked for, so the criterion was
already met and was the wrong criterion. What was missing was a door: until
this task the page offered CME futures and two crypto markets, so a stranger
with a record of stocks -- the commonest record there is -- could do nothing
with the product at all. This is that path.

The one thing worth being careful about: THE UNIT. Crypto's spread is asked in
basis points and a stock's in cents a share, because that is what each trader
observes, and they are different numbers -- one cent on a $300 share is a third
of a basis point. They do not share a field and they do not share a parameter.
"""
import datetime as dt
import json
import os

import pytest

# The bundle-building and serving fixtures live with the other browser tests.
from tests.test_browser_port import built, served  # noqa: F401

from engine.browser import MARKETS, look_at_csv, measure_rows, sheet_from_mapping
from engine.markets.us_equity import AGGRESSIVE, PASSIVE, USEquityCost
from engine.record import LIVE

HEADERS = ("symbol,entry_at,exit_at,direction,entry_price,exit_price,size,"
           "stop_price")


def stock_csv(count=24, entry=182.40):
    rows = [HEADERS]
    for i in range(count):
        day = 2 + (i % 20)
        moved = (1.70 if i % 3 else -1.40) + (i % 5) * 0.05
        rows.append(",".join([
            "AAPL", "2025-06-{:02d} 09:35".format(day),
            "2025-06-{:02d} 11:05".format(day),
            "long" if i % 3 else "short", "{:.2f}".format(entry),
            "{:.2f}".format(entry + moved), "100", "180.50"]))
    return "\n".join(rows) + "\n"


def mapping_for(text=None):
    looked = json.loads(look_at_csv(text or stock_csv()))
    return looked, dict(looked["columns"])


def rows_of(text=None):
    from engine.browser import as_numbers, cells_from_csv
    return as_numbers(cells_from_csv(text or stock_csv()))


# --- the door exists at all ----------------------------------------------


def test_the_engine_knows_the_market_a_stock_record_comes_from():
    assert "us_equity" in MARKETS
    model, extras_for = MARKETS["us_equity"](spread_cents=1.0)
    assert isinstance(model, USEquityCost)


def test_a_cent_is_turned_into_dollars_and_nothing_else_is_supplied():
    _, extras_for = MARKETS["us_equity"](spread_cents=1.0)
    assert extras_for(None) == {"spread": 0.01}


# --- the unit, which is the only dangerous part --------------------------


def test_cents_and_basis_points_do_not_share_a_parameter():
    """The guard that matters. A spread in cents arriving where basis points
    were meant is a cost read wrong, and on a $300 share it is wrong by three
    times in the direction a cost may never be wrong."""
    _, stock_extras = MARKETS["us_equity"](spread_bps=99.0)
    assert stock_extras(None) == {}, "the stock door does not read basis points"

    _, crypto_extras = MARKETS["crypto_perpetual"](spread_cents=99.0)
    assert "spread_bps" not in crypto_extras(_trade()), \
        "the crypto door does not read cents"


class _trade:
    extras = {}


def test_the_two_units_are_not_the_same_number_on_a_real_price():
    """Stated as arithmetic so the comment cannot drift from the fact."""
    price = 300.0
    a_cent = 0.01
    one_bps = price * 1e-4
    assert one_bps == pytest.approx(0.03)
    assert one_bps > 3 * a_cent - 1e-12


# --- what the sheet says -------------------------------------------------


def test_a_stock_record_is_priced_from_the_cents_it_was_given():
    sheet = measure_rows(rows_of(), LIVE, 5, "us_equity", None,
                         spread_cents=1.0).sheet
    assert sheet.by_code("C1").outcome == "pass"
    assert sheet.by_code("C1").measured["cost_total"] > 0


def test_without_a_spread_the_cost_is_unmeasured_and_never_invented():
    """`p3e`'s answer, in this market: a record we cannot price still gets a
    sheet, and C1 says how many trades went unpriced. A zero spread would be
    the most flattering number available."""
    sheet = measure_rows(rows_of(), LIVE, 5, "us_equity", None).sheet
    told = sheet.by_code("C1")
    assert told.outcome != "pass"
    assert "could not be priced" in told.says
    assert "invent" in told.says


def test_the_sheet_says_both_legs_were_charged_the_spread():
    """The model's own sentence, which is the assumption that can only make a
    record look worse. It reaches the sheet rather than staying in the code."""
    sheet = measure_rows(rows_of(), LIVE, 5, "us_equity", None,
                         spread_cents=1.0).sheet
    assert any("crossing the spread" in note for note in sheet.notes) or \
        "crossing the spread" in sheet.by_code("C1").says


def test_the_page_cannot_turn_the_spread_off():
    """USEquityCost will charge no spread at all for a resting order, which is
    true of a patient trader and is also a one-click way to make any record
    look better. The page is not given that switch: nothing on it names the
    passive style and no control carries it."""
    page = _page()
    assert "us_equity" in page and 'id="spread_cents"' in page
    assert PASSIVE not in page
    assert '"style"' not in page and "'style'" not in page
    # The model still has both, for a caller who can justify one in writing --
    # which is why the switch being absent from the PAGE is the property here.
    assert AGGRESSIVE != PASSIVE
    assert USEquityCost().assumptions(_a_resting_trip())[0].startswith(
        "Your orders were taken as resting")


def _a_resting_trip():
    from engine.costs import BUY, SELL, Leg, RoundTrip
    at = dt.datetime(2025, 6, 2, 10, 30)
    return RoundTrip(symbol="AAPL",
                     entry=Leg(182.40, 100, BUY, at),
                     exit=Leg(184.10, 100, SELL, at),
                     extras={"spread": 0.01, "style": PASSIVE})


def _page():
    import pathlib
    return (pathlib.Path(__file__).resolve().parents[1] / "web" / "inspect.html"
            ).read_text(encoding="utf-8")


def test_the_page_asks_for_cents_and_says_what_it_measured():
    page = _page()
    assert '<option value="us_equity">US stocks</option>' in page
    assert "in cents a share" in page
    assert "median was <b>one cent</b> a share" in page
    assert "can overstate what you paid and never understate it" in page
    assert 'byId("spread_cents").value' in page


# --- and in the browser ---------------------------------------------------

RUN = os.getenv("RUN_BROWSER_TESTS") == "1"
WHY = "browser test; set RUN_BROWSER_TESTS=1 (needs playwright and a chromium)"


@pytest.mark.skipif(not RUN, reason=WHY)
def test_a_stock_record_goes_through_the_page_in_a_browser(served):
    """The commonest record there is, through the real page, with the network
    watched for every second of it."""
    from playwright.sync_api import sync_playwright

    text = stock_csv()
    _, columns = mapping_for(text)
    asked, watching = [], {"on": False}
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("request", lambda request: asked.append(request.url)
                if watching["on"] else None)
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)

        page.select_option("#market", "us_equity")
        assert page.is_hidden("#commission-field"), "US brokers charge nothing"
        assert page.is_hidden("#spread-field"), "basis points belong to crypto"
        assert page.is_visible("#cents-field")
        assert page.is_visible("#stock-hint")

        watching["on"] = True
        made = json.loads(page.evaluate(
            "([text, columns]) => window.sheetFrom("
            " text, columns, 5, 'live', '', 'PREVIEW', '2026-11-05',"
            " 'us_equity', null, 1.0)",
            [text, columns]))
        watching["on"] = False
        browser.close()

    assert asked == [], "a stock record reached the network: {}".format(asked)
    assert made["ok"]
    assert made == json.loads(sheet_from_mapping(
        text, columns, 5, market="us_equity", spread_cents=1.0,
        report_number="PREVIEW", issued=dt.date(2026, 11, 5)))
