"""The pipeline contract: engines add columns, they never rewrite each other's.

Every engine receives the frame the previous one returned. If a later engine
writes a column an earlier one already produced, the frame ends up holding one
engine's number next to flags derived from another engine's number -- and no
per-engine test can see it. This test wraps every engine in the real
`analyze_timeframe` and records who produced each column.

The only columns allowed to be touched twice are the memoised caches in
technical/true_range.py, which are identical by construction.
"""
import numpy as np
import pandas as pd
import pytest

import analysis.mtf_technical as mtf
from core.config import CONFIG

SHARED_CACHES = {"True_Range"} | {f"ATR{int(p)}" for p in CONFIG["volatility"]["atr_periods"]} | {
    f"ATR{int(CONFIG['momentum']['adx_period'])}"
}


def _same(a, b):
    if a.dtype.kind in "fcbiu" and b.dtype.kind in "fcbiu":
        return np.allclose(a.to_numpy(dtype=float), b.to_numpy(dtype=float), equal_nan=True)
    return a.astype(object).where(a.notna(), None).tolist() == b.astype(object).where(b.notna(), None).tolist()


def trace_pipeline(monkeypatch, bars, timeframe, daily):
    """Run analyze_timeframe with every engine wrapped; return (owners, rewrites)."""
    owners = {column: "input" for column in bars.columns}
    rewrites = []

    for name in [n for n in dir(mtf) if n.startswith("calculate_")]:
        original = getattr(mtf, name)

        def wrapped(df, *args, _original=original, _name=name, **kwargs):
            before = df.copy()
            out = _original(df, *args, **kwargs)
            for column in out.columns:
                if column in before.columns:
                    if column not in SHARED_CACHES and not _same(before[column], out[column]):
                        rewrites.append((_name, column, owners.get(column, "?")))
                else:
                    owners[column] = _name
            return out

        monkeypatch.setattr(mtf, name, wrapped)

    mtf.analyze_timeframe(bars, timeframe, daily=daily)
    return owners, rewrites


@pytest.mark.parametrize("timeframe,fixture", [("5Min", "five_min_bars"), ("1H", "hourly_bars"), ("1D", "daily_bars")])
def test_no_engine_rewrites_a_column_it_did_not_create(monkeypatch, request, timeframe, fixture, daily_bars):
    bars = request.getfixturevalue(fixture)
    owners, rewrites = trace_pipeline(monkeypatch, bars, timeframe, daily_bars)
    assert len(owners) > 150                    # the trace really saw the engines
    assert not rewrites, "\n".join(
        f"{engine} rewrote '{column}' (produced by {owner})" for engine, column, owner in rewrites
    )


def test_every_engine_is_traced(monkeypatch, five_min_bars, daily_bars):
    owners, _ = trace_pipeline(monkeypatch, five_min_bars, "5Min", daily_bars)
    producers = set(owners.values()) - {"input"}
    assert producers == {n for n in dir(mtf) if n.startswith("calculate_")}


def test_the_contract_catches_a_rewrite(monkeypatch, five_min_bars, daily_bars):
    """The harness has teeth: an engine that rewrites 'EMA20' must be reported."""
    import technical.volume as volume

    honest = volume.calculate_volume_indicators

    def clobbering(df):
        out = honest(df)
        out["EMA20"] = 0.0
        return out

    monkeypatch.setattr(mtf, "calculate_volume_indicators", clobbering)
    _, rewrites = trace_pipeline(monkeypatch, five_min_bars, "5Min", daily_bars)
    assert ("calculate_volume_indicators", "EMA20", "calculate_trend_indicators") in rewrites
