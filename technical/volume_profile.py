"""Relative volume measured against the time of day, not against a flat average.

Intraday volume is J-shaped: on SPY 5-minute bars the 09:30 bar is ~3.4x the
median bar, 15:55 is ~8.6x, and 13:45 is ~0.76x. Dividing by a plain 20-bar
average therefore measures the clock, not the market — the old code flagged
"volume spike" on the 15:55 bar in 99.8% of sessions and "low volume" around
11:00 in a third of them.

The baseline here is per slot: the median volume this symbol usually trades in
*this* slot of the session, taken from previous sessions only. A daily frame has
one bar per session, so the slot collapses and the baseline is simply the median
of the previous N daily volumes.

No look-ahead: the baseline for session S is built from sessions strictly before
S, so it is fully known at S's open.
"""
import numpy as np
import pandas as pd

from core.config import CONFIG
from technical.sessions import SESSION_TIMEZONE, session_keys

VOLUME = CONFIG["volume"]
ALL_DAY = "ALL"          # the single slot of a frame with one bar per session


def session_slots(index):
    """Which slot of the session each bar occupies (its exchange-time clock time).

    A frame with one bar per session has a single slot, so daily bars are not
    split by the two UTC stamps that daylight saving produces.
    """
    sessions = pd.Index(session_keys(index), name="session")
    if len(index) and pd.Series(sessions).groupby(sessions).size().max() == 1:
        return pd.Index([ALL_DAY] * len(index), name="slot")
    times = index.tz_convert(SESSION_TIMEZONE).time if index.tz is not None else index.time
    return pd.Index(times, name="slot")


def _slot_table(volume, index):
    """volume laid out as sessions x slots, plus the (session, slot) key per bar."""
    sessions = pd.Index(session_keys(index), name="session")
    slots = session_slots(index)
    frame = pd.DataFrame({"session": sessions, "slot": slots, "volume": np.asarray(volume)})
    table = frame.pivot_table(index="session", columns="slot", values="volume", aggfunc="last")
    key = pd.MultiIndex.from_arrays([frame["session"], frame["slot"]])
    return table.sort_index(), key


def _broadcast(table, key, index):
    """Put a sessions x slots table back on the bar index."""
    flat = table.rename_axis(index="_session", columns="_slot").reset_index()
    long = flat.melt(id_vars="_session", var_name="_slot", value_name="_value")
    lookup = long.set_index(["_session", "_slot"])["_value"]
    return pd.Series(lookup.reindex(key).to_numpy(), index=index)


def volume_baseline(df, sessions=None, min_sessions=None):
    """Typical volume for each bar's slot, from previous sessions only."""
    sessions = int(sessions or VOLUME["rvol_sessions"])
    min_sessions = int(min_sessions or VOLUME["rvol_min_sessions"])

    table, key = _slot_table(df["volume"], df.index)
    baseline = table.shift(1).rolling(sessions, min_periods=min_sessions).median()
    return _broadcast(baseline, key, df.index)


def cumulative_volume_baseline(df, sessions=None, min_sessions=None):
    """Typical volume traded from the open through each bar's slot."""
    sessions = int(sessions or VOLUME["rvol_sessions"])
    min_sessions = int(min_sessions or VOLUME["rvol_min_sessions"])

    table, key = _slot_table(df["volume"], df.index)
    cumulative = table.cumsum(axis=1, skipna=True).where(table.notna())
    baseline = cumulative.shift(1).rolling(sessions, min_periods=min_sessions).median()
    return _broadcast(baseline, key, df.index)


def relative_volume(df):
    """Per-bar RVOL, session-to-date RVOL, and the baselines behind them."""
    baseline = volume_baseline(df)
    cumulative_baseline = cumulative_volume_baseline(df)
    traded = df["volume"].groupby(pd.Index(session_keys(df.index), name="session")).cumsum()

    return pd.DataFrame(
        {
            "Volume_baseline": baseline,
            "RVOL": df["volume"] / baseline.replace(0, np.nan),
            "Volume_session_to_date": traded,
            "Volume_session_baseline": cumulative_baseline,
            "RVOL_day": traded / cumulative_baseline.replace(0, np.nan),
        },
        index=df.index,
    )
