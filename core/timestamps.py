"""One definition of "when", for every layer.

The trading record accepts exactly one timestamp form -- ISO-8601 UTC with
milliseconds and a Z -- and every table checks it with a GLOB pattern. That
format is written here once so the journal, the brains and the reports cannot
drift apart on it.
"""
from datetime import datetime, timezone

import pandas as pd

# 2026-09-15T19:55:00.000Z
SECONDS_PER_MINUTE = 60.0
ISO_UTC = "%Y-%m-%dT%H:%M:%S.%f"
MICROSECONDS_TO_MILLISECONDS = -3


def now():
    """The current moment, timezone-aware, in UTC."""
    return pd.Timestamp(datetime.now(timezone.utc))


def moment(value):
    """A timezone-aware UTC Timestamp, or a ValueError saying why not.

    A naive timestamp is refused rather than assumed to be UTC: the system
    works across New York sessions and UTC storage, and a silent assumption
    there is a wrong answer that looks right.
    """
    try:
        stamp = pd.Timestamp(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"not a timestamp: {value!r}") from error
    if stamp is pd.NaT or pd.isna(stamp):
        raise ValueError(f"not a timestamp: {value!r}")
    if stamp.tzinfo is None:
        raise ValueError(f"refusing a naive timestamp: {value!r}")
    return stamp.tz_convert("UTC")


def minutes_between(earlier, later):
    """Minutes from `earlier` to `later`, or None when there is no `earlier`.

    A unit conversion, not a tunable: it lives here so the magic-number guard
    over the analysis packages can stay strict.
    """
    if earlier is None:
        return None
    return (moment(later) - moment(earlier)).total_seconds() / SECONDS_PER_MINUTE


def utc(value):
    """The only string form the schema accepts."""
    return moment(value).strftime(ISO_UTC)[:MICROSECONDS_TO_MILLISECONDS] + "Z"


EXCHANGE = "America/New_York"


def by_session(data, exchange=EXCHANGE):
    """Re-index a stamped Series or DataFrame by the exchange SESSION it belongs to.

    Written once because the same mistake has now been made three times, in
    three files, each time silently:

      * a daily bar is stamped at the close (21:00 UTC), and a session date read
        as a timestamp is midnight, so "the last value at or before day D"
        returns day D-1's -- every benchmark lagged by a session;
      * the FRED cache stamps each value at its publishing close, so an exact
        reindex onto midnight matched nothing and turned every ratio into NaN;
      * VIX carries the same stamps, so a window defined by "VIX in its top 5%"
        matched no day at all and the window simply did not appear in the report.

    None of the three announced itself. Comparing a stamp with a date is the
    error; this converts the stamp to its session once, keeps the last value when
    a session has several, and sorts. Anything that needs the instant should not
    use this.
    """
    index = pd.DatetimeIndex(data.index)
    sessions = index.tz_convert(exchange).date if index.tz is not None else index.date
    out = data.copy()
    out.index = pd.Index(sessions)
    out = out[~out.index.duplicated(keep="last")]
    return out.sort_index()
