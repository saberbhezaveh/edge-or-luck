"""The weekly series run by `weekly.py`: one `Spec` each, and nothing else. To add one: write its
pre-registration, add a Spec here, run its data workflow, then its backtest once."""
import urllib.request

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

SERIES = {s.key: s for s in (DIESEL,)}
