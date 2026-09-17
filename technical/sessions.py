"""Session helpers shared by the technical indicators.

A "session" is one NYSE regular-trading-hours day in exchange time. Indicators
that must not mix two days (VWAP, intraday volatility, RVOL) key off these.
"""
import numpy as np
import pandas as pd

from core.config import CONFIG

SESSION_TIMEZONE = CONFIG["session"]["timezone"]


def session_keys(index):
    """Trading date of each bar in exchange time (the session it belongs to)."""
    if index.tz is None:
        index = index.tz_localize("UTC")
    return pd.Index(index.tz_convert(SESSION_TIMEZONE).date, name="session")


def session_starts(index):
    """Boolean Series, True on the first bar of each session."""
    keys = pd.Series(np.asarray(session_keys(index)), index=index)
    return keys.ne(keys.shift(1))
