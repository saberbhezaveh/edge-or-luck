"""What the rest of the world is doing while stocks do what they do.

    python analysis/intermarket.py

Four things move underneath every equity decision: the price of money (the 2-
and 10-year Treasury yields, and the shape between them), the currency stocks
are priced in, and the two commodities that feed through into everything else.
None of them is a trading signal here. They are context, recorded with the
regime so that later work can ask whether the context mattered.

Sources are mixed deliberately. Rates, the dollar index and crude are published
series rather than tradable funds, so they come from FRED: an ETF that rolls
futures drifts away from the thing it is named after, which is exactly why VIXY
was rejected for the VIX. Gold is the one exception -- FRED's LBMA gold series
were discontinued -- and GLD is a physically backed trust rather than a futures
roll, so it tracks spot closely enough to stand in.

Every reading obeys the same rule as the VIX: a value dated D is that day's
close and does not exist until that session has closed.
"""
import logging
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG  # noqa: E402
from core.text import ordinal  # noqa: E402
from core.timestamps import now  # noqa: E402
from data import fred  # noqa: E402
from data.multi_timeframe import MultiTimeframeDataEngine, completed_bars  # noqa: E402

log = logging.getLogger("analysis.intermarket")

INTERMARKET = CONFIG["intermarket"]
SERIES = dict(INTERMARKET["series"])
# One number does both jobs: a percentage, and percentage points turned into
# basis points -- a 0.25 point move in a yield is 25 bps.
PERCENT = 100.0
RISING, FALLING, FLAT = "RISING", "FALLING", "FLAT"
INVERTED, STEEP = "INVERTED", "STEEP"
UNKNOWN = "UNKNOWN"


def load(name, spec=None, at=None, engine=None):
    """One intermarket series, whatever it comes from, as a plain daily Series."""
    spec = spec or SERIES[name]
    at = now() if at is None else at
    if spec["source"] == "fred":
        cache = f"{INTERMARKET['cache_dir']}/{spec['id']}.csv"
        return fred.series(spec["id"], cache, max_age_days=INTERMARKET["max_age_days"])
    if spec["source"] == "alpaca":
        engine = engine or MultiTimeframeDataEngine()
        bars, errors = engine.fetch_bars_many([spec["id"]], "1D",
                                              days=INTERMARKET["lookback_days"], mode="historical")
        if spec["id"] in errors:
            raise errors[spec["id"]]
        usable = completed_bars(bars.get(spec["id"]), at)
        if usable is None:
            raise ValueError(f"no bars for {spec['id']}")
        return usable["close"]
    raise ValueError(f"unknown source {spec['source']!r} for {name}")


def direction(change, threshold=0.0):
    if change is None:
        return UNKNOWN
    if change > threshold:
        return RISING
    if change < -threshold:
        return FALLING
    return FLAT


def read(series, spec, at):
    """Level, move over the trend window, and where it sits in its own year."""
    latest = fred.as_of(series, at)
    if latest is None:
        return {"value": None, "observed_on": None, "change": None,
                "change_unit": spec["change"], "direction": UNKNOWN, "percentile": None}
    window = fred.usable(series, at)
    step = INTERMARKET["trend_sessions"]
    change = None
    if len(window) > step:
        before = float(window.iloc[-1 - step])
        current = float(window.iloc[-1])
        if spec["change"] == "bps":
            change = round((current - before) * PERCENT, 1)      # percentage points -> basis points
        elif before:
            change = round(PERCENT * (current / before - 1), 2)
    return {
        "value": round(latest["value"], 2),
        "observed_on": latest["observed_on"],
        "change": change,
        "change_unit": spec["change"],
        "direction": direction(change),
        "percentile": fred.percentile(series, at, INTERMARKET["percentile_sessions"]),
    }


def yield_curve(two_year, ten_year, at):
    """Ten-year minus two-year, in basis points, and what that shape is called.

    Both legs are read on the dates they share, so the spread is never the
    difference between two different days.
    """
    if two_year is None or ten_year is None:
        return {"yield_curve_bps": None, "curve_state": UNKNOWN, "curve_change_bps": None}
    pair = pd.concat([fred.usable(two_year, at).rename("two"),
                      fred.usable(ten_year, at).rename("ten")], axis=1, join="inner").dropna()
    if pair.empty:
        return {"yield_curve_bps": None, "curve_state": UNKNOWN, "curve_change_bps": None}

    spread = (pair["ten"] - pair["two"]) * PERCENT
    current = round(float(spread.iloc[-1]), 1)
    step = INTERMARKET["trend_sessions"]
    change = None if len(spread) <= step else round(float(spread.iloc[-1] - spread.iloc[-1 - step]), 1)
    flat = INTERMARKET["curve_flat_bps"]
    state = INVERTED if current < 0 else FLAT if current < flat else STEEP
    return {"yield_curve_bps": current, "curve_state": state, "curve_change_bps": change}


def build_intermarket(series_by_name, at=None):
    """Every reading, plus the shape of the curve, ready to sit in the regime."""
    at = now() if at is None else at
    readings = {}
    for name, spec in SERIES.items():
        series = series_by_name.get(name)
        readings[name] = read(series, spec, at) if series is not None else {
            "value": None, "observed_on": None, "change": None,
            "change_unit": spec["change"], "direction": UNKNOWN, "percentile": None}
    return {"intermarket": readings,
            **yield_curve(series_by_name.get("two_year"), series_by_name.get("ten_year"), at)}


def analyze_intermarket(at=None, engine=None):
    """Load every configured series; one that fails is missing, not fatal."""
    at = now() if at is None else at
    loaded = {}
    for name, spec in SERIES.items():
        try:
            loaded[name] = load(name, spec, at, engine)
        except Exception as error:
            log.warning("No %s reading (%s): %s", name, spec["id"], error)
    return build_intermarket(loaded, at)


def print_intermarket(reading):
    log.info("=" * 70)
    log.info("INTERMARKET")
    log.info("=" * 70)
    for name, spec in SERIES.items():
        item = reading["intermarket"].get(name, {})
        if item.get("value") is None:
            log.info(f"{spec['label']:22}: unavailable")
            continue
        unit = "bps" if item["change_unit"] == "bps" else "%"
        change = "  n/a" if item["change"] is None else f"{item['change']:+.1f} {unit}"
        percentile = "" if item["percentile"] is None else f", {ordinal(item['percentile'])} pct"
        log.info(f"{spec['label']:22}: {item['value']:>9.2f} {spec['unit']:<7} "
                 f"{change:>12} over {INTERMARKET['trend_sessions']} sessions "
                 f"({item['direction']}{percentile}, close of {item['observed_on']})")
    if reading["yield_curve_bps"] is not None:
        change = "" if reading["curve_change_bps"] is None else f", {reading['curve_change_bps']:+.1f} bps"
        log.info(f"{'10y - 2y curve':22}: {reading['yield_curve_bps']:>9.1f} bps     "
                 f"({reading['curve_state']}{change})")


def main():
    print_intermarket(analyze_intermarket())


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "intermarket")
