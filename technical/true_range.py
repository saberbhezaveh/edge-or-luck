"""True range and Wilder averages, computed once and shared.

True range was built independently in the volatility engine (for ATR) and in the
momentum engine (for ADX): the same three subtractions, the same maximum and the
same Wilder smoothing, twice per timeframe per symbol. Worse than the cost, two
copies can drift apart, and then ATR14 in the trade plan stops being the ATR14
that ADX divides by.

There is one implementation here. `ensure_true_range` and `average_true_range`
memoise their result as a column, so whichever engine runs first pays for it and
the rest read it back. They write into the frame they are given, which is safe
because every engine copies its input before calling them.
"""
import numpy as np
import pandas as pd

TRUE_RANGE = "True_Range"


def true_range(df):
    """Wilder's true range: this bar's span, or the gap from the previous close."""
    previous_close = df["close"].shift(1)
    return pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - previous_close).abs(),
            (df["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)


def wilder_average(series, period):
    """Wilder's smoothing, seeded the way Wilder defined it.

    The recurrence is avg += (x - avg) / period, started from the simple average
    of the first `period` observations. Seeding from the very first observation
    instead -- what a bare `ewm(alpha=1/period)` does -- makes an "N-period"
    indicator report a number after two bars, which is how a 14-period ATR ends
    up quoted off three bars of history. Before the window fills there is no
    value, so the result is NaN there.
    """
    period = int(period)
    valid = series.dropna()
    if len(valid) < period:
        return pd.Series(np.nan, index=series.index, dtype="float64")

    seeded = valid.astype("float64").copy()
    seeded.iloc[: period - 1] = np.nan
    seeded.iloc[period - 1] = valid.iloc[:period].mean()
    return seeded.ewm(alpha=1 / period, adjust=False).mean().reindex(series.index)


def ensure_true_range(df):
    """The frame's True_Range column, computing it only the first time."""
    if TRUE_RANGE not in df.columns:
        df[TRUE_RANGE] = true_range(df)
    return df[TRUE_RANGE]


def average_true_range(df, period):
    """The frame's ATR<period> column, computing it only the first time."""
    column = f"ATR{int(period)}"
    if column not in df.columns:
        df[column] = wilder_average(ensure_true_range(df), period)
    return df[column]
