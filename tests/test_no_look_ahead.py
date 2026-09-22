"""No engine may use the future. Checked automatically, for every engine.

A value at bar t must be computable at bar t. Two independent checks, run on
every indicator engine in technical/ (found automatically, so an engine added
later is covered without touching this file) and on the whole pipeline:

  * truncation   -- run on the full frame and on frame[:cut]; every value before
                    the cut must be identical. Catches shift(-1), centred
                    windows, and anything normalised by a whole-series statistic.
  * perturbation -- scramble every bar after the cut (and every daily bar from
                    the cut's session on) and run again; nothing before the cut
                    may move. Catches leaks that truncation can hide, e.g. code
                    that behaves differently at the end of a frame.

The harness is itself tested against deliberately leaky engines, so a green run
means something.
"""
import importlib
import inspect
import pkgutil

import numpy as np
import pandas as pd
import pytest

import technical
from analysis.mtf_technical import analyze_timeframe
from technical.daily_levels import add_daily_levels
from technical.sessions import session_keys
from technical.volume_profile import relative_volume
from tests.conftest import load_bars

# Engines that must be found; the discovery would otherwise pass on zero engines.
REQUIRED = {
    "trend.calculate_trend_indicators",
    "momentum.calculate_momentum_indicators",
    "volatility.calculate_volatility_indicators",
    "volume.calculate_volume_indicators",
    "price_action.calculate_price_action_indicators",
    "vwap_support.calculate_vwap_support_indicators",
    "market_structure.calculate_market_structure",
}

FIXTURES = {
    "5Min": "bars_5min_rth.csv",
    "1H": "bars_1h_rth.csv",
    "1D": "bars_1d_uptrend.csv",
}


# ---------------------------------------------------------------- discovery

def discover_engines():
    """Every `calculate_*` function defined in a module under technical/."""
    engines = {}
    for info in pkgutil.iter_modules(technical.__path__):
        module = importlib.import_module(f"technical.{info.name}")
        for name, function in inspect.getmembers(module, inspect.isfunction):
            if name.startswith("calculate_") and function.__module__ == module.__name__:
                engines[f"{info.name}.{name}"] = function
    return engines


ENGINES = discover_engines()

EXTRA = {
    "daily_levels.add_daily_levels": lambda df: add_daily_levels(df.copy()),
    "volume_profile.relative_volume": relative_volume,
}


def pipeline(df, daily=None, timeframe=None):
    result = analyze_timeframe(df, timeframe, daily=daily)
    return result["data"]


# ---------------------------------------------------------------- the checker

def cut_points(df):
    """Cuts spread through the frame, including the first and last bar of a session."""
    n = len(df)
    cuts = {int(n * share) for share in (0.45, 0.6, 0.75, 0.9)} | {n - 1}
    sessions = pd.Series(np.asarray(session_keys(df.index)))
    starts = np.flatnonzero(sessions.ne(sessions.shift(1)).to_numpy())
    later = starts[starts > n * 0.5]
    if len(later):
        cuts.add(int(later[0]))             # first bar of a session
        cuts.add(int(later[0]) - 1)         # last bar of the session before
    return sorted(cut for cut in cuts if 0 < cut < n)


def _same(before, after):
    if before.dtype.kind in "fc" or after.dtype.kind in "fc":
        a = pd.to_numeric(before, errors="coerce").to_numpy(dtype=float)
        b = pd.to_numeric(after, errors="coerce").to_numpy(dtype=float)
        return np.allclose(a, b, rtol=1e-9, atol=1e-12, equal_nan=True)
    return before.astype(object).where(before.notna(), None).tolist() == \
        after.astype(object).where(after.notna(), None).tolist()


def truncation_leaks(engine, df):
    """(cut, column) pairs whose values before the cut change when the future is removed."""
    full = engine(df)
    leaks = []
    for cut in cut_points(df):
        partial = engine(df.iloc[:cut])
        for column in partial.columns:
            if column in full.columns and not _same(full[column].iloc[:cut], partial[column]):
                leaks.append((cut, column))
    return leaks


def scramble_after(df, cut, seed=0):
    """Replace every bar from `cut` on with a different, still valid, bar."""
    rng = np.random.default_rng(seed)
    out = df.copy()
    n = len(df) - cut
    if n <= 0:
        return out
    factor = rng.uniform(0.7, 1.4, n)
    for column in ("open", "high", "low", "close", "vwap"):
        if column in out.columns:
            out.iloc[cut:, out.columns.get_loc(column)] = df[column].to_numpy()[cut:] * factor
    out.iloc[cut:, out.columns.get_loc("high")] = out[["open", "high", "low", "close"]].iloc[cut:].max(axis=1)
    out.iloc[cut:, out.columns.get_loc("low")] = out[["open", "high", "low", "close"]].iloc[cut:].min(axis=1)
    out.iloc[cut:, out.columns.get_loc("volume")] = df["volume"].to_numpy()[cut:] * rng.uniform(0.2, 5.0, n)
    return out


def perturbation_leaks(engine, df):
    full = engine(df)
    leaks = []
    for cut in cut_points(df):
        changed = engine(scramble_after(df, cut, seed=cut))
        for column in full.columns:
            if column in changed.columns and not _same(full[column].iloc[:cut], changed[column].iloc[:cut]):
                leaks.append((cut, column))
    return leaks


def describe(leaks):
    columns = sorted({column for _, column in leaks})
    return f"{len(leaks)} leaks in {len(columns)} columns: {columns[:12]}"


# ---------------------------------------------------------------- the harness has teeth

def test_discovery_finds_every_engine():
    assert REQUIRED <= set(ENGINES), f"missing: {REQUIRED - set(ENGINES)}"


def test_the_checker_catches_a_shift_minus_one():
    def leaky(df):
        df = df.copy()
        df["tomorrow"] = df["close"].shift(-1)
        return df
    df = load_bars(FIXTURES["5Min"])
    assert ("tomorrow" in {column for _, column in truncation_leaks(leaky, df)})
    assert ("tomorrow" in {column for _, column in perturbation_leaks(leaky, df)})


def test_the_checker_catches_a_whole_series_statistic():
    def leaky(df):
        df = df.copy()
        df["vs_max"] = df["close"] / df["close"].max()
        return df
    df = load_bars(FIXTURES["5Min"])
    assert truncation_leaks(leaky, df)
    assert perturbation_leaks(leaky, df)


def test_the_checker_catches_a_centred_window():
    def leaky(df):
        df = df.copy()
        df["centred"] = df["close"].rolling(5, center=True).mean()
        return df
    df = load_bars(FIXTURES["1D"])
    assert truncation_leaks(leaky, df)


def test_the_checker_catches_reading_the_whole_session():
    """The subtle intraday leak: using today's final high at 09:35."""
    def leaky(df):
        df = df.copy()
        df["session_high"] = df["high"].groupby(pd.Index(session_keys(df.index))).transform("max")
        return df
    df = load_bars(FIXTURES["5Min"])
    assert perturbation_leaks(leaky, df)


def test_the_checker_accepts_an_honest_engine():
    def honest(df):
        df = df.copy()
        df["yesterday"] = df["close"].shift(1)
        df["running_high"] = df["high"].groupby(pd.Index(session_keys(df.index))).cummax()
        return df
    df = load_bars(FIXTURES["5Min"])
    assert truncation_leaks(honest, df) == []
    assert perturbation_leaks(honest, df) == []


# ---------------------------------------------------------------- every engine

CASES = [(name, timeframe) for name in sorted({**ENGINES, **EXTRA}) for timeframe in FIXTURES]


@pytest.mark.parametrize("name,timeframe", CASES)
def test_engine_does_not_use_the_future(name, timeframe):
    engine = {**ENGINES, **EXTRA}[name]
    df = load_bars(FIXTURES[timeframe])

    leaks = truncation_leaks(engine, df)
    assert not leaks, f"{name} on {timeframe}, truncation: {describe(leaks)}"

    leaks = perturbation_leaks(engine, df)
    assert not leaks, f"{name} on {timeframe}, perturbation: {describe(leaks)}"


# ---------------------------------------------------------------- the whole pipeline

@pytest.mark.parametrize("timeframe", ["5Min", "1H"])
def test_the_full_pipeline_does_not_use_the_future(timeframe):
    """analyze_timeframe end to end, with the daily frame it reads levels from."""
    df = load_bars(FIXTURES[timeframe])
    daily = load_bars(FIXTURES["1D"])
    run = lambda frame: pipeline(frame, daily=daily, timeframe=timeframe)   # noqa: E731

    leaks = truncation_leaks(run, df)
    assert not leaks, f"pipeline on {timeframe}, truncation: {describe(leaks)}"

    leaks = perturbation_leaks(run, df)
    assert not leaks, f"pipeline on {timeframe}, perturbation: {describe(leaks)}"


@pytest.mark.parametrize("timeframe", ["5Min", "1H"])
def test_future_daily_bars_do_not_reach_the_intraday_pipeline(timeframe):
    """Scramble every daily bar from the cut's session on, including today's."""
    df = load_bars(FIXTURES[timeframe])
    daily = load_bars(FIXTURES["1D"])
    daily_sessions = pd.Index(session_keys(daily.index))

    full = pipeline(df, daily=daily, timeframe=timeframe)
    for cut in cut_points(df):
        session = session_keys(df.index[cut : cut + 1])[0]
        first_future = int(np.argmax(np.asarray(daily_sessions >= session)))
        if not (daily_sessions >= session).any():
            continue
        changed = pipeline(df, daily=scramble_after(daily, first_future, seed=cut), timeframe=timeframe)
        moved = [column for column in full.columns
                 if not _same(full[column].iloc[:cut], changed[column].iloc[:cut])]
        assert not moved, f"cut {cut}: future daily bars changed {moved[:12]}"


# ---------------------------------------------------------------- mutation tests
#
# Past and plausible bugs, re-introduced into the real engines. If the harness
# ever stops catching one of these, it has lost its teeth.

def test_catches_swings_from_a_centred_window(monkeypatch):
    """The original market-structure bug."""
    import technical.market_structure as structure

    def centred(series, window, find_high):
        rolled = series.rolling(2 * window + 1, center=True)
        extreme = rolled.max() if find_high else rolled.min()
        confirmed = (series == extreme).fillna(False)
        return confirmed, series.where(confirmed)

    monkeypatch.setattr(structure, "_confirmed_swings", centred)
    assert truncation_leaks(structure.calculate_market_structure, load_bars(FIXTURES["5Min"]))


def test_catches_a_day_high_read_from_the_whole_session(monkeypatch):
    import technical.daily_levels as levels
    from technical.vwap_support import calculate_vwap_support_indicators

    def whole_session(df):
        session = pd.Index(levels.session_keys(df.index))
        return df["high"].groupby(session).transform("max"), df["low"].groupby(session).transform("min")

    monkeypatch.setattr(levels, "running_session_extremes", whole_session)
    assert perturbation_leaks(calculate_vwap_support_indicators, load_bars(FIXTURES["5Min"]))


def test_catches_rvol_measured_against_the_session_total(monkeypatch):
    import technical.volume as volume
    from technical.volume_profile import relative_volume as honest

    def against_final_total(df):
        out = honest(df)
        session = pd.Index(session_keys(df.index))
        out["RVOL_day"] = df["volume"].groupby(session).cumsum() / df["volume"].groupby(session).transform("sum")
        return out

    monkeypatch.setattr(volume, "relative_volume", against_final_total)
    assert perturbation_leaks(volume.calculate_volume_indicators, load_bars(FIXTURES["5Min"]))


def test_catches_a_percentile_ranked_over_the_whole_series():
    from technical.volatility import calculate_volatility_indicators

    def global_rank(df):
        out = calculate_volatility_indicators(df)
        out["volatility_percentile"] = out["HistoricalVolatility20"].rank(pct=True) * 100
        return out

    assert truncation_leaks(global_rank, load_bars(FIXTURES["5Min"]))


def test_catches_smoothing_seeded_from_the_whole_series(monkeypatch):
    import technical.momentum as momentum

    def whole_series_seed(series, period):
        seeded = series.dropna().astype(float).copy()
        seeded.iloc[0] = series.mean()
        return seeded.ewm(alpha=1 / period, adjust=False).mean().reindex(series.index)

    monkeypatch.setattr(momentum, "wilder_average", whole_series_seed)
    assert truncation_leaks(momentum.calculate_momentum_indicators, load_bars(FIXTURES["5Min"]))
