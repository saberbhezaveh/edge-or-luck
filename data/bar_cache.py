"""Local Parquet cache for Alpaca bars: download each bar once, then only new ones.

Layout: <cache dir>/<feed>_<adjustment>/<timeframe>/<SYMBOL>.parquet (+ .json metadata)

Rules
- Only bars that were complete when downloaded are stored; the still-forming
  bar is always fetched fresh.
- Each refresh re-downloads a small overlap before the newest cached bar. If
  those overlapping prices changed, history was restated (split/dividend
  adjustment or a data correction), so the whole range is downloaded again
  instead of gluing new bars onto stale adjusted prices.
- A request earlier than the cached range downloads only the missing start.
- A repeat request within `refresh_after_seconds` makes no API call.
"""
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Callable, NamedTuple

import pandas as pd

from core.config import CONFIG, project_path

log = logging.getLogger("data.bar_cache")

CACHE_CONFIG = CONFIG["cache"]
SCHEMA_VERSION = 1
PRICE_COLUMNS = ["open", "high", "low", "close"]
INTRADAY_DURATION = {"1Min": timedelta(minutes=1), "5Min": timedelta(minutes=5),
                     "15Min": timedelta(minutes=15), "1H": timedelta(hours=1)}


class CacheKey(NamedTuple):
    symbol: str
    timeframe: str
    feed: str
    adjustment: str

    @property
    def label(self):
        return f"{self.symbol} {self.timeframe} {self.feed}/{self.adjustment}"


def _utc(moment):
    moment = pd.Timestamp(moment)
    return moment.tz_localize("UTC") if moment.tzinfo is None else moment.tz_convert("UTC")


def bar_end_times(index, timeframe):
    """When each bar (identified by its start time) is complete."""
    if timeframe in INTRADAY_DURATION:
        return index + INTRADAY_DURATION[timeframe]
    if timeframe == "1D":
        from data.market_calendar import EASTERN, get_calendar

        calendar = get_calendar()
        ends = []
        for stamp in index:
            session = calendar.session(stamp.tz_convert(EASTERN).date())
            ends.append(pd.Timestamp(session.close).tz_convert("UTC") if session else stamp + pd.Timedelta(days=1))
        return pd.DatetimeIndex(ends)
    raise ValueError(f"Unsupported timeframe for cache: {timeframe}")


def _overlap(timeframe):
    return pd.Timedelta(days=7) if timeframe == "1D" else 5 * pd.Timedelta(INTRADAY_DURATION[timeframe])


class BarCache:
    def __init__(self, root=None, refresh_after_seconds=None, price_tolerance=None, clock=None):
        self.root = project_path(root or CACHE_CONFIG["dir"])
        self.refresh_after = pd.Timedelta(
            seconds=CACHE_CONFIG["refresh_after_seconds"] if refresh_after_seconds is None else refresh_after_seconds
        )
        self.tolerance = CACHE_CONFIG["price_tolerance"] if price_tolerance is None else price_tolerance
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # ------------------------------------------------------------ storage
    def _paths(self, key):
        folder = self.root / f"{key.feed}_{key.adjustment}" / key.timeframe
        return folder / f"{key.symbol.upper()}.parquet", folder / f"{key.symbol.upper()}.json"

    def load(self, key):
        data_path, meta_path = self._paths(key)
        if not (data_path.exists() and meta_path.exists()):
            return None, None
        try:
            meta = json.loads(meta_path.read_text())
            if meta.get("schema") != SCHEMA_VERSION or meta.get("key") != list(key):
                raise ValueError("metadata does not match this cache key")
            frame = pd.read_parquet(data_path)
            frame.index = pd.DatetimeIndex(frame.index, tz="UTC") if frame.index.tz is None else frame.index.tz_convert("UTC")
            return frame, meta
        except Exception as error:  # a broken cache must never break analysis
            log.warning("Ignoring unreadable cache for %s: %s", key.label, error)
            return None, None

    def save(self, key, frame, coverage_start, coverage_end):
        data_path, meta_path = self._paths(key)
        data_path.parent.mkdir(parents=True, exist_ok=True)
        frame = frame[~frame.index.duplicated(keep="last")].sort_index()
        temp_data = data_path.with_suffix(".parquet.tmp")
        frame.to_parquet(temp_data)
        os.replace(temp_data, data_path)
        meta = {"schema": SCHEMA_VERSION, "key": list(key), "rows": len(frame),
                "coverage_start": _utc(coverage_start).isoformat(),
                "coverage_end": _utc(coverage_end).isoformat(),
                "first_bar": frame.index[0].isoformat() if len(frame) else None,
                "last_bar": frame.index[-1].isoformat() if len(frame) else None,
                "saved_at": _utc(self.clock()).isoformat()}
        temp_meta = meta_path.with_suffix(".json.tmp")
        temp_meta.write_text(json.dumps(meta, indent=2))
        os.replace(temp_meta, meta_path)

    # ------------------------------------------------------------ logic
    def _complete(self, frame, timeframe, fetched_at):
        if frame.empty:
            return frame
        return frame[bar_end_times(frame.index, timeframe) <= _utc(fetched_at)]

    def _restated(self, cached, fresh):
        common = cached.index.intersection(fresh.index)
        if common.empty:
            return False
        old = cached.loc[common, PRICE_COLUMNS]
        new = fresh.loc[common, PRICE_COLUMNS]
        relative = ((new - old).abs() / old.abs().where(old.abs() > 0, 1.0)).max().max()
        return bool(relative > self.tolerance)

    def plan(self, key, start, end):
        """Ranges get() will download for this request (before any restatement re-download)."""
        start, end = _utc(start), _utc(end)
        cached, meta = self.load(key)
        if cached is None:
            return [(start, end)]
        ranges = []
        coverage_start = _utc(meta["coverage_start"])
        coverage_end = _utc(meta["coverage_end"])
        if start < coverage_start:
            ranges.append((start, coverage_start))
            coverage_start = start
        if end - coverage_end > self.refresh_after:
            refetch_from = max(coverage_start, (cached.index[-1] if len(cached) else coverage_end) - _overlap(key.timeframe))
            ranges.append((refetch_from, end))
        return ranges

    def get(self, key, start, end, download: Callable):
        """Bars in [start, end), using the cache and calling download(start, end) only as needed."""
        start, end = _utc(start), _utc(end)
        cached, meta = self.load(key)

        if cached is None:
            fresh = download(start, end)
            fetched_at = self.clock()
            self.save(key, self._complete(fresh, key.timeframe, fetched_at), start, min(end, _utc(fetched_at)))
            log.debug("Cache miss %s: downloaded %d bars", key.label, len(fresh))
            return fresh[(fresh.index >= start) & (fresh.index < end)]

        coverage_start = _utc(meta["coverage_start"])
        coverage_end = _utc(meta["coverage_end"])
        result = cached
        partial = cached.iloc[0:0]
        changed = False

        if start < coverage_start:
            older = download(start, coverage_start)
            result = pd.concat([self._complete(older, key.timeframe, self.clock()), result])
            coverage_start = start
            changed = True
            log.debug("Cache backfill %s: %d older bars", key.label, len(older))

        if end - coverage_end > self.refresh_after:
            refetch_from = max(coverage_start, (cached.index[-1] if len(cached) else coverage_end) - _overlap(key.timeframe))
            fresh = download(refetch_from, end)
            fetched_at = self.clock()
            if self._restated(cached, fresh):
                log.info("Cached history for %s changed (corporate action or correction); re-downloading", key.label)
                fresh = download(coverage_start, end)
                fetched_at = self.clock()
                result = fresh
            else:
                result = pd.concat([result[result.index < refetch_from], fresh])
                log.debug("Cache refresh %s: %d bars from %s", key.label, len(fresh), refetch_from)
            complete = self._complete(result, key.timeframe, fetched_at)
            partial = result[~result.index.isin(complete.index)]
            result = complete
            coverage_end = min(end, _utc(fetched_at))
            changed = True
        else:
            log.debug("Cache hit %s: no download needed", key.label)

        if changed:
            self.save(key, result, coverage_start, coverage_end)
        combined = pd.concat([result, partial]).sort_index()
        combined = combined[~combined.index.duplicated(keep="last")]
        return combined[(combined.index >= start) & (combined.index < end)]
