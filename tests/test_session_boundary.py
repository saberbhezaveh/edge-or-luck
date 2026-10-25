"""Where one day ends, in a market that never closes.

`p7b`, whose criterion is one sentence: **the code must match the text of the
pre-registration**. So the first test in this file reads
`docs/preregistration-day-boundary.md` and checks the numbers in
`engine/sessions.py` against it, and the rest check that the clause the
document describes actually fires.

The clause matters because the day is not a fact in crypto. It is a choice of
ours, it moves the clustered standard error, and a choice made after seeing
results would be a search. The document fixed 00:00 UTC before any code was
written, and fixed what happens when the verdict depends on it.
"""
import datetime as dt
import re
from pathlib import Path

import pytest

from engine.checks import inspect, inspected_every_boundary, to_frame
from engine.markets.crypto import (FEES_PAID, FUNDING_PAID, SPREAD_BPS,
                                   CryptoPerpetualCost)
from engine.markets.futures import CMEFuturesCost, ONE_TICK
from engine.record import BACKTEST, LIVE, read
from engine.sessions import (BOUNDARIES, CHOSEN, NAMED, OTHERS, SAYS,
                             SENSITIVE_SAYS, session_of)

ROOT = Path(__file__).resolve().parents[1]
PREREGISTERED = ROOT / "docs" / "preregistration-day-boundary.md"


# --- the criterion, read off the document --------------------------------


def test_the_boundaries_in_the_code_are_the_boundaries_in_the_document():
    """The whole of `p7b`. A pre-registration that the code quietly departs
    from is worse than none: it is a claim of discipline with no discipline
    under it."""
    said = PREREGISTERED.read_text(encoding="utf-8")

    chosen = re.search(r"\*\*(\d{2}):(\d{2}) UTC\.\*\*", said)
    assert chosen, "the document no longer states one chosen boundary"
    assert int(chosen.group(1)) == CHOSEN and int(chosen.group(2)) == 0

    others = re.search(r"also computed at \*\*(\d{2}):00 UTC\*\* and "
                       r"\*\*(\d{2}):00 UTC\*\*", said)
    assert others, "the document no longer states two falsifying boundaries"
    assert tuple(int(hour) for hour in others.groups()) == OTHERS


def test_what_the_document_says_happens_when_they_disagree():
    said = PREREGISTERED.read_text(encoding="utf-8")
    assert "boundary-sensitive" in said and "NO grade" in said
    # And the sentence the sheet prints says the same thing in the submitter's
    # words rather than in the document's.
    assert "no grade is issued" in SENSITIVE_SAYS
    assert "00:00, 08:00 and 16:00" in SENSITIVE_SAYS
    assert NAMED == "session boundary"


def test_the_reason_the_document_gave_is_the_reason_the_code_gives():
    """00:00 was chosen because the venues use it -- for daily candles and for
    funding settlement -- and not because we like it."""
    said = PREREGISTERED.read_text(encoding="utf-8")
    assert "funding settlement" in said
    assert "funding settlement" in SAYS or "funding settlement" in \
        __import__("engine.sessions", fromlist=["x"]).__doc__


# --- the day itself -------------------------------------------------------


def test_the_chosen_boundary_groups_exactly_as_the_engine_always_did():
    """At 00:00 the session is the calendar date, so every market that
    supplies its own day is grouped as it was before any of this existed."""
    for hour in (0, 3, 12, 23):
        at = dt.datetime(2025, 6, 2, hour, 30)
        assert session_of(at, CHOSEN) == at.date()


def test_a_later_boundary_puts_the_early_hours_in_the_day_before():
    early = dt.datetime(2025, 6, 2, 3, 30)
    assert session_of(early, 8) == dt.date(2025, 6, 1)
    assert session_of(early, 16) == dt.date(2025, 6, 1)
    late = dt.datetime(2025, 6, 2, 20, 30)
    assert session_of(late, 8) == dt.date(2025, 6, 2)
    assert session_of(late, 16) == dt.date(2025, 6, 2)


def test_only_the_three_pre_registered_boundaries_exist():
    """A fourth one tried later is a search, which is the thing the document
    was written to prevent."""
    for invented in (1, 5, 12, -8):
        with pytest.raises(ValueError) as refused:
            session_of(dt.datetime(2025, 6, 2), invented)
        assert "pre-registration" in str(refused.value)


# --- and it reaches the measurement ---------------------------------------


def crypto_rows(hours, count=18):
    out = []
    for i in range(count):
        hour = hours[i % len(hours)]
        day = 2 + i // len(hours)
        out.append({
            "symbol": "BTCUSDT" if i % 2 else "ETHUSDT",
            "entry_at": "2025-06-{:02d} {:02d}:30".format(day, hour),
            "exit_at": "2025-06-{:02d} {:02d}:45".format(day, hour),
            "direction": "long" if i % 3 else "short",
            "entry_price": 60000.0,
            "exit_price": 60000.0 + (300.0 if i % 3 else -240.0) + (i % 5) * 7,
            "size": 0.1, "stop_price": 59500.0, "funding": 2.0,
        })
    return out


def a_record(hours, provenance=LIVE):
    return read(crypto_rows(hours), provenance=provenance, variants_tried=5,
                extras_columns=("funding",))


def crypto_extras(trade):
    return {FEES_PAID: 3.0, SPREAD_BPS: 1.0,
            FUNDING_PAID: float(trade.extras.get("funding", 0))}


def test_moving_the_boundary_really_moves_the_grouping():
    """If it did not, there would be nothing to falsify."""
    record = a_record((23, 7, 15))
    days = {hour: {row["date"] for row in to_frame(
        record, CryptoPerpetualCost(), crypto_extras, hour)}
        for hour in BOUNDARIES}
    assert days[0] != days[8], days


def test_a_record_that_says_the_same_thing_three_times_is_told_so():
    sheet, every = inspected_every_boundary(
        a_record((3, 20)), CryptoPerpetualCost(), crypto_extras)
    assert len({one.verdict for one in every.values()}) == 1
    assert NAMED not in sheet.sensitive
    assert SAYS in sheet.notes
    assert "the verdict was the same under all three" in SAYS


def test_a_record_whose_verdict_moves_with_the_line_gets_no_grade():
    """Not constructed: these are ordinary trades at 23:30, 07:30 and 15:30,
    and the verdict really does differ between 00:00 and 08:00. That is the
    whole reason the clause was written before the code."""
    sheet, every = inspected_every_boundary(
        a_record((23, 7, 15)), CryptoPerpetualCost(), crypto_extras)
    assert len({one.verdict for one in every.values()}) > 1, every
    assert NAMED in sheet.sensitive
    assert not sheet.gradeable
    assert SENSITIVE_SAYS in sheet.notes


def test_the_sheet_it_issues_is_the_one_at_the_chosen_boundary():
    """The other two exist to disagree with it, not to replace it."""
    record = a_record((23, 7, 15))
    sheet, every = inspected_every_boundary(record, CryptoPerpetualCost(),
                                            crypto_extras)
    at_midnight = inspect(record, CryptoPerpetualCost(), crypto_extras, CHOSEN)
    assert sheet.verdict == at_midnight.verdict
    assert every[CHOSEN].verdict == at_midnight.verdict


def test_a_voided_record_is_not_measured_three_times_to_say_nothing():
    sheet, every = inspected_every_boundary(
        a_record((3, 20), provenance=BACKTEST), CryptoPerpetualCost(),
        crypto_extras)
    assert sheet.verdict == "void"
    assert SAYS not in sheet.notes and SENSITIVE_SAYS not in sheet.notes


# --- and leaves alone the markets that have a day of their own ------------


def test_a_market_with_a_session_of_its_own_is_not_given_one_of_ours():
    """A stock market opens and closes and a futures contract settles. There
    the day is not our choice, so there is nothing to falsify and nothing to
    say about it."""
    from engine.browser import measure_rows

    rows = [{"symbol": "ESZ5",
             "entry_at": "2025-06-{:02d} 23:35".format(2 + i % 20),
             "exit_at": "2025-06-{:02d} 23:45".format(2 + i % 20),
             "direction": "long" if i % 3 else "short",
             "entry_price": 5312.25,
             "exit_price": 5312.25 + (6.0 if i % 3 else -5.0),
             "size": 1, "stop_price": 5307.25} for i in range(24)]
    measured = measure_rows(rows, LIVE, 5, "cme_futures", 0.35)
    assert CMEFuturesCost().supplies_its_own_day
    assert SAYS not in measured.sheet.notes
    assert NAMED not in measured.sheet.sensitive


def test_a_crypto_record_through_the_seam_carries_the_clause():
    from engine.browser import measure_rows

    measured = measure_rows(crypto_rows((3, 20)), LIVE, 5, "crypto_perpetual",
                            commission=3.0, spread_bps=1.0)
    assert SAYS in measured.sheet.notes
    assert not CryptoPerpetualCost().supplies_its_own_day
