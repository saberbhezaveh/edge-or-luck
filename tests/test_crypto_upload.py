"""A crypto record, from the file somebody exports to the sheet. `p7c`.

`p7a` built the cost model and nothing could reach it: there was no funding
column in the mapping, no spread field on the page and no way to say which
market a file was from. This is that path.

ON THE HEADERS BELOW. No crypto venue's CURRENT export was confirmed header by
header -- see `docs/broker-exports-crypto.md` for what was and was not found.
So the file in these tests is shaped like a closed-position export rather than
claimed to be one venue's, the lookup recognises only unambiguous words, and
the thing that makes a mapping safe is the step that was already there: the
submitter sees every column and confirms.
"""
import json
import os

import pytest

# The bundle-building and serving fixtures live with the other browser tests.
# Imported rather than copied: two of them would be two things to keep the
# same, which is the arrangement this repository turns down everywhere else.
from tests.test_browser_port import built, served  # noqa: F401

from engine.browser import (look_at_csv, measure_rows, sheet_from_mapping,
                            sheet_or_refusal)
from engine.mapping import ROUND_TRIP, WANTED, obvious
from engine.markets.crypto import CryptoPerpetualCost
from engine.record import LIVE, read
from engine.sessions import SAYS

PERPETUAL, SPOT = "crypto_perpetual", "crypto_spot"

HEADERS = ("Contract,Closing Direction,Qty,Entry Price,Exit Price,"
           "Entry Time,Exit Time,Fee,Funding Fee")


def crypto_csv(count=18, funding="2.0", fee="3.0"):
    """Closed positions, the shape a perpetual record arrives in.

    The funding column is one the submitter joined on from their transaction
    ledger: no venue puts it on the trade itself, which is the whole reason
    the hint on the page says where to find it.
    """
    rows = [HEADERS]
    for i in range(count):
        day = 2 + i // 2
        rows.append(",".join([
            "BTCUSDT", "Long" if i % 3 else "Short", "0.1", "60000.0",
            str(60000.0 + (300.0 if i % 3 else -240.0) + (i % 5) * 7),
            "2025-06-{:02d} 03:30".format(day),
            "2025-06-{:02d} 20:30".format(day), fee, funding]))
    return "\n".join(rows) + "\n"


def mapping_for(text=None):
    looked = json.loads(look_at_csv(text or crypto_csv()))
    columns = dict(looked["columns"])
    # The fee is pointed at by hand: a bare "Fee" column is deliberately NOT
    # looked up (tests/test_engine_mapping.py says why -- on a futures export
    # it is as likely to be the exchange's, which that model adds separately).
    columns["commission"] = "Fee"
    return looked, columns


# --- the file is offered the column it needs ----------------------------


def test_the_mapping_offers_a_funding_column_on_every_file():
    """It is optional and it is offered, the way a stop is. A column the page
    never shows is a column nobody can map."""
    assert "funding" in WANTED
    looked = json.loads(look_at_csv(crypto_csv()))
    assert looked["ok"] and looked["kind"] == ROUND_TRIP
    assert "funding" in looked["wanted"]


def test_a_funding_column_is_recognised_by_its_name():
    """Unlike the fee, nothing else in a trading export is called funding."""
    assert obvious(["Contract", "Funding Fee"]).columns.get("funding") == "Funding Fee"
    for spelling in ("Funding", "funding paid", "Total Funding"):
        assert obvious(["Contract", spelling]).columns.get("funding") == spelling


def test_a_file_with_no_funding_column_still_maps():
    """Spot has no funding, and a perpetual record whose owner has not joined
    their ledger yet is still a record. Optional means optional."""
    plain = crypto_csv().replace(",Funding Fee", "").replace(",2.0\n", "\n")
    looked = json.loads(look_at_csv(plain))
    assert looked["ok"] and "funding" not in looked["columns"]


# --- and it reaches the cost --------------------------------------------


def test_funding_out_of_the_file_reaches_the_trade_as_a_number():
    """Mapped by the submitter, read as money by `read`, and on the trade --
    which is where the cost model looks for it."""
    _, columns = mapping_for()
    answer = json.loads(sheet_from_mapping(
        crypto_csv(), columns, 5, market=PERPETUAL, spread_bps=1.0))
    assert answer["ok"]
    record = read(rows_of(crypto_csv(), columns), provenance=LIVE,
                  variants_tried=5, extras_columns=("funding",))
    assert all(trade.extras["funding"] == 2.0 for trade in record.trades)


def rows_of(text, columns):
    from engine.browser import as_numbers, cells_from_csv
    from engine.mapping import apply, headers_of, told

    rows = cells_from_csv(text)
    return as_numbers(apply(rows, told(dict(columns), list(headers_of(rows)))))


def test_the_whole_cost_is_the_fee_the_spread_and_the_funding():
    _, columns = mapping_for()
    measured = measure_rows(rows_of(crypto_csv(), columns), LIVE, 5, PERPETUAL,
                            None, spread_bps=1.0)
    c1 = measured.sheet.by_code("C1")
    assert c1.outcome == "pass"
    # 18 positions: fee 3.0 each, funding 2.0 each, and the spread on top.
    assert c1.measured["cost_total"] > 18 * 5.0
    assert "a share of what you traded" in c1.says
    assert "nothing of ours was added on top" in c1.says


def test_without_the_funding_column_nothing_is_priced_and_it_says_where_to_look():
    """The whole point of the market. A record priced without funding is a
    record priced without the part that grows while you hold it."""
    plain = crypto_csv().replace(",Funding Fee", "").replace(",2.0\n", "\n")
    looked, columns = mapping_for(plain)
    columns.pop("funding", None)
    measured = measure_rows(rows_of(plain, columns), LIVE, 5, PERPETUAL,
                            None, spread_bps=1.0)
    c1 = measured.sheet.by_code("C1")
    assert c1.outcome == "not_run"
    assert "could not be priced" in c1.says

    # And the model's own sentence, which is the one that names the file.
    from engine.costs import MissingInput
    with pytest.raises(MissingInput) as refused:
        CryptoPerpetualCost().round_trip(_a_trip())
    assert "FUNDING_FEE" in str(refused.value)


def _a_trip():
    import datetime as dt

    from engine.costs import BUY, SELL, Leg, RoundTrip

    return RoundTrip("BTCUSDT",
                     Leg(60000.0, 0.1, BUY, dt.datetime(2025, 6, 2, 3, 30)),
                     Leg(60300.0, 0.1, SELL, dt.datetime(2025, 6, 2, 20, 30)),
                     {"fees_paid": 3.0, "spread_bps": 1.0})


def test_spot_asks_for_no_funding_at_all():
    _, columns = mapping_for()
    measured = measure_rows(rows_of(crypto_csv(), columns), LIVE, 5, SPOT,
                            None, spread_bps=1.0)
    assert measured.sheet.by_code("C1").outcome == "pass"


def test_a_column_mapped_to_funding_that_holds_words_is_a_sentence():
    """`read` reads the optional money columns as money, so a mis-mapped
    column is the same kind of answer as every other bad column in the file
    rather than a float() somewhere inside a cost model."""
    text = crypto_csv(funding="not a number")
    _, columns = mapping_for(text)
    answer = json.loads(sheet_from_mapping(text, columns, 5, market=PERPETUAL,
                                           spread_bps=1.0))
    assert not answer["ok"]
    said = " ".join(answer["refused"])
    assert "funding" in said and "not a number" in said
    assert "Traceback" not in said


def test_a_crypto_sheet_carries_the_session_boundary_clause():
    _, columns = mapping_for()
    measured = measure_rows(rows_of(crypto_csv(), columns), LIVE, 5, PERPETUAL,
                            None, spread_bps=1.0)
    assert SAYS in measured.sheet.notes


def test_a_futures_record_is_unchanged_by_any_of_this():
    """The regression that matters: funding is optional, the market is a
    choice, and a futures file that knew about neither still reads."""
    csv = ["symbol,entry_at,exit_at,direction,entry_price,exit_price,size,stop_price"]
    for i in range(24):
        day = 2 + (i % 20)
        csv.append("ESZ5,2025-06-{:02d} 09:35,2025-06-{:02d} 11:05,{},5312.25,{},1,5307.25"
                   .format(day, day, "long" if i % 3 else "short",
                           5312.25 + (6.0 if i % 3 else -5.0)))
    answer = json.loads(sheet_or_refusal("\n".join(csv) + "\n", 5, commission=0.35))
    assert answer["ok"]
    assert SAYS not in answer["sheet"]


# --- the page -------------------------------------------------------------


def test_the_page_asks_which_market_and_asks_the_right_question_for_it():
    from pathlib import Path

    page = (Path(__file__).resolve().parents[1] / "web" / "inspect.html").read_text()
    assert 'id="market"' in page
    for market in ("cme_futures", "crypto_perpetual", "crypto_spot"):
        assert market in page
    assert 'id="spread_bps"' in page
    # The futures question and the crypto question are not both asked at once.
    assert "commission-field" in page and "spread-field" in page
    assert "marketChanged" in page
    # And the hint says where funding lives, because that is the one thing a
    # submitter will not have in the file they first reach for.
    assert "separate record in your transaction ledger" in page
    assert 'byId("market").value, byId("spread_bps").value' in page  # noqa: E501
    assert 'byId("spread_cents").value' in page, "and the stock field beside it"


# --- and in the browser ---------------------------------------------------

RUN = os.getenv("RUN_BROWSER_TESTS") == "1"
WHY = "browser test; set RUN_BROWSER_TESTS=1 (needs playwright and a chromium)"


@pytest.mark.skipif(not RUN, reason=WHY)
def test_a_crypto_record_goes_through_the_page_in_a_browser(served):
    """`p7c`'s criterion in the place it happens: a closed-position export
    with a funding column, the market chosen, the spread given, and a sheet
    out -- with the network under watch for all of it."""
    from playwright.sync_api import sync_playwright

    text = crypto_csv()
    _, columns = mapping_for(text)
    asked, watching = [], {"on": False}
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.on("request", lambda request: asked.append(request.url)
                if watching["on"] else None)
        page.goto(served)
        page.wait_for_function("window.ready === true", timeout=180000)

        # Choosing the market changes which question the form asks.
        page.select_option("#market", "crypto_perpetual")
        assert page.is_hidden("#commission-field")
        assert page.is_visible("#spread-field")
        assert page.is_visible("#crypto-hint")

        watching["on"] = True
        made = json.loads(page.evaluate(
            "([text, columns]) => window.sheetFrom("
            " text, columns, 5, 'live', '', 'PREVIEW', '2026-10-25',"
            " 'crypto_perpetual', 1.0)",
            [text, columns]))
        watching["on"] = False
        browser.close()

    assert asked == [], "a crypto record reached the network: {}".format(asked)
    assert made["ok"]
    import datetime as dt
    assert made == json.loads(sheet_from_mapping(
        text, columns, 5, market="crypto_perpetual", spread_bps=1.0,
        report_number="PREVIEW", issued=dt.date(2026, 10, 25)))
    assert "a share of what you traded" in made["sheet"]
