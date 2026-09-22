"""US equity market calendar: trading days, open/close times, early closes.

Source of truth is Alpaca's calendar (cached to CSV with ``--refresh``).
Without the cache the NYSE rules below are used; they reproduce NYSE's
published 2025-2028 holidays and 13:00 early closes (see tests).

    python data/market_calendar.py            # show upcoming sessions
    python data/market_calendar.py --refresh  # download Alpaca calendar, diff vs rules
"""
import argparse
import logging
import os
import sys
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG, project_path

log = logging.getLogger("data.market_calendar")

CAL = CONFIG["calendar"]
EASTERN = ZoneInfo(CONFIG["session"]["timezone"])
REGULAR_OPEN = datetime.strptime(CONFIG["session"]["rth_start"], "%H:%M").time()
REGULAR_CLOSE = datetime.strptime(CONFIG["session"]["rth_end"], "%H:%M").time()
EARLY_CLOSE = datetime.strptime(CAL["early_close"], "%H:%M").time()


class Session(NamedTuple):
    day: date
    open: datetime   # timezone-aware, America/New_York
    close: datetime  # timezone-aware, America/New_York

    @property
    def is_early_close(self):
        return self.close.time() < REGULAR_CLOSE


# ---------------------------------------------------------------- NYSE rules

def _easter(year):
    """Gregorian Easter Sunday (Meeus/Jones/Butcher)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def _nth_weekday(year, month, weekday, n):
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def _last_weekday(year, month, weekday):
    last = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _observed(day):
    """Saturday holidays move to Friday, Sunday holidays to Monday."""
    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


def nyse_holidays(year):
    holidays = {
        _nth_weekday(year, 1, 0, 3),                  # Martin Luther King Jr. Day
        _nth_weekday(year, 2, 0, 3),                  # Washington's Birthday
        _easter(year) - timedelta(days=2),            # Good Friday
        _last_weekday(year, 5, 0),                    # Memorial Day
        _observed(date(year, 7, 4)),                  # Independence Day
        _nth_weekday(year, 9, 0, 1),                  # Labor Day
        _nth_weekday(year, 11, 3, 4),                 # Thanksgiving
        _observed(date(year, 12, 25)),                # Christmas
    }
    new_year = date(year, 1, 1)
    if new_year.weekday() != 5:                       # a Saturday New Year is not moved to Friday
        holidays.add(_observed(new_year))
    if year >= 2022:
        holidays.add(_observed(date(year, 6, 19)))    # Juneteenth
    holidays.update(
        day for day in (date.fromisoformat(text) for text in CAL["special_closures"]) if day.year == year
    )
    return holidays


def nyse_early_closes(year):
    early = {_nth_weekday(year, 11, 3, 4) + timedelta(days=1)}   # day after Thanksgiving
    july_3 = date(year, 7, 3)
    if july_3.weekday() <= 3:                                     # Mon-Thu before July 4
        early.add(july_3)
    christmas_eve = date(year, 12, 24)
    if christmas_eve.weekday() <= 3:                              # Mon-Thu before Christmas
        early.add(christmas_eve)
    return early - nyse_holidays(year)


def rule_sessions(first_year, last_year):
    sessions = []
    for year in range(first_year, last_year + 1):
        holidays, early = nyse_holidays(year), nyse_early_closes(year)
        for day in pd.bdate_range(date(year, 1, 1), date(year, 12, 31)).date:
            if day in holidays:
                continue
            close = EARLY_CLOSE if day in early else REGULAR_CLOSE
            sessions.append(Session(day, datetime.combine(day, REGULAR_OPEN, EASTERN), datetime.combine(day, close, EASTERN)))
    return sessions


# ------------------------------------------------------------------ calendar

class MarketCalendar:
    def __init__(self, sessions, source):
        self.source = source
        self._sessions = {session.day: session for session in sessions}
        self._days = sorted(self._sessions)

    @property
    def first_day(self):
        return self._days[0]

    @property
    def last_day(self):
        return self._days[-1]

    def session(self, day):
        return self._sessions.get(_as_date(day))

    def is_trading_day(self, day):
        return _as_date(day) in self._sessions

    def is_early_close(self, day):
        session = self.session(day)
        return bool(session and session.is_early_close)

    def trading_days(self, start, end):
        start, end = _as_date(start), _as_date(end)
        return [day for day in self._days if start <= day <= end]

    def next_trading_day(self, day):
        day = _as_date(day)
        return next((d for d in self._days if d > day), None)

    def previous_trading_day(self, day):
        day = _as_date(day)
        return next((d for d in reversed(self._days) if d < day), None)

    def is_open(self, moment):
        moment = pd.Timestamp(moment)
        if moment.tzinfo is None:
            raise ValueError("is_open needs a timezone-aware time")
        session = self.session(moment.tz_convert(EASTERN).date())
        return bool(session and session.open <= moment < session.close)

    def add_trading_minutes(self, start, minutes, end_at_session_close=False):
        """The moment `minutes` of regular trading time after `start`.

        Nights, weekends, holidays and early closes are skipped, so the result is
        always inside a session. Starting outside one, the clock starts at the
        next open. With end_at_session_close the result never passes the close
        of the session the clock started in -- an intraday horizon.
        """
        moment = pd.Timestamp(start)
        if moment.tzinfo is None:
            raise ValueError("add_trading_minutes needs a timezone-aware time")
        if minutes <= 0:
            raise ValueError("minutes must be positive")
        moment = moment.tz_convert(EASTERN)
        remaining = pd.Timedelta(minutes=minutes)
        first_close = None

        day = moment.date()
        while True:
            session = self.session(day)
            if session is None or moment >= session.close:
                day = self.next_trading_day(day)
                if day is None:
                    raise ValueError(f"the calendar ends before {minutes} trading minutes after {start}")
                moment = pd.Timestamp(self.session(day).open)
                continue
            if moment < session.open:
                moment = pd.Timestamp(session.open)
            if first_close is None:
                first_close = pd.Timestamp(session.close)
            available = pd.Timestamp(session.close) - moment
            if remaining <= available:
                moment = moment + remaining
                break
            remaining -= available
            if end_at_session_close:
                moment = pd.Timestamp(session.close)
                break
            moment = pd.Timestamp(session.close)

        if end_at_session_close:
            moment = min(moment, first_close)
        return moment.tz_convert("UTC")

    def to_frame(self):
        return pd.DataFrame(
            {"date": [s.day.isoformat() for s in self._sessions.values()],
             "open": [s.open.strftime("%H:%M") for s in self._sessions.values()],
             "close": [s.close.strftime("%H:%M") for s in self._sessions.values()]}
        ).sort_values("date")

    @classmethod
    def from_frame(cls, frame, source):
        sessions = []
        for row in frame.itertuples(index=False):
            day = date.fromisoformat(str(row.date))
            open_ = datetime.combine(day, datetime.strptime(str(row.open), "%H:%M").time(), EASTERN)
            close = datetime.combine(day, datetime.strptime(str(row.close), "%H:%M").time(), EASTERN)
            sessions.append(Session(day, open_, close))
        return cls(sessions, source)

    def merged_with(self, fallback):
        """Use this calendar where it has data, the fallback outside its range."""
        outside = [s for d, s in fallback._sessions.items() if d < self.first_day or d > self.last_day]
        return MarketCalendar(list(self._sessions.values()) + outside, f"{self.source}+{fallback.source}")


def _as_date(value):
    if isinstance(value, datetime):
        return pd.Timestamp(value).tz_convert(EASTERN).date() if value.tzinfo else value.date()
    if isinstance(value, pd.Timestamp):
        return value.tz_convert(EASTERN).date() if value.tzinfo else value.date()
    if isinstance(value, str):
        return date.fromisoformat(value)
    return value


def rules_calendar():
    return MarketCalendar(rule_sessions(CAL["rules_first_year"], CAL["rules_last_year"]), "nyse-rules")


@lru_cache(maxsize=1)
def get_calendar():
    """Cached Alpaca calendar merged with rules; rules alone if no cache exists."""
    rules = rules_calendar()
    cache = project_path(CAL["cache_file"])
    if cache.exists():
        calendar = MarketCalendar.from_frame(pd.read_csv(cache, dtype=str), "alpaca-cache").merged_with(rules)
        log.debug("Market calendar: %s (%s to %s)", cache, calendar.first_day, calendar.last_day)
        return calendar
    log.debug("Market calendar: NYSE rules (no Alpaca cache at %s)", cache)
    return rules


def fetch_alpaca_calendar(start=date(1970, 1, 1), end=date(2029, 12, 31)):
    from alpaca.trading.client import TradingClient
    from alpaca.trading.requests import GetCalendarRequest
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
    client = TradingClient(os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_SECRET_KEY"), paper=True)
    days = client.get_calendar(GetCalendarRequest(start=start, end=end))
    frame = pd.DataFrame(
        {"date": [d.date.isoformat() for d in days],
         "open": [d.open.strftime("%H:%M") for d in days],
         "close": [d.close.strftime("%H:%M") for d in days]}
    )
    return MarketCalendar.from_frame(frame, "alpaca")


def compare(reference, candidate, start, end):
    """Days where two calendars disagree on trading status or hours."""
    differences = []
    for day in pd.bdate_range(start, end).date:
        a, b = reference.session(day), candidate.session(day)
        a_hours = (a.open.time(), a.close.time()) if a else None
        b_hours = (b.open.time(), b.close.time()) if b else None
        if a_hours != b_hours:
            differences.append((day, a_hours, b_hours))
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--refresh", action="store_true", help="download Alpaca calendar to the cache and compare with rules")
    parser.add_argument("--days", type=int, default=15, help="upcoming sessions to show")
    args = parser.parse_args()

    if args.refresh:
        alpaca = fetch_alpaca_calendar()
        cache = project_path(CAL["cache_file"])
        cache.parent.mkdir(parents=True, exist_ok=True)
        alpaca.to_frame().to_csv(cache, index=False)
        log.info(f"Saved {len(alpaca.to_frame())} Alpaca sessions ({alpaca.first_day} to {alpaca.last_day}) to {cache}")
        start = date(max(CAL["rules_first_year"], alpaca.first_day.year), 1, 1)
        differences = compare(alpaca, rules_calendar(), start, alpaca.last_day)
        log.info(f"Rules vs Alpaca {start} to {alpaca.last_day}: {len(differences)} differing days")
        for day, alpaca_hours, rule_hours in differences:
            log.warning(f"{day}: alpaca={alpaca_hours} rules={rule_hours}")
        get_calendar.cache_clear()

    calendar = get_calendar()
    today = datetime.now(EASTERN).date()
    log.info(f"Calendar source: {calendar.source}")
    day = today if calendar.is_trading_day(today) else calendar.next_trading_day(today)
    for _ in range(args.days):
        session = calendar.session(day)
        note = "  EARLY CLOSE" if session.is_early_close else ""
        log.info(f"{day:%a %Y-%m-%d}  {session.open:%H:%M}-{session.close:%H:%M} ET{note}")
        day = calendar.next_trading_day(day)


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "market_calendar")
