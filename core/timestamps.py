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
