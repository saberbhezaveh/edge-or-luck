"""Daily series from FRED (the St. Louis Fed), cached on disk and point-in-time.

    python data/fred.py VIXCLS --refresh

Phase 5 needs one series -- VIXCLS, the CBOE Volatility Index close -- so this
module does exactly that and no more. The macro brain of phase 11 will want
many series and a release calendar; the shape here is meant to survive that,
not to pre-empt it.

The one rule that matters: **a value dated D is that day's close, and it does
not exist until that session has closed.** `as_of` therefore returns the last
value whose session close is at or before the moment asked about -- during a
session that is yesterday's value, never today's. Without this, every backtest
that reads a daily series is reading the future.

FRED serves the whole history of a series as CSV without a key. If
`FRED_API_KEY` is set in `.env`, the documented JSON API is used instead.
"""
import argparse
import io
import logging
import os
import sys
from pathlib import Path

import pandas as pd
import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG, project_path  # noqa: E402
from data.multi_timeframe import bar_completed_at  # noqa: E402

log = logging.getLogger("data.fred")

CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
API_URL = "https://api.stlouisfed.org/fred/series/observations"
TIMEOUT_SECONDS = 30
MISSING = "."                       # how FRED writes "no observation that day"
# Any time inside the New York trading day; the market calendar only reads the date.
OBSERVATION_HOUR = 12


class FredError(RuntimeError):
    pass


def _index(dates):
    """Stamp each observation date inside its own New York day."""
    dates = pd.to_datetime(pd.Index(dates)).normalize()
    stamped = dates + pd.Timedelta(hours=OBSERVATION_HOUR)
    localized = stamped.tz_localize("America/New_York", nonexistent="shift_forward",
                                    ambiguous=True).tz_convert("UTC")
    # Unnamed, so a series read back from the cache is identical to the one written.
    return localized.rename(None)


def _frame(dates, values):
    series = pd.Series(pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(),
                       index=_index(dates), dtype="float64")
    return series[series.notna()].sort_index()


def fetch(series_id, api_key=None):
    """The whole history of one series, straight from FRED."""
    api_key = api_key if api_key is not None else os.getenv("FRED_API_KEY", "").strip()
    if api_key:
        response = requests.get(API_URL, timeout=TIMEOUT_SECONDS, params={
            "series_id": series_id, "api_key": api_key, "file_type": "json"})
        response.raise_for_status()
        observations = response.json().get("observations", [])
        return _frame([item["date"] for item in observations],
                      [None if item["value"] == MISSING else item["value"] for item in observations])

    response = requests.get(CSV_URL, timeout=TIMEOUT_SECONDS, params={"id": series_id})
    response.raise_for_status()
    frame = pd.read_csv(io.StringIO(response.text))
    if frame.shape[1] < 2:
        raise FredError(f"FRED returned no observations for {series_id}: {response.text[:200]!r}")
    return _frame(frame.iloc[:, 0], frame.iloc[:, 1].replace(MISSING, None))


def read_cache(path):
    path = Path(path)
    if not path.exists():
        return None
    frame = pd.read_csv(path)
    return _frame(frame["date"], frame["value"])


def write_cache(path, series):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"date": series.index.tz_convert("America/New_York").date,
                  "value": series.to_numpy()}).to_csv(path, index=False)
    return path


def series(series_id, cache_file, max_age_days=None, refresh=False, fetcher=fetch):
    """The series, from the cache when it is fresh enough, otherwise from FRED.

    A missing cache and no network is an error, not an empty series: a regime
    built on a silently absent VIX would look like a regime that has one.
    """
    path = project_path(cache_file)
    cached = None if refresh else read_cache(path)
    if cached is not None and len(cached):
        age = (pd.Timestamp.now(tz="UTC") - cached.index[-1]).days
        if max_age_days is None or age <= max_age_days:
            return cached
        log.debug("%s cache is %s days old; refreshing", series_id, age)
    try:
        fresh = fetcher(series_id)
    except Exception as error:
        if cached is not None and len(cached):
            log.warning("Could not refresh %s (%s); using the cached series", series_id, error)
            return cached
        raise FredError(f"could not fetch {series_id} from FRED and no cache exists at {path}") from error
    write_cache(path, fresh)
    return fresh


def available_at(series):
    """When each observation became knowable: its own session's close."""
    return bar_completed_at(series.index, "1D")


def usable(series, moment):
    """Only the observations that existed at `moment`."""
    ends = available_at(series)
    moment = pd.Timestamp(moment)
    if moment.tzinfo is None:
        raise FredError(f"refusing a naive timestamp: {moment!r}")
    return series[pd.Series(ends, index=series.index).notna().to_numpy()
                  & (pd.DatetimeIndex(ends) <= moment)]


def as_of(series, moment):
    """The newest value that existed at `moment`, or None."""
    window = usable(series, moment)
    if window.empty:
        return None
    return {"value": float(window.iloc[-1]),
            "observed_on": window.index[-1].tz_convert("America/New_York").date().isoformat(),
            "available_at": pd.DatetimeIndex(available_at(window))[-1]}


def percentile(series, moment, sessions):
    """Where the newest usable value sits among the last `sessions` of them, 0..100."""
    window = usable(series, moment).tail(sessions)
    if len(window) < 2:
        return None
    latest = window.iloc[-1]
    return round(float(100.0 * (window <= latest).sum() / len(window)), 2)


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="Download one FRED series into the local cache.")
    parser.add_argument("series_id", nargs="?", default=CONFIG["regime"]["vix"]["series"])
    parser.add_argument("--cache-file", default=None)
    parser.add_argument("--refresh", action="store_true")
    arguments = parser.parse_args()
    setup_logging()

    cache_file = arguments.cache_file or CONFIG["regime"]["vix"]["cache_file"]
    values = series(arguments.series_id, cache_file, refresh=arguments.refresh)
    log.info("%s: %d observations, %s to %s, last value %.2f",
             arguments.series_id, len(values),
             values.index[0].date(), values.index[-1].date(), values.iloc[-1])
    log.info("Cached at %s", project_path(cache_file))


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "fred")
