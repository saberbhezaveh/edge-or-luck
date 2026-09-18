"""Reference price levels that are defined in days, not in bars.

"Previous day high", "previous week low" and "52-week high" mean the same thing
on a 5-minute chart as on a daily one. Reading them off the running timeframe
turns them into "previous bar", "last 25 minutes" and "last three sessions", so
they are built here from daily sessions and broadcast onto whatever timeframe is
being analysed.

No look-ahead. Every level carried into session S is computed from sessions that
closed before S. The 52-week extremes are the only ones that include today, and
only through the part of today that has already printed (a running high/low up
to the current bar), which is exactly what a 52-week high means intraday.
"""
import pandas as pd

from core.config import CONFIG
from technical.sessions import session_keys

LEVELS = CONFIG["levels"]

DAILY_COLUMNS = [
    "Previous_Day_High",
    "Previous_Day_Low",
    "Previous_Day_Close",
    "Previous_Week_High",
    "Previous_Week_Low",
    "52W_High",
    "52W_Low",
]


def session_ohlc(df):
    """One OHLC row per session, indexed by the session's trading date."""
    session = session_keys(df.index)
    grouped = df.groupby(session)
    return pd.DataFrame(
        {
            "open": grouped["open"].first(),
            "high": grouped["high"].max(),
            "low": grouped["low"].min(),
            "close": grouped["close"].last(),
        }
    ).sort_index()


def session_levels(daily):
    """Levels known at the open of each session, indexed by session date.

    `daily` may be daily bars or any intraday frame; it is reduced to sessions
    first. The 52-week columns here exclude the session itself; the running part
    of today is added when the levels are broadcast onto a timeframe.
    """
    sessions = session_ohlc(daily)
    week = int(LEVELS["week_sessions"])
    year = int(LEVELS["year_sessions"])

    levels = pd.DataFrame(index=sessions.index)
    levels["Previous_Day_High"] = sessions["high"].shift(1)
    levels["Previous_Day_Low"] = sessions["low"].shift(1)
    levels["Previous_Day_Close"] = sessions["close"].shift(1)
    levels["Previous_Week_High"] = sessions["high"].rolling(week).max().shift(1)
    levels["Previous_Week_Low"] = sessions["low"].rolling(week).min().shift(1)
    levels["Prior_52W_High"] = sessions["high"].rolling(year).max().shift(1)
    levels["Prior_52W_Low"] = sessions["low"].rolling(year).min().shift(1)
    return levels


def running_session_extremes(df):
    """High and low of each session up to and including the current bar."""
    session = session_keys(df.index)
    return (
        df["high"].groupby(session).cummax(),
        df["low"].groupby(session).cummin(),
    )


def add_daily_levels(df, daily=None):
    """Attach the day-based reference levels to `df`.

    `daily` should be the daily bars of the same symbol; a 52-week level cannot
    be recovered from a month of 5-minute bars, so without them those columns
    stay NaN instead of holding a wrong number.
    """
    source = df if daily is None else daily
    levels = session_levels(source)

    target_sessions = pd.Index(session_keys(df.index), name="session")
    # A session the daily bars do not cover inherits the last levels that were known.
    known = levels.index.union(target_sessions.unique())
    aligned = levels.reindex(known).ffill().reindex(target_sessions)
    aligned.index = df.index

    for column in ["Previous_Day_High", "Previous_Day_Low", "Previous_Day_Close",
                   "Previous_Week_High", "Previous_Week_Low"]:
        df[column] = aligned[column]

    day_high, day_low = running_session_extremes(df)
    df["Day_High"] = day_high
    df["Day_Low"] = day_low

    prior_high = aligned["Prior_52W_High"]
    prior_low = aligned["Prior_52W_Low"]
    df["52W_High"] = pd.concat([prior_high, day_high], axis=1).max(axis=1).where(prior_high.notna())
    df["52W_Low"] = pd.concat([prior_low, day_low], axis=1).min(axis=1).where(prior_low.notna())

    session_open = df["open"].groupby(session_keys(df.index)).transform("first")
    df["gap_pct"] = (session_open - df["Previous_Day_Close"]) / df["Previous_Day_Close"] * 100
    return df
