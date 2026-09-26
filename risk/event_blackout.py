"""Days when the market stops being about the chart.

    python risk/event_blackout.py                 what the calendar knows
    python risk/event_blackout.py --fetch         refill it from the Fed and BLS
    python risk/event_blackout.py --add CPI 2026-10-13 --valid-until 2027-03-31

Two kinds of event, and they are not variations of one thing.

**An earnings report belongs to one symbol.** It moves that name and nothing
else, so it blacks out that name.

**FOMC and CPI belong to the whole book.** At 14:00 on a Fed day every position
is the same trade, including the ones the correlation matrix calls unrelated --
because that matrix was measured over sixty-three *ordinary* days, and an
ordinary day is precisely what a Fed day is not. So they black out everything.

Where the dates come from, and how sure we are:

    KNOWN      the Fed's and BLS's own published schedules. Exact.
    ESTIMATED  a company's own SEC filing cadence -- the dates it has actually
               reported on for years. There is no free, reliable calendar of
               FUTURE earnings dates, but there is a free and reliable record
               of past ones, and a company reports on a rhythm. The window is
               deliberately wider than a known event's: that width is the price
               of not knowing, paid in caution rather than hidden.
    UNKNOWN    no information at all.

**And the rule that makes this a safeguard rather than decoration: a calendar
expires.** The sector map can be six months old and still be roughly true. A
calendar six months old is dangerous, because its silence reads as "nothing
ahead" when it means "nobody has looked". Past `valid_until` this module
reports STALE, and stale is treated like stale data -- entries refused until
someone refills it -- never like an empty calendar. A guard that switches
itself off quietly as time passes is the worst kind of guard: you find out on
the day you needed it.
"""
import argparse
import csv
import logging
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG                      # noqa: E402
from core.timestamps import now                    # noqa: E402
from data.market_calendar import EASTERN            # noqa: E402

log = logging.getLogger("risk.event_blackout")

EVENTS = CONFIG["events"]
EVENT_FILE = PROJECT_ROOT / "data" / "events.csv"
KINDS = ("FOMC", "CPI", "OTHER")
KNOWN, ESTIMATED, UNKNOWN = "KNOWN", "ESTIMATED", "UNKNOWN"
STALE, INCOMPLETE = "STALE", "INCOMPLETE"
UNUSABLE = (STALE, INCOMPLETE)


class CalendarStale(RuntimeError):
    """The calendar has expired, which is not the same as being empty."""


def _as_date(value):
    """A calendar day, read in New York.

    A date is not an instant, so it does not go through `moment`, which exists
    to refuse naive *timestamps*. And the day that matters is the Eastern one:
    at 20:00 in Central Time it is already tomorrow in UTC, and a blackout
    slipped a day would open exactly the session it was meant to close.
    """
    import pandas as pd

    if isinstance(value, datetime):
        stamp = pd.Timestamp(value)
    elif isinstance(value, date):
        return value
    elif isinstance(value, str):
        return date.fromisoformat(value.strip())
    else:
        stamp = pd.Timestamp(value)
    return (stamp.tz_convert(EASTERN) if stamp.tzinfo is not None else stamp).date()


def load(path=None):
    """Rows and the earliest `valid_until` among them.

    The EARLIEST, not the latest: a calendar is only as current as its most
    out-of-date part, and taking the latest would let one far-future row
    vouch for a whole file nobody has touched in a year.
    """
    path = Path(path) if path else EVENT_FILE
    rows, horizon = [], None
    if path.exists():
        with path.open() as handle:
            lines = [line for line in handle if not line.lstrip().startswith("#")]
        for row in csv.DictReader(lines):
            if row["kind"] not in KINDS:
                raise ValueError(f"unknown event kind {row['kind']!r}, expected one of {KINDS}")
            row["date"] = _as_date(row["date"])
            row["valid_until"] = _as_date(row["valid_until"])
            rows.append(row)
            horizon = row["valid_until"] if horizon is None else min(horizon, row["valid_until"])
    return rows, horizon


def calendar_state(at=None, path=None):
    """Whether the market-wide calendar can be trusted right now."""
    today = _as_date(at or now())
    rows, horizon = load(path)
    if horizon is None:
        return {"state": STALE, "reason": "the market-event calendar is empty and has never "
                                          "been filled in", "valid_until": None, "events": []}
    if horizon < today:
        return {"state": STALE, "valid_until": horizon, "events": rows,
                "reason": f"the market-event calendar ran out on {horizon}"}
    # Expired and incomplete are different failures with the same consequence.
    # A calendar holding one date but claiming to cover six months reads its own
    # silence as "nothing ahead" for every week it has no row for -- which is
    # the exact thing this module exists to prevent, arrived at from the other
    # side. A calendar may only vouch as far as its last event.
    # Per KIND, not overall. A file that knows every Fed day into 2027 and no
    # CPI day past 2026 must not vouch for January 2027: on a CPI morning its
    # silence would read as "nothing ahead".
    last_of_each = {}
    for row in rows:
        last_of_each[row["kind"]] = max(row["date"], last_of_each.get(row["kind"], row["date"]))
    last = min(last_of_each.values())
    if horizon > last:
        thin = [kind for kind, day in last_of_each.items() if day == last]
        return {"state": INCOMPLETE, "valid_until": horizon, "events": rows, "last_event": last,
                "reason": f"the calendar claims to cover until {horizon} but it knows no "
                          f"{'/'.join(sorted(thin))} event after {last}; it cannot speak for the "
                          f"weeks in between"}
    return {"state": KNOWN, "valid_until": horizon, "events": rows, "last_event": last,
            "reason": None}


def market_events_near(at=None, path=None, days=None):
    """Market-wide events inside the blackout window around `at`."""
    today = _as_date(at or now())
    window = int(EVENTS["market_days_before"] if days is None else days)
    rows, _ = load(path)
    return [row for row in rows
            if 0 <= (row["date"] - today).days <= window
            or (row["date"] == today)]


def filing_dates(symbol, forms=("10-Q", "10-K"), submissions=None):
    """The dates this company has actually reported on, newest first.

    From SEC's submissions feed -- free, official, and already the source this
    project trusts for fundamentals. It records the PAST, which is exactly what
    a rhythm is made of.
    """
    if submissions is None:
        from analysis.fundamental import _get_json, get_cik

        submissions = _get_json(
            f"https://data.sec.gov/submissions/CIK{get_cik(symbol):010d}.json")
    recent = submissions.get("filings", {}).get("recent", {})
    pairs = zip(recent.get("form", []), recent.get("filingDate", []))
    return sorted({_as_date(filed) for form, filed in pairs if form in forms}, reverse=True)


def estimate_next_earnings(symbol, submissions=None, at=None, dates=None):
    """When this company is likely to report next, and how sure that is.

    Returns None when there is not enough history to see a rhythm. An estimate
    from two filings is not a rhythm, it is a coincidence.
    """
    today = _as_date(at or now())
    dates = dates if dates is not None else filing_dates(symbol, submissions=submissions)
    needed = int(EVENTS["min_filings_for_a_rhythm"])
    if len(dates) < needed:
        return None
    gaps = [(dates[index] - dates[index + 1]).days for index in range(min(len(dates) - 1, 8))]
    gaps = [gap for gap in gaps if 0 < gap < 200]
    if len(gaps) < needed - 1:
        return None
    typical = sorted(gaps)[len(gaps) // 2]
    spread = max(abs(gap - typical) for gap in gaps)
    expected = dates[0] + timedelta(days=typical)
    while expected < today:                     # a report may already have landed
        expected += timedelta(days=typical)
    return {"symbol": symbol.upper(), "date": expected, "confidence": ESTIMATED,
            "uncertainty_days": int(spread), "last_report": dates[0], "typical_gap_days": typical}


def blackout(symbol, at=None, path=None, earnings=None, calendar=None):
    """Why no new position may be opened right now, or None.

    `earnings` is the estimate for this symbol, if one was made; passing None
    means nobody looked, which is reported rather than treated as "no earnings".
    """
    if not EVENTS["enabled"]:
        return None
    today = _as_date(at or now())
    calendar = calendar or calendar_state(today, path)
    if calendar["state"] in UNUSABLE:
        return (f"{calendar['reason']}. A calendar like this cannot tell an empty week "
                f"from an unread one, so it refuses rather than guesses. "
                f"Refill it: python risk/event_blackout.py --fetch")

    for row in market_events_near(today, path):
        days = (row["date"] - today).days
        return (f"{row['kind']} on {row['date']}"
                + (" today" if days == 0 else f", {days} day(s) away")
                + ": every position becomes the same trade for an hour, including the ones "
                  "the correlation matrix calls unrelated.")

    if earnings:
        window = int(EVENTS["earnings_days_before"]) + int(earnings.get("uncertainty_days", 0))
        days = (earnings["date"] - today).days
        if -int(EVENTS["earnings_days_after"]) <= days <= window:
            return (f"{symbol.upper()} is expected to report around {earnings['date']} "
                    f"(estimated from its own filing rhythm, +/-{earnings['uncertainty_days']} "
                    f"days): holding a chart setup through a report is a coin flip with a story.")
    return None


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="The event calendar and what it blacks out.")
    parser.add_argument("--fetch", action="store_true", help="refill from the Fed and BLS")
    parser.add_argument("--diagnose", choices=("fomc", "cpi"), default=None,
                        help="print what the parser sees on that page, to fix a failed --fetch")
    parser.add_argument("--add", nargs=2, metavar=("KIND", "DATE"), default=None)
    parser.add_argument("--valid-until", default=None)
    parser.add_argument("--symbol", default=None, help="also estimate this symbol's next report")
    arguments = parser.parse_args()
    setup_logging()

    if arguments.add:
        kind, when = arguments.add[0].upper(), _as_date(arguments.add[1])
        if not arguments.valid_until:
            raise SystemExit("--add needs --valid-until: a row without a horizon cannot expire, "
                             "and a calendar that cannot expire is the failure this guards against")
        if _as_date(arguments.valid_until) > when:
            raise SystemExit(
                f"--valid-until {arguments.valid_until} is past the event being added ({when}). "
                f"A calendar may not vouch for weeks it has no rows for. Add every event in the "
                f"period, or set --valid-until to {when}.")
        append_event(kind, when, _as_date(arguments.valid_until), source="hand")
        log.info(f"Added {kind} on {when}, calendar valid until {arguments.valid_until}")
        return
    if arguments.diagnose:
        from risk.event_sources import CPI_URL, FOMC_URL, diagnose, parse_cpi, parse_fomc

        fomc = arguments.diagnose == "fomc"
        diagnose(FOMC_URL if fomc else CPI_URL,
                 around="FOMC Meetings" if fomc else "Release Date",
                 parser=parse_fomc if fomc else parse_cpi)
        return
    if arguments.fetch:
        from risk.event_sources import refill

        refill(EVENT_FILE)

    state = calendar_state()
    log.info("=" * 70)
    log.info(f"EVENT CALENDAR | {state['state']}")
    log.info("=" * 70)
    log.info(f"Valid until       : {state['valid_until'] or 'never filled in'}")
    log.info(f"Events on file    : {len(state['events'])}")
    for row in sorted(state["events"], key=lambda r: r["date"])[:10]:
        log.info(f"  {row['date']}  {row['kind']:6} {row['source']}")
    if arguments.symbol:
        estimate = estimate_next_earnings(arguments.symbol)
        log.info(f"{arguments.symbol.upper():18}: "
                 + (f"next report ~{estimate['date']} +/-{estimate['uncertainty_days']}d "
                    f"(last {estimate['last_report']}, every {estimate['typical_gap_days']}d)"
                    if estimate else "not enough filing history to see a rhythm"))
    refusal = blackout(arguments.symbol or CONFIG["general"]["default_symbol"])
    log.info(f"New entries       : {'REFUSED -- ' + refusal if refusal else 'allowed'}")


def append_event(kind, when, valid_until, source="hand", path=None):
    path = Path(path) if path else EVENT_FILE
    with path.open("a", newline="") as handle:
        csv.writer(handle).writerow([kind, when, "", "MARKET", source, valid_until])


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "event_blackout")
