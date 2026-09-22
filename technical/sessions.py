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


def session_gap_pct(df):
    """Opening gap of each bar's session, in percent.

    The session's first open against the previous session's last close, known
    from the first bar and carried through the session. On daily bars that is
    simply open against the previous close. Between two 5-minute bars inside one
    session there is no gap in the trading sense, only the next print.
    """
    keys = pd.Series(np.asarray(session_keys(df.index)), index=df.index)
    previous_close = df["close"].shift(1)
    opening = ((df["open"] - previous_close) / previous_close * 100).where(session_starts(df.index))
    return opening.groupby(keys).transform("first")
