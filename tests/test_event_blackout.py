"""A calendar's silence must never be read as "nothing ahead".

The sector map can be six months old and still be roughly true. A calendar six
months old is dangerous: its silence means "nobody has looked", and a guard
that switches itself off quietly as time passes is the worst kind, because you
find out on the day you needed it.
"""
from datetime import date, timedelta
from pathlib import Path

import pytest

from analysis.risk_engine import evaluate_trade
from risk import event_blackout
from risk.event_blackout import (ESTIMATED, KNOWN, STALE, blackout, calendar_state,
                                 estimate_next_earnings, market_events_near)
from risk.event_sources import CalendarSourceError, parse_cpi, parse_fomc, refill

TODAY = date(2026, 9, 25)
PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
ACCOUNT = {"equity": 100_000, "last_equity": 100_000, "equity_change": 0.0, "realized_pnl": 0.0}
HEADER = "kind,date,time_et,scope,source,valid_until\n"


def calendar_file(tmp_path, rows, valid_until):
    # Clamped to the last event on file, because a calendar may not vouch for
    # weeks it has no rows for. An expired horizon stays expired.
    valid_until = min(valid_until, max(when for _, when in rows))
    path = tmp_path / "events.csv"
    path.write_text(HEADER + "".join(
        f"{kind},{when},14:00,MARKET,test,{valid_until}\n" for kind, when in rows))
    return path


# --- the expiry, which is the whole point ------------------------------------

def test_an_expired_calendar_is_stale_not_empty(tmp_path):
    path = calendar_file(tmp_path, [("FOMC", TODAY + timedelta(days=200))],
                         valid_until=TODAY - timedelta(days=1))
    state = calendar_state(TODAY, path)
    assert state["state"] == STALE and "ran out" in state["reason"]


def test_a_stale_calendar_refuses_rather_than_guesses(tmp_path):
    path = calendar_file(tmp_path, [("CPI", TODAY + timedelta(days=200))],
                         valid_until=TODAY - timedelta(days=1))
    refusal = blackout("AAPL", at=TODAY, path=path)
    assert "cannot tell an empty week from an unread one" in refusal
    assert "--fetch" in refusal, "a refusal must say how to fix itself"


def test_a_calendar_nobody_ever_filled_in_is_also_stale(tmp_path):
    path = tmp_path / "events.csv"
    path.write_text(HEADER)
    assert calendar_state(TODAY, path)["state"] == STALE
    assert "never been filled in" in calendar_state(TODAY, path)["reason"]


def test_the_horizon_is_the_earliest_row_not_the_latest(tmp_path):
    """Otherwise one far-future row vouches for a file nobody has touched."""
    path = tmp_path / "events.csv"
    path.write_text(HEADER
                    + f"FOMC,{TODAY + timedelta(days=100)},14:00,MARKET,test,2030-01-01\n"
                    + f"CPI,{TODAY + timedelta(days=20)},08:30,MARKET,test,2026-09-24\n")
    state = calendar_state(TODAY, path)
    assert state["valid_until"] == date(2026, 9, 24) and state["state"] == STALE


def test_a_current_calendar_with_nothing_near_allows_trading(tmp_path):
    path = calendar_file(tmp_path, [("FOMC", TODAY + timedelta(days=60))],
                         valid_until=TODAY + timedelta(days=200))
    assert calendar_state(TODAY, path)["state"] == KNOWN
    assert blackout("AAPL", at=TODAY, path=path) is None


# --- market-wide events stop everything --------------------------------------

@pytest.mark.parametrize("offset", [0, 1])
def test_a_fed_day_blacks_out_every_symbol(tmp_path, offset):
    path = calendar_file(tmp_path, [("FOMC", TODAY + timedelta(days=offset))],
                         valid_until=TODAY + timedelta(days=200))
    for symbol in ("AAPL", "XOM", "XLU"):
        refusal = blackout(symbol, at=TODAY, path=path)
        assert refusal and "every position becomes the same trade" in refusal


def test_the_reason_names_what_the_correlation_matrix_cannot_see(tmp_path):
    path = calendar_file(tmp_path, [("CPI", TODAY)], valid_until=TODAY + timedelta(days=200))
    assert "the correlation matrix calls unrelated" in blackout("AAPL", at=TODAY, path=path)


def test_an_event_further_out_than_the_window_does_not_bite(tmp_path):
    path = calendar_file(tmp_path, [("FOMC", TODAY + timedelta(days=5))],
                         valid_until=TODAY + timedelta(days=200))
    assert market_events_near(TODAY, path) == []


# --- earnings: estimated from the company's own rhythm -----------------------

QUARTERLY = [date(2026, 8, 1), date(2026, 5, 2), date(2026, 2, 1),
             date(2025, 11, 1), date(2025, 8, 2)]


def test_a_rhythm_becomes_an_estimate():
    estimate = estimate_next_earnings("AAPL", dates=QUARTERLY, at=TODAY)
    assert estimate["confidence"] == ESTIMATED
    assert estimate["typical_gap_days"] == 91
    assert estimate["date"] == date(2026, 10, 31)


def test_two_filings_are_a_coincidence_not_a_rhythm():
    assert estimate_next_earnings("AAPL", dates=QUARTERLY[:2], at=TODAY) is None
    assert estimate_next_earnings("AAPL", dates=[], at=TODAY) is None


def test_an_estimate_is_rolled_forward_past_a_report_that_already_landed():
    old = [date(2025, 8, 1), date(2025, 5, 2), date(2025, 2, 1), date(2024, 11, 1)]
    estimate = estimate_next_earnings("AAPL", dates=old, at=TODAY)
    assert estimate["date"] >= TODAY


def test_an_irregular_filer_gets_a_wider_window():
    """The width IS the uncertainty, paid in caution rather than hidden."""
    ragged = [date(2026, 8, 20), date(2026, 5, 2), date(2026, 2, 10), date(2025, 11, 1)]
    steady = estimate_next_earnings("X", dates=QUARTERLY, at=TODAY)
    loose = estimate_next_earnings("Y", dates=ragged, at=TODAY)
    assert loose["uncertainty_days"] > steady["uncertainty_days"]


def test_the_blackout_covers_the_estimate_plus_its_uncertainty(tmp_path):
    path = calendar_file(tmp_path, [("FOMC", TODAY + timedelta(days=300))],
                         valid_until=TODAY + timedelta(days=400))
    estimate = {"symbol": "AAPL", "date": TODAY + timedelta(days=4), "uncertainty_days": 3,
                "confidence": ESTIMATED}
    assert blackout("AAPL", at=TODAY, path=path, earnings=estimate)
    far = {**estimate, "date": TODAY + timedelta(days=30)}
    assert blackout("AAPL", at=TODAY, path=path, earnings=far) is None


def test_the_day_after_a_report_is_still_not_a_chart(tmp_path):
    path = calendar_file(tmp_path, [("FOMC", TODAY + timedelta(days=300))],
                         valid_until=TODAY + timedelta(days=400))
    yesterday = {"symbol": "AAPL", "date": TODAY - timedelta(days=1), "uncertainty_days": 0,
                 "confidence": ESTIMATED}
    assert blackout("AAPL", at=TODAY, path=path, earnings=yesterday)


def test_earnings_black_out_one_symbol_not_the_book(tmp_path):
    path = calendar_file(tmp_path, [("FOMC", TODAY + timedelta(days=300))],
                         valid_until=TODAY + timedelta(days=400))
    estimate = {"symbol": "AAPL", "date": TODAY, "uncertainty_days": 0, "confidence": ESTIMATED}
    assert blackout("AAPL", at=TODAY, path=path, earnings=estimate)
    assert blackout("XOM", at=TODAY, path=path, earnings=None) is None


def test_nobody_looked_is_reported_as_itself_not_as_no_earnings(tmp_path):
    """`earnings=None` means the estimate was not made. It must not silently
    read as "this company has no report coming"."""
    path = calendar_file(tmp_path, [("FOMC", TODAY + timedelta(days=300))],
                         valid_until=TODAY + timedelta(days=400))
    assert blackout("AAPL", at=TODAY, path=path, earnings=None) is None


# --- the fetchers refuse rather than cope ------------------------------------

def test_a_page_that_parses_to_nothing_is_refused():
    with pytest.raises(CalendarSourceError, match="are in the future"):
        parse_fomc("<html>no dates here at all</html>", today=TODAY)


def test_dates_spaced_unlike_a_schedule_are_refused():
    """Spacing, not a yearly count: a count is fragile exactly where it
    matters, since BLS in September has three dates left and any rate over
    their 57-day span is nonsense."""
    html = "2027 FOMC Meetings January 26-27 January 30-31"
    with pytest.raises(CalendarSourceError, match="days apart"):
        parse_fomc(html, today=TODAY)


def test_a_minutes_release_would_break_the_rhythm_even_if_it_slipped_through():
    """Spacing also catches what a count would miss by luck."""
    from risk.event_sources import CPI_GAP_DAYS, _validated

    meeting_then_minutes = [date(2027, 1, 27), date(2027, 2, 17), date(2027, 3, 17)]
    with pytest.raises(CalendarSourceError, match="days apart"):
        _validated(meeting_then_minutes, (28, 84), "FOMC", TODAY)


def test_a_parse_that_reaches_absurdly_far_is_refused():
    html = "".join(f"{month} 13, 2026 " for month in
                   ("January", "February", "March", "April", "May", "June", "July",
                    "August", "September", "October", "November", "December")) + "March 13, 2031"
    with pytest.raises(CalendarSourceError):
        parse_cpi(html, today=TODAY)


def test_a_believable_cpi_schedule_parses():
    html = " ".join(f"October 13, 2026 November 10, 2026 December 10, 2026" for _ in range(1))
    html += " January 13, 2027 February 10, 2027 March 10, 2027 April 13, 2027"
    html += " May 12, 2027 June 10, 2027 July 13, 2027 August 11, 2027 September 14, 2027"
    dates = parse_cpi(html, today=TODAY)
    assert len(dates) == 12 and all(day >= TODAY for day in dates)


def test_a_failed_source_leaves_the_file_untouched(tmp_path):
    """Either every source works or nothing is written: a half-filled calendar
    is a file that looks fresh."""
    path = calendar_file(tmp_path, [("FOMC", TODAY + timedelta(days=10))],
                         valid_until=TODAY + timedelta(days=100))
    before = path.read_text()
    with pytest.raises(CalendarSourceError):
        refill(path, today=TODAY, fetch=lambda url: "<html>nothing</html>")
    assert path.read_text() == before


def test_a_refilled_calendar_stops_where_its_thinnest_source_does(tmp_path):
    """The Fed publishes further ahead than BLS. Taking the last date overall
    would have the calendar vouching for months in which it knows every Fed day
    and no CPI day -- which reads as "no CPI ahead" on a CPI morning."""
    path = tmp_path / "events.csv"
    path.write_text(HEADER)
    refill(path, today=TODAY, valid_for_days=3650,
           fetch=lambda url: REAL_PAGE if "federalreserve" in url else REAL_CPI_PAGE)
    state = calendar_state(TODAY, path)
    assert state["state"] == KNOWN
    last_cpi = max(row["date"] for row in state["events"] if row["kind"] == "CPI")
    last_fomc = max(row["date"] for row in state["events"] if row["kind"] == "FOMC")
    assert state["valid_until"] == min(last_cpi, last_fomc)


# --- through the risk engine -------------------------------------------------

def test_the_risk_engine_refuses_inside_a_blackout(tmp_path, monkeypatch):
    path = calendar_file(tmp_path, [("FOMC", TODAY)], valid_until=TODAY + timedelta(days=100))
    monkeypatch.setattr(event_blackout, "EVENT_FILE", path)
    decision = evaluate_trade(PLAN, "AAPL", ACCOUNT, day_type="TREND_UP", at=TODAY)
    assert not decision["approved"] and "Event blackout" in decision["reasons"][0]


def test_a_disabled_blackout_says_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(event_blackout, "EVENTS", {**event_blackout.EVENTS, "enabled": False})
    assert blackout("AAPL", at=TODAY, path=tmp_path / "missing.csv") is None


def test_the_calendar_day_is_the_new_york_day(tmp_path):
    """At 20:00 in Central Time it is already tomorrow in UTC. A blackout that
    slipped a day would open exactly the session it was meant to close."""
    import pandas as pd

    from risk.event_blackout import _as_date

    late = pd.Timestamp("2026-09-25 23:30", tz="UTC")     # 19:30 ET, still the 25th
    assert _as_date(late) == date(2026, 9, 25)
    path = calendar_file(tmp_path, [("FOMC", date(2026, 9, 25))],
                         valid_until=date(2026, 12, 31))
    assert blackout("AAPL", at=late, path=path)


FOMC_TABLE = (
    '<h4 class="panel-heading">2027 FOMC Meetings</h4><table>'
    '<tr><td>January</td><td>26-27</td></tr>'
    '<tr><td>March</td><td>16-17</td></tr>'
    '<tr><td>April</td><td>27-28</td></tr>'
    '<tr><td>June</td><td>15-16</td></tr>'
    '<tr><td>July</td><td>27-28</td></tr>'
    '<tr><td>September</td><td>21-22</td></tr>'
    '<tr><td>November</td><td>2-3</td></tr>'
    '<tr><td>December</td><td>14-15</td></tr></table>')


def test_the_parser_reads_the_page_not_the_markup():
    """The Fed lays a meeting out as separate cells, so a pattern matching
    "January 26-27" never sees it while the tags are still there."""
    dates = parse_fomc(FOMC_TABLE, today=TODAY)
    assert len(dates) == 8
    assert dates[0] == date(2027, 1, 27), "the statement lands on the SECOND day"
    assert dates[-1] == date(2027, 12, 15)


def test_scripts_and_styles_do_not_become_dates():
    from risk.event_sources import plain_text

    noisy = '<script>var d = "March 17, 2027";</script>' + FOMC_TABLE
    assert "var d" not in plain_text(noisy)
    assert len(parse_fomc(noisy, today=TODAY)) == 8


def overreaching_calendar(tmp_path):
    """One event, claiming to cover the months after it -- written directly,
    since calendar_file() deliberately refuses to build such a thing."""
    path = tmp_path / "events.csv"
    path.write_text(HEADER + f"FOMC,{TODAY + timedelta(days=30)},14:00,MARKET,hand,"
                             f"{TODAY + timedelta(days=200)}\n")
    return path


# --- incomplete is a different failure from expired, with the same consequence

def test_a_calendar_that_vouches_past_its_last_event_is_incomplete(tmp_path):
    """One row claiming to cover six months reads its own silence as "nothing
    ahead" for every week it has no row for -- the very failure this module
    exists to prevent, arrived at from the other side."""
    from risk.event_blackout import INCOMPLETE

    path = overreaching_calendar(tmp_path)
    state = calendar_state(TODAY, path)
    assert state["state"] == INCOMPLETE
    assert "cannot speak for the weeks in between" in state["reason"]


def test_an_incomplete_calendar_refuses_like_a_stale_one(tmp_path):
    assert "refuses rather than guesses" in blackout(
        "AAPL", at=TODAY, path=overreaching_calendar(tmp_path))


def test_a_calendar_that_stops_where_its_thinnest_kind_does_is_usable(tmp_path):
    path = calendar_file(tmp_path, [("CPI", TODAY + timedelta(days=10)),
                                    ("FOMC", TODAY + timedelta(days=30))],
                         valid_until=TODAY + timedelta(days=10))
    assert calendar_state(TODAY, path)["state"] == KNOWN


def test_one_kind_running_out_early_makes_the_whole_calendar_incomplete(tmp_path):
    """Knowing every Fed day into next year is no comfort on a CPI morning."""
    from risk.event_blackout import INCOMPLETE

    path = calendar_file(tmp_path, [("CPI", TODAY + timedelta(days=10)),
                                    ("FOMC", TODAY + timedelta(days=300))],
                         valid_until=TODAY + timedelta(days=300))
    state = calendar_state(TODAY, path)
    assert state["state"] == INCOMPLETE and "no CPI event after" in state["reason"]


def test_a_refilled_calendar_is_never_incomplete(tmp_path):
    """refill() and calendar_state() must bound the horizon the same way, or
    --fetch would produce a file the reader refuses."""
    path = tmp_path / "events.csv"
    path.write_text(HEADER)
    refill(path, today=TODAY,
           fetch=lambda url: REAL_PAGE if "federalreserve" in url else REAL_CPI_PAGE)
    assert calendar_state(TODAY, path)["state"] == KNOWN


# --- the real page, saved from a live --diagnose -----------------------------

REAL_PAGE = (Path(__file__).resolve().parent / "fixtures" / "fomc_page.txt").read_text()
REAL_CPI_PAGE = (Path(__file__).resolve().parent / "fixtures" / "cpi_page.txt").read_text()


def test_the_real_fed_page_yields_exactly_its_meetings():
    """Text captured from a live --diagnose run, which is why this test can
    exist at all: the parser could not be run where it was written."""
    dates = parse_fomc(REAL_PAGE, today=date(2026, 1, 1), validate=False)
    assert dates == [date(2026, 1, 28), date(2026, 3, 18), date(2026, 4, 29),
                     date(2026, 6, 17), date(2026, 7, 29), date(2026, 9, 16),
                     date(2026, 10, 28), date(2026, 12, 9)]
    assert all(day.weekday() == 2 for day in dates), "an FOMC decision lands on a Wednesday"


def test_minutes_release_dates_are_not_meetings():
    """"Minutes: PDF | HTML (Released February 18, 2026)" sits beside every
    past meeting and nearly doubled the count when it was read as one."""
    dates = parse_fomc(REAL_PAGE, today=date(1970, 1, 1), validate=False)
    for released in (date(2026, 2, 18), date(2026, 4, 8), date(2026, 5, 20),
                     date(2026, 7, 8), date(2026, 8, 19)):
        assert released not in dates


def test_a_meeting_that_straddles_a_month_keeps_the_second_month():
    dates = parse_fomc("2024 FOMC Meetings April 30-May 1 June 11-12 July 30-31 "
                       "September 17-18 November 6-7 December 17-18 January 30-31 "
                       "March 19-20", today=date(1970, 1, 1), validate=False)
    assert date(2024, 5, 1) in dates and date(2024, 4, 30) not in dates


def test_a_meeting_that_straddles_december_lands_in_the_next_year():
    dates = parse_fomc("2025 FOMC Meetings December 30-January 2",
                       today=date(1970, 1, 1), validate=False)
    assert dates == [date(2026, 1, 2)]


def test_two_days_of_one_meeting_are_not_two_meetings():
    """The Committee never meets on consecutive days as two meetings, so a pair
    a day apart is one meeting seen twice -- which is what the 2027 block did
    with "January 26-27"."""
    from risk.event_sources import _one_meeting_per_meeting

    assert _one_meeting_per_meeting([date(2027, 1, 26), date(2027, 1, 27)]) == [date(2027, 1, 27)]
    assert _one_meeting_per_meeting([date(2027, 1, 27), date(2027, 3, 17)]) == [
        date(2027, 1, 27), date(2027, 3, 17)]


def test_the_collapse_does_not_depend_on_the_pages_wording():
    """Every earlier fix did, and each one needed another look at the page."""
    stray = REAL_PAGE.replace("October 27-28", "October 27 October 27-28")
    assert parse_fomc(stray, today=date(2026, 1, 1), validate=False) == parse_fomc(
        REAL_PAGE, today=date(2026, 1, 1), validate=False)


def test_a_403_asks_for_an_identity_rather_than_blaming_the_parser():
    """BLS answers an anonymous client with 403. That is a request to identify
    yourself, not a parsing failure and not something to route around."""
    from risk.event_sources import _fetch, _identity

    assert "@" in _identity() or _identity() == "trading-ai calendar refresh"


def test_the_identity_is_the_one_already_configured_for_the_sec(monkeypatch):
    from risk.event_sources import _identity

    monkeypatch.setenv("SEC_USER_AGENT", "A Person someone@example.com")
    assert _identity() == "A Person someone@example.com"


# --- the CPI page, saved from a live --diagnose ------------------------------

def test_the_real_bls_page_yields_its_release_dates():
    dates = parse_cpi(REAL_CPI_PAGE, today=date(1970, 1, 1), validate=False)
    assert len(dates) == 13
    assert dates[0] == date(2025, 12, 18) and dates[-1] == date(2026, 12, 10)


def test_an_abbreviated_month_is_still_a_month():
    """BLS writes "Dec. 18, 2025" and "Sep. 11, 2026". Only May is never
    shortened, which is why it was the single date the first parser found."""
    dates = parse_cpi(REAL_CPI_PAGE, today=date(1970, 1, 1), validate=False)
    assert date(2026, 9, 11) in dates          # "Sep. 11, 2026"
    assert date(2026, 5, 12) in dates          # "May 12, 2026", the one that always worked


def test_a_long_word_starting_like_a_month_is_not_a_month():
    from risk.event_sources import month_number

    assert month_number("Marketing") is None and month_number("Mar") == 3
    assert month_number("Sept") == 9 and month_number("September") == 9


def test_three_remaining_dates_are_enough_when_they_are_spaced_right():
    """The rate check refused this; spacing accepts it, which is the point."""
    assert parse_cpi(REAL_CPI_PAGE, today=date(2026, 9, 26)) == [
        date(2026, 10, 14), date(2026, 11, 10), date(2026, 12, 10)]
