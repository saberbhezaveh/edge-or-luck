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
    """Wilder's smoothing: an EMA with alpha = 1 / period."""
    return series.ewm(alpha=1 / int(period), adjust=False).mean()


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
