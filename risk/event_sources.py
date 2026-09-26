"""Refilling the event calendar from the schedules the issuers publish.

    python risk/event_blackout.py --fetch

Both sources are official and free: the Federal Reserve publishes its FOMC
calendar more than a year ahead, and BLS publishes the CPI release schedule a
year ahead. Neither offers a clean API, so both are parsed out of HTML -- which
is exactly why **nothing is written unless it passes validation**. A parser
that quietly returns three meetings a year, or dates in the past, would fill
the calendar with something worse than emptiness: a file that looks fresh.

These parsers cannot be tested where they were written -- that sandbox has no
network -- so the validation below is the part that has to be right. It is
written to refuse rather than to cope.
"""
import csv
import logging
import re
import sys
from datetime import date, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

log = logging.getLogger("risk.event_sources")

FOMC_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
CPI_URL = "https://www.bls.gov/schedule/news_release/cpi.htm"
MONTH_NAMES = ("january", "february", "march", "april", "may", "june", "july",
               "august", "september", "october", "november", "december")
MONTHS = {name: number for number, name in enumerate(MONTH_NAMES, start=1)}
# BLS writes "Dec. 18, 2025" and "Sep. 11, 2026"; only May is never shortened,
# which is why it was the single date the first parser found. Every month's
# first three letters are unique, so a prefix is enough -- but only for a SHORT
# word, or "Marketing 15, 2026" would become March.
MONTH_ABBREVIATIONS = {name[:3]: number for number, name in enumerate(MONTH_NAMES, start=1)}
LONGEST_ABBREVIATION = 4        # "Sept"
# How far apart two consecutive entries of a real schedule sit, in days. This
# replaced a "so many a year" rate, which is fragile exactly where it matters:
# BLS publishes about a year ahead, so late in the year only three future dates
# remain and any rate computed over their 57-day span is nonsense. Spacing is a
# property of the schedule itself and does not care how much of it is left.
FOMC_GAP_DAYS = (28, 84)        # six to eight weeks, and longer across a year end
CPI_GAP_DAYS = (25, 40)         # one a month, moved by holidays
MIN_FUTURE_DATES = 2            # one date has no spacing to check


class CalendarSourceError(RuntimeError):
    """The page was fetched but what came back could not be trusted."""


def _identity():
    """Who is asking. US statistics agencies want a contactable name, not a bot.

    SEC_USER_AGENT already holds exactly that -- a name and an email the
    operator set for this purpose -- so the same identity is used here rather
    than inventing a second one or, worse, pretending to be a browser. BLS
    answers an anonymous client with 403, which is a request to identify
    yourself, not an obstacle to route around.
    """
    import os

    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
    return os.getenv("SEC_USER_AGENT", "").strip() or "trading-ai calendar refresh"


def _fetch(url):
    import requests

    response = requests.get(url, timeout=30, headers={
        "User-Agent": _identity(),
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9"})
    if response.status_code == 403:
        raise CalendarSourceError(
            f"{url} refused the request (403). These agencies want a contactable "
            f"identity: set SEC_USER_AGENT in .env to a name and email, as the SEC "
            f"fetcher already requires.")
    response.raise_for_status()
    return response.text


def plain_text(html):
    """Tags out, whitespace collapsed.

    The Fed lays a meeting out as separate cells -- <td>January</td><td>27-28
    </td> -- so a pattern matching "January 27-28" never sees it while the tags
    are still there. Stripping first is not cosmetic; it is the difference
    between reading the page and reading the markup.
    """
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&nbsp;", " ").replace("&#8211;", "-").replace("&ndash;", "-")
    return re.sub(r"\s+", " ", text)


def month_number(word):
    """A month from its name or its abbreviation, or None."""
    word = word.strip().strip(".").lower()
    if word in MONTHS:
        return MONTHS[word]
    if len(word) <= LONGEST_ABBREVIATION:
        return MONTH_ABBREVIATIONS.get(word[:3])
    return None


def parse_fomc(html, today=None, validate=True):
    """Meeting dates from the Fed's calendar page: the DECISION day.

    Three things about that page, all learned from its actual text rather than
    guessed at:

    * A meeting runs two days and the statement lands on the second, so
      "January 27-28" is a 28 January event. Taking the first day would black
      out the wrong session and leave the loud one open.
    * Beside every past meeting sits "Minutes: PDF | HTML (Released February
      18, 2026)". Those parentheses are stripped first -- read as meetings they
      nearly doubled the count, and a minutes release is not a Fed day.
    * A meeting can straddle a month ("April 30-May 1"), so the range may carry
      its own second month.

    Only two-day ranges are read. An unscheduled one-day meeting is missed, and
    that is the right way round: those are announced days ahead, not scheduled
    a year out, and inventing a pattern loose enough to catch them is what let
    the minutes dates in.
    """
    today = today or date.today()
    text = plain_text(html)
    # "(Released February 18, 2026)" and anything else parenthesised.
    text = re.sub(r"\([^)]*\)", " ", text)
    found = set()
    for year_block in re.finditer(
            r"(20\d\d)\s*FOMC\s*Meetings(.*?)(?=20\d\d\s*FOMC\s*Meetings|$)",
            text, re.IGNORECASE | re.DOTALL):
        year = int(year_block.group(1))
        for match in re.finditer(
                r"\b([A-Z][a-z]{2,8})\s+(\d{1,2})\s*[-\u2013]\s*(?:([A-Z][a-z]{2,8})\s+)?(\d{1,2})\b",
                year_block.group(2)):
            first_month = month_number(match.group(1))
            last_month = month_number(match.group(3) or match.group(1))
            if not first_month or not last_month:
                continue
            day = int(match.group(4))
            # A meeting that straddles December lands in the next year.
            meeting_year = year + 1 if last_month < first_month else year
            try:
                found.add(date(meeting_year, last_month, day))
            except ValueError:
                continue
    return _validated(_one_meeting_per_meeting(sorted(found)), FOMC_GAP_DAYS, "FOMC",
                      today, validate)


def _one_meeting_per_meeting(dates):
    """Collapse consecutive days into the later one.

    The Committee never meets on two consecutive days as two meetings, so a
    pair a day apart is one meeting seen twice -- its first day picked up from
    somewhere else on the page, as happened with "January 26-27" in the 2027
    block. The decision, and therefore the day that moves the market, is the
    second one.

    This does not depend on the page's wording, which is the point: every fix
    before it did, and each one needed another look at the page.
    """
    kept = []
    for day in dates:
        if kept and (day - kept[-1]).days == 1:
            kept[-1] = day
        else:
            kept.append(day)
    return kept


def parse_cpi(html, today=None, validate=True):
    """CPI release dates from the BLS schedule page."""
    today = today or date.today()
    found = set()
    for match in re.finditer(r"\b([A-Z][a-z]{2,8})\.?\s+(\d{1,2}),\s*(20\d\d)", plain_text(html)):
        month = month_number(match.group(1))
        if month:
            try:
                found.add(date(int(match.group(3)), month, int(match.group(2))))
            except ValueError:
                continue
    return _validated(sorted(found), CPI_GAP_DAYS, "CPI", today, validate)


def _validated(dates, gap_days, kind, today, validate=True):
    """Refuse anything that is not shaped like the schedule it claims to be.

    The test is the SPACING of consecutive dates, not how many there are in a
    year. Spacing belongs to the schedule; a count belongs to how much of the
    page happens to be left, and BLS in September has three dates to go.

    Spacing also catches the failures a count would miss by luck: a minutes
    release three weeks after a meeting, or the same meeting read twice a day
    apart, both break the rhythm whatever the total.

    `validate=False` returns the raw candidates instead, which is what
    --diagnose needs: the point there is to see what a *failing* parse picked
    up, and a validator that swallows them hides the evidence.
    """
    ahead = [day for day in dates if day >= today]
    if not validate:
        return ahead
    if len(ahead) < MIN_FUTURE_DATES:
        raise CalendarSourceError(
            f"{kind}: the page parsed to {len(dates)} dates and only {len(ahead)} are in the "
            f"future. Use --add rather than trusting this.")
    low, high = gap_days
    gaps = [(ahead[index + 1] - ahead[index]).days for index in range(len(ahead) - 1)]
    wrong = [gap for gap in gaps if not low <= gap <= high]
    if wrong:
        raise CalendarSourceError(
            f"{kind}: consecutive dates {wrong[:5]} days apart, which is not {low}-{high}. "
            f"Parsed {len(ahead)} future dates {ahead[0]}..{ahead[-1]}. The page layout has "
            f"probably changed; run --diagnose {kind.lower()} and look before trusting this.")
    if max(ahead) - today > timedelta(days=800):
        raise CalendarSourceError(f"{kind}: parsed a date more than two years out; that is not a "
                                  f"published schedule, it is a parsing accident.")
    return ahead


def refill(path, today=None, fetch=_fetch, valid_for_days=None):
    """Rewrite the calendar. Either every source works, or the file is untouched."""
    from core.config import CONFIG

    today = today or date.today()
    valid_for_days = valid_for_days or CONFIG["events"]["valid_for_days"]
    collected = []
    for kind, url, parser in (("FOMC", FOMC_URL, parse_fomc), ("CPI", CPI_URL, parse_cpi)):
        dates = parser(fetch(url), today)
        log.info(f"{kind}: {len(dates)} future dates, {min(dates)} to {max(dates)}")
        collected += [(kind, day, url) for day in dates]

    # One horizon, bounded by the EARLIEST kind to run out. The Fed publishes
    # more than a year ahead and BLS about a year, so taking the last date
    # overall would have the calendar vouching for months in which it knows
    # every Fed day and no CPI day -- which reads as "no CPI ahead" on the
    # morning of a CPI release. A calendar may only speak for a period it knows
    # every kind of event in.
    last_of_each = {}
    for kind, day, _ in collected:
        last_of_each[kind] = max(day, last_of_each.get(kind, day))
    horizon = min(today + timedelta(days=valid_for_days), min(last_of_each.values()))
    log.info("each source reaches: "
             + ", ".join(f"{kind} {day}" for kind, day in sorted(last_of_each.items())))
    header = Path(path).read_text().split("kind,date")[0] if Path(path).exists() else ""
    with Path(path).open("w", newline="") as handle:
        handle.write(header)
        writer = csv.writer(handle)
        writer.writerow(["kind", "date", "time_et", "scope", "source", "valid_until"])
        for kind, day, url in sorted(collected, key=lambda row: (row[1], row[0])):
            writer.writerow([kind, day, "14:00" if kind == "FOMC" else "08:30",
                             "MARKET", url, horizon])
    log.info(f"calendar rewritten: {len(collected)} events, valid until {horizon}")
    return collected


def diagnose(url, fetch=_fetch, around="FOMC Meetings", width=1200, parser=None):
    """Print what the parser sees AND what it picked out of it.

    A parser that cannot be run where it was written is fixed by looking at the
    page, not by guessing at it twice. Both halves matter: the text says what
    the page is, and the candidates say where the pattern went wrong.

    Every year heading is shown, not just the first. The first version printed
    one window and missed the section the surplus date was actually in, which
    turned one round trip into two.
    """
    text = plain_text(fetch(url))
    headings = list(re.finditer(r"20\d\d\s*FOMC\s*Meetings", text, re.IGNORECASE))
    if headings:
        for heading in headings[:4]:
            log.info(f"--- {heading.group(0)} " + "-" * 46)
            log.info(text[heading.start(): heading.start() + width])
    else:
        spot = max(0, text.find(around))
        log.info("--- what the parser reads " + "-" * 44)
        log.info(text[spot: spot + width])
        # Show how the page actually writes a date. Guessing the format from a
        # blank result is what cost three round trips on the other page.
        log.info("--- every shape a date takes here " + "-" * 36)
        seen = set()
        for match in re.finditer(r"\S*\b20\d\d\b\S*", text):
            window = text[max(0, match.start() - 40): match.end() + 10].strip()
            shape = re.sub(r"\d", "#", window)
            if shape not in seen:
                seen.add(shape)
                log.info(f"    {window}")
            if len(seen) >= 12:
                break
    if parser is not None:
        log.info("--- what it picked out (validation skipped) " + "-" * 26)
        for day in parser(text, today=date.today(), validate=False):
            log.info(f"    {day}  {day:%A}")
    return text
