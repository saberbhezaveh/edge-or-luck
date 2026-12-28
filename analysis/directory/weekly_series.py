"""The weekly series run by `weekly.py`: one `Spec` each, and nothing else. To add one: write its
pre-registration, add a Spec here, run its data workflow, then its backtest once."""
import csv
import urllib.request
from datetime import date, timedelta

from . import oil_data as O
from .weekly import CREDIT, Spec


class Refused(O.Refused):
    pass


def eia_fetch(url: str):
    def fetch(opener=urllib.request.urlopen) -> list:
        req = urllib.request.Request(url, headers={"User-Agent": O.USER_AGENT, "Accept": "*/*"})
        with opener(req, timeout=120) as reply:
            return O.parse_book(reply.read())
    return fetch


def eia_check(week: str, level: int, tolerance: int, prev_week: str, change: int, change_tolerance: int, unit: str):
    """Compare the file with the figures EIA printed for one week: the level and the change from the week before."""
    def check(weeks: list) -> str:
        d = dict(weeks)
        got, prev = d.get(week), d.get(prev_week)
        if got is None or prev is None:
            raise Refused("the check weeks are not in the file")
        if abs(got - level) > tolerance or abs((got - prev) - change) > change_tolerance:
            raise Refused("the check failed: {} {} (EIA said about {}), change {:+d} (EIA said about {:+d})".format(
                week, got, level, got - prev, change))
        return "{}: {} {} (EIA said about {}), change {:+d} (EIA said about {:+d})".format(
            week, got, unit, level, got - prev, change)
    return check


DIESEL_URL = "https://www.eia.gov/dnav/pet/hist_xls/WDISTUS1w.xls"

DIESEL = Spec(
    key="diesel", name="Diesel stocks",
    noun="US distillate fuel oil stocks", short_noun="US distillate stocks",
    unit_note="diesel and heating oil; barrels, not a price",
    calendar="the heating season, the harvest, refinery maintenance", market="the diesel market",
    hub_text="Will US distillate fuel oil stocks (diesel and heating oil) be higher than the week before? Barrels, not a price; every week, from EIA.",
    fetch=eia_fetch(DIESEL_URL),
    check=eia_check("2026-12-18", 115000, 300, "2026-12-11", 1700, 100, "thousand barrels"),
    weekday=4, unit_long="million barrels", unit_short="M bbl", scale=1000.0, credit=CREDIT,
    burn_in=range(1983, 2000), train=range(2000, 2015), test=range(2015, 2026), first_evidence_year=1983,
    seed=20270101, cron_utc="30 15")



# ----------------------------------------------------------------------------- continued jobless claims (DOL)

DOL_URL = "https://oui.doleta.gov/unemploy/csv/ar539.csv"
DOL_CREDIT = "Data: U.S. Department of Labor, Employment and Training Administration."
JURISDICTIONS = 53                        # 50 states, DC, Puerto Rico, Virgin Islands
DOL_USER_AGENT = "QOIROT research (https://github.com/saberbhezaveh/edge-or-luck)"


def parse_continued(lines) -> list:
    """Weekly continued weeks claimed (c8, not seasonally adjusted), summed over the 53 jurisdictions, for the
    weeks in which all 53 are present. They are keyed by the week they REFLECT (the report week minus 7 days),
    which is the week DOL calls the week of insured unemployment."""
    reader = csv.DictReader(lines)
    if not reader.fieldnames or not {"st", "rptdate", "c8"} <= set(reader.fieldnames):
        raise Refused("the file does not have the columns st, rptdate, c8")
    seen, total = {}, {}
    for row in reader:
        try:
            value = int(row["c8"])
        except (TypeError, ValueError):
            continue
        week = row["rptdate"]
        seen.setdefault(week, set()).add(row["st"])
        total[week] = total.get(week, 0) + value
    out = []
    for w in sorted(total):
        if len(seen[w]) == JURISDICTIONS:
            out.append([(date.fromisoformat(w) - timedelta(days=7)).isoformat(), total[w]])
    return out


def dol_continued_fetch(opener=urllib.request.urlopen) -> list:
    req = urllib.request.Request(DOL_URL, headers={"User-Agent": DOL_USER_AGENT, "Accept": "text/csv,*/*"})
    with opener(req, timeout=120) as reply:
        text = reply.read().decode("utf-8-sig")
    return parse_continued(text.splitlines())


def level_check(checks: tuple, tolerance: float):
    """checks: ((week, figure DOL printed), ...). The file holds revised figures, so a small difference is expected."""
    def check(weeks: list) -> str:
        d = dict(weeks)
        lines = []
        for week, printed in checks:
            got = d.get(week)
            if got is None:
                raise Refused("the check week {} is not in the file".format(week))
            if abs(got / printed - 1) > tolerance:
                raise Refused("the check failed: {} is {} in the file, DOL printed {} ({:+.2%})".format(
                    week, got, printed, got / printed - 1))
            lines.append("{}: {} (DOL printed {}, difference {:+.2%})".format(week, got, printed, got / printed - 1))
        return "; ".join(lines)
    return check


CONTINUED = Spec(
    key="continued", name="Continued jobless claims",
    noun="US continued jobless claims", short_noun="US continued claims",
    unit_note="people still claiming benefits, state programs, a count not a price",
    calendar="the winter layoffs, the school year, the holidays", market="the labour market",
    hub_text="Will US continued jobless claims (people still claiming benefits) be higher than the week before? Every week, from the Department of Labor.",
    fetch=dol_continued_fetch,
    check=level_check((("2026-12-05", 1658055),), 0.02),
    weekday=5, unit_long="thousand", unit_short="k", scale=1000.0, credit=DOL_CREDIT,
    figure_word="Claims", excluded_years=(2020, 2021),
    burn_in=range(1987, 2000), train=range(2000, 2015), test=range(2015, 2026), first_evidence_year=1987,
    chart_version="2", seed=20270102)

SERIES = {s.key: s for s in (DIESEL, CONTINUED)}
