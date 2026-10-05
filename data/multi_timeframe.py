import logging
import sys
import time as time_module
from datetime import date, datetime, timedelta, timezone, time
from pathlib import Path
from zoneinfo import ZoneInfo

import os
import numpy as np
import pandas as pd

from dotenv import load_dotenv

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
from alpaca.data.enums import Adjustment, DataFeed

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG
from data.bar_cache import BarCache, CacheKey
from data.market_calendar import get_calendar
from data.validate import DataQualityError, check as check_quality

log = logging.getLogger("data.multi_timeframe")


# =========================================================
# CONFIGURATION
# =========================================================

load_dotenv()

SESSION = CONFIG["session"]
DATA_CONFIG = CONFIG["data"]


def _clock(text):
    return datetime.strptime(text, "%H:%M").time()


def _one_second_before(value):
    return (datetime.combine(date.min, value) - timedelta(seconds=1)).time()


EASTERN = ZoneInfo(SESSION["timezone"])

RTH_START = _clock(SESSION["rth_start"])
RTH_END = _clock(SESSION["rth_end"])

FOUR_HOUR_FIRST_START = RTH_START
FOUR_HOUR_FIRST_END = _clock(SESSION["four_hour_split"])
BAR_MINUTES = {"1Min": 1, "5Min": 5, "15Min": 15, "1H": 60}

FOUR_HOUR_SECOND_START = FOUR_HOUR_FIRST_END
FOUR_HOUR_SECOND_END = RTH_END

FEEDS = {"iex": DataFeed.IEX, "sip": DataFeed.SIP}
MODES = ("live", "historical")
ADJUSTMENTS = {item.value: item for item in (Adjustment.RAW, Adjustment.SPLIT, Adjustment.DIVIDEND, Adjustment.ALL)}


def resolve_adjustment(mode):
    """Corporate-action adjustment for a request mode (Alpaca defaults to raw)."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")
    name = DATA_CONFIG[f"{mode}_adjustment"].lower()
    if name not in ADJUSTMENTS:
        raise ValueError(f"Unsupported adjustment {name!r}; use one of {sorted(ADJUSTMENTS)}")
    return ADJUSTMENTS[name]


def bar_completed_at(index, timeframe):
    """When each bar, identified by its start time, is fully known.

    Intraday bars end one bar length later, but never after that session's
    close (the 15:30 hourly bar ends at 16:00, the 12:30 one at 13:00 on an early
    close). 4H blocks end at 13:30 / 16:00 ET or the early close. A daily bar is
    complete at its session's close.
    """
    index = pd.DatetimeIndex(index)
    _, closes = _session_bounds_utc(index)
    if timeframe == "1D":
        return pd.DatetimeIndex(closes)
    if timeframe == "4H":
        # outside a session there is no block, and no end: NaT
        return pd.DatetimeIndex(pd.to_datetime(
            [MultiTimeframeDataEngine.get_4h_bar_end(value.to_pydatetime()) for value in index], utc=True
        ))
    ends = index + pd.Timedelta(minutes=BAR_MINUTES[timeframe])
    return ends.where(closes.isna() | (ends <= closes), closes)


def completed_bars_by_scan(frame, at, timeframe="1D", tail=None):
    """The obvious version: time every bar, build the mask, apply it.

    Kept because it is the DEFINITION the fast one has to match, and
    `tests/test_no_look_ahead.py` checks the fast one against it over real
    frames, intraday and daily.
    """
    ends = pd.DatetimeIndex(bar_completed_at(frame.index, timeframe))
    usable = frame[ends.notna() & (ends <= at)]
    return usable if tail is None else usable.tail(tail)


def _first_incomplete(index, timeframe, at):
    """Position of the first bar not yet complete at `at`, by binary search.

    Bar completion times rise with the index -- an intraday bar ends one length
    later, clipped at its own session's close, and the next session's close is
    later still -- so the complete bars are a prefix and the boundary can be
    found in a handful of probes instead of by timing every bar.
    """
    low, high = 0, len(index)
    while low < high:
        middle = (low + high) // 2
        end = bar_completed_at(index[middle:middle + 1], timeframe)[0]
        if pd.notna(end) and end <= at:
            low = middle + 1
        else:
            high = middle
    return low


def completed_bars(frame, at, timeframe="1D", tail=None):
    """Only the bars that were fully known at `at`; None when that is nothing.

    THE point-in-time filter, for every layer: a reading built at 11:00 must not
    contain today's daily close, which does not exist yet. It is one function
    because it was four -- this one for the market-context engines, a private
    `_completed_slice` in the backtester with its own 1D rule, a copy of that in
    the sweep with a warmup bound, and the live path relying instead on the
    `is_complete` column. Four ways to answer one question is four ways to
    disagree, and the backtest's answer has to be the live answer or the
    backtest is measuring a different system.

    Same answer as `completed_bars_by_scan`, reached without touching every row.
    The scan cost nothing worth saving on two years of history; on five it was
    74% of an evaluation and 1.2 s of that was the 1Min frame alone, which
    turned a sweep into a ten-hour job. The prefix argument needs a sorted
    index, so an unsorted one falls back to the scan.

    `tail` bounds how much history is kept. MEASURED, not guessed: over a
    2,000-bar tail every indicator matched its full-history value to eleven
    significant figures (EMA200 differed by 7e-9), and the cost per evaluation
    is the same at 500 as at 2,000 because it is dominated by column writes.
    """
    if frame is None or len(frame) == 0:
        return None
    at = pd.Timestamp(at)
    if at.tzinfo is None:
        raise ValueError(f"refusing a naive timestamp: {at!r}")
    if not frame.index.is_monotonic_increasing:
        usable = completed_bars_by_scan(frame, at, timeframe, tail)
    else:
        usable = frame.iloc[:_first_incomplete(frame.index, timeframe, at)]
        if tail is not None:
            usable = usable.tail(tail)
    return None if usable.empty else usable


def resolve_feed(mode, now=None):
    """Pick the Alpaca feed and latest allowed end time for a request.

    mode="live": newest bars, used for current analysis (IEX on the free plan).
    mode="historical": completed history for backtests and research (SIP; on
    the free plan the request must end sip_delay_minutes ago, so the newest
    bars are left out rather than mixed with IEX).
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")
    now = now or datetime.now(timezone.utc)
    name = DATA_CONFIG[f"{mode}_feed"].lower()
    if name not in FEEDS:
        raise ValueError(f"Unsupported feed {name!r}; use one of {sorted(FEEDS)}")
    end = now
    if name == "sip" and DATA_CONFIG["subscription"] == "basic":
        if mode == "live":
            raise ValueError(
                "Real-time SIP needs the Algo Trader Plus subscription. "
                "Set live_feed = \"iex\" or subscription = \"algo_trader_plus\" in config.toml."
            )
        end = now - timedelta(minutes=DATA_CONFIG["sip_delay_minutes"] + 1)
    return FEEDS[name], end
LOOKBACK_DAYS = DATA_CONFIG["lookback_days"]


def _session_bounds_utc(index):
    """Per-row (open, close) of the trading session in UTC; NaT on non-trading days."""
    calendar = get_calendar()
    eastern_dates = index.tz_convert(EASTERN).date
    bounds = {}
    for day in set(eastern_dates):
        session = calendar.session(day)
        bounds[day] = (
            (pd.Timestamp(session.open).tz_convert("UTC"), pd.Timestamp(session.close).tz_convert("UTC"))
            if session else (pd.NaT, pd.NaT)
        )
    opens = pd.DatetimeIndex([bounds[day][0] for day in eastern_dates], tz="UTC")
    closes = pd.DatetimeIndex([bounds[day][1] for day in eastern_dates], tz="UTC")
    return opens, closes


# =========================================================
# MULTI-TIMEFRAME DATA ENGINE
# =========================================================

class MultiTimeframeDataEngine:
    """
    Professional Multi-Timeframe Market Data Engine.

    Timeframes:
        - 1D
        - 4H
        - 1H
        - 15Min
        - 5Min
        - 1Min

    Data feed:
        live mode: IEX; historical mode: SIP (see config [data])

    Session:
        Regular Trading Hours only
        09:30 - 16:00 America/New_York

    Important:
        - Intraday data is explicitly filtered to RTH.
        - Current/incomplete bars are identified.
        - 4H is constructed from RTH 1H data.
        - 4H uses two RTH blocks:
              09:30 -> 13:30
              13:30 -> 16:00
        - 4H VWAP is volume-weighted from source bars.
        - Daily bars become complete after 16:00 ET.
    """

    def __init__(self, cache=None):

        api_key = os.getenv("ALPACA_API_KEY")
        secret_key = os.getenv("ALPACA_SECRET_KEY")

        if not api_key or not secret_key:
            raise ValueError(
                "ALPACA_API_KEY or ALPACA_SECRET_KEY "
                "not found in .env"
            )

        self.client = StockHistoricalDataClient(
            api_key,
            secret_key
        )

        self.cache = cache if cache is not None else (
            BarCache() if CONFIG["cache"]["enabled"] else None
        )

    # =====================================================
    # TIMEFRAME MAPPING
    # =====================================================

    @staticmethod
    def get_timeframe(timeframe_name):

        mapping = {
            "1Min": TimeFrame.Minute,

            "5Min": TimeFrame(
                5,
                TimeFrameUnit.Minute
            ),

            "15Min": TimeFrame(
                15,
                TimeFrameUnit.Minute
            ),

            "1H": TimeFrame.Hour,

            "1D": TimeFrame.Day,
        }

        if timeframe_name not in mapping:
            raise ValueError(
                f"Unsupported timeframe: {timeframe_name}"
            )

        return mapping[timeframe_name]

    # =====================================================
    # REGULAR TRADING HOURS FILTER
    # =====================================================

    @staticmethod
    def filter_regular_session(df):

        if df.empty:
            return df

        result = df.copy()

        # Trading days only, from the session open to that day's close
        # (13:00 ET on early-close days), per the market calendar.
        opens, closes = _session_bounds_utc(result.index)
        session_mask = (
            (result.index >= opens)
            &
            (result.index < closes)
        )

        result = result.loc[session_mask]

        return result

    # =====================================================
    # 4H BAR END TIME
    # =====================================================

    @staticmethod
    def get_4h_bar_end(timestamp):

        """
        Return the true end time of a custom RTH 4H block.

        Blocks:

            09:30 -> 13:30 ET
            13:30 -> 16:00 ET

        The second block is only 2.5 hours long,
        even though it is represented as the second
        custom 4H session block.
        """

        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(
                tzinfo=timezone.utc
            )

        eastern_timestamp = timestamp.astimezone(
            EASTERN
        )

        current_time = eastern_timestamp.time()
        current_date = eastern_timestamp.date()

        session = get_calendar().session(current_date)
        if session is None or eastern_timestamp >= session.close:
            return None

        if (
            current_time >= FOUR_HOUR_FIRST_START
            and
            current_time < FOUR_HOUR_FIRST_END
        ):

            end_eastern = min(
                datetime.combine(current_date, FOUR_HOUR_FIRST_END, tzinfo=EASTERN),
                session.close,
            )

            return end_eastern.astimezone(
                timezone.utc
            )

        if (
            current_time >= FOUR_HOUR_SECOND_START
            and
            current_time < FOUR_HOUR_SECOND_END
        ):

            end_eastern = min(
                datetime.combine(current_date, FOUR_HOUR_SECOND_END, tzinfo=EASTERN),
                session.close,
            )

            return end_eastern.astimezone(
                timezone.utc
            )

        return None

    # =====================================================
    # IDENTIFY COMPLETE / PARTIAL BAR
    # =====================================================

    @staticmethod
    def add_bar_status(
        df,
        timeframe_name
    ):

        if df.empty:
            return df

        result = df.copy()

        now_utc = datetime.now(
            timezone.utc
        )

        # =================================================
        # DAILY
        # =================================================

        if timeframe_name == "1D":

            eastern_index = result.index.tz_convert(
                EASTERN
            )

            now_eastern = now_utc.astimezone(
                EASTERN
            )

            current_date = now_eastern.date()
            current_time = now_eastern.time()

            today_session = get_calendar().session(current_date)
            market_closed_today = (
                today_session is None
                or now_eastern >= today_session.close
            )

            is_today = (
                eastern_index.date == current_date
            )

            # A daily bar is current/partial only while
            # today's RTH session is still active.
            result["is_current_bar"] = (
                is_today
                &
                (~pd.Series(
                    market_closed_today,
                    index=result.index
                ))
            )

            result["is_partial"] = (
                result["is_current_bar"]
            )

            result["is_complete"] = (
                ~result["is_partial"]
            )

            return result

        # =================================================
        # DEFAULT INTRADAY STATUS
        # =================================================

        result["is_current_bar"] = False
        result["is_partial"] = False
        result["is_complete"] = True

        if len(result) == 0:
            return result

        last_timestamp = result.index[-1]

        if last_timestamp.tzinfo is None:
            last_timestamp = last_timestamp.replace(
                tzinfo=timezone.utc
            )

        # =================================================
        # CUSTOM 4H STATUS
        # =================================================

        if timeframe_name == "4H":

            bar_end = (
                MultiTimeframeDataEngine
                .get_4h_bar_end(
                    last_timestamp
                )
            )

            if (
                bar_end is not None
                and
                now_utc < bar_end
            ):

                result.iloc[
                    -1,
                    result.columns.get_loc(
                        "is_current_bar"
                    )
                ] = True

                result.iloc[
                    -1,
                    result.columns.get_loc(
                        "is_partial"
                    )
                ] = True

                result.iloc[
                    -1,
                    result.columns.get_loc(
                        "is_complete"
                    )
                ] = False

            return result

        # =================================================
        # STANDARD INTRADAY STATUS
        # =================================================

        duration_minutes = {
            "1Min": 1,
            "5Min": 5,
            "15Min": 15,
            "1H": 60,
        }.get(timeframe_name)

        if duration_minutes is None:
            return result

        bar_end = (
            last_timestamp
            +
            timedelta(
                minutes=duration_minutes
            )
        )

        session = get_calendar().session(
            pd.Timestamp(last_timestamp).tz_convert(EASTERN).date()
        )
        if session is not None:
            bar_end = min(bar_end, session.close)

        if now_utc < bar_end:

            result.iloc[
                -1,
                result.columns.get_loc(
                    "is_current_bar"
                )
            ] = True

            result.iloc[
                -1,
                result.columns.get_loc(
                    "is_partial"
                )
            ] = True

            result.iloc[
                -1,
                result.columns.get_loc(
                    "is_complete"
                )
            ] = False

        return result

    # =====================================================
    # FETCH RAW BARS
    # =====================================================

    def fetch_bars(
        self,
        symbol,
        timeframe_name,
        days,
        mode="live"
    ):
        """Bars for one symbol; raises the symbol's error (e.g. DataQualityError)."""
        results, errors = self.fetch_bars_many([symbol], timeframe_name, days, mode)
        if symbol.upper() in errors:
            raise errors[symbol.upper()]
        return results[symbol.upper()]

    # =====================================================
    # FETCH MANY SYMBOLS WITH BATCHED REQUESTS
    # =====================================================

    def fetch_bars_many(
        self,
        symbols,
        timeframe_name,
        days,
        mode="live"
    ):
        """Bars for many symbols using as few Alpaca requests as possible.

        Returns (bars by symbol, errors by symbol). One bad symbol never stops
        the others; its exception is returned instead of raised.
        """
        symbols = list(dict.fromkeys(symbol.upper() for symbol in symbols))

        if timeframe_name == "4H":
            raise ValueError(
                "4H is derived from 15Min data; use get_all_timeframes()."
            )

        if timeframe_name == "1H":
            # Alpaca's hourly bars start on the clock hour (10:00, 11:00, ...),
            # which drops 09:30-10:00. Build session-aligned hours from 15Min.
            sources, errors = self.fetch_bars_many(symbols, "15Min", days, mode)
            results = {}
            for symbol, source in sources.items():
                try:
                    hourly = self.aggregate_session_bars(source, 60)
                    if not hourly.empty:
                        check_quality(hourly, symbol, "1H", as_of=resolve_feed(mode)[1])
                        hourly = self.add_bar_status(hourly, "1H")
                    results[symbol] = hourly
                except Exception as error:
                    errors[symbol] = error
            return results, errors

        timeframe = self.get_timeframe(timeframe_name)
        feed, end = resolve_feed(mode)
        start = end - timedelta(days=days)
        adjustment = resolve_adjustment(mode)
        cache = getattr(self, "cache", None)

        # 1) Which ranges does each symbol need? Group identical range ends.
        keys = {symbol: CacheKey(symbol, timeframe_name, feed.value, adjustment.value) for symbol in symbols}
        groups = {}
        for symbol in symbols:
            ranges = cache.plan(keys[symbol], start, end) if cache is not None else [(pd.Timestamp(start), pd.Timestamp(end))]
            for range_start, range_end in ranges:
                group = groups.setdefault(pd.Timestamp(range_end), {"start": pd.Timestamp(range_start), "symbols": []})
                group["start"] = min(group["start"], pd.Timestamp(range_start))
                group["symbols"].append(symbol)

        # 2) One batched download per group.
        prefetched = {symbol: [] for symbol in symbols}
        for range_end, group in groups.items():
            frames = self._download_many(group["symbols"], timeframe, group["start"], range_end, feed, adjustment)
            for symbol in group["symbols"]:
                prefetched[symbol].append((group["start"], range_end, frames.get(symbol)))

        # 3) Feed each symbol through the cache from the prefetched data.
        results, errors = {}, {}
        for symbol in symbols:
            def download(range_start, range_end, symbol=symbol):
                range_start, range_end = pd.Timestamp(range_start), pd.Timestamp(range_end)
                for have_start, have_end, frame in prefetched[symbol]:
                    if frame is not None and have_start <= range_start and range_end <= have_end:
                        return frame[(frame.index >= range_start) & (frame.index < range_end)]
                log.debug("Unbatched download %s %s %s -> %s", symbol, timeframe_name, range_start, range_end)
                return self._download_many([symbol], timeframe, range_start, range_end, feed, adjustment)[symbol]

            try:
                df = cache.get(keys[symbol], start, end, download) if cache is not None else download(start, end)
                results[symbol] = self._finalize(df, symbol, timeframe_name, start, end, feed, adjustment, mode)
            except Exception as error:
                errors[symbol] = error
                if not isinstance(error, DataQualityError):
                    log.error("%s %s failed: %s", symbol, timeframe_name, error)
        return results, errors

    def _finalize(self, df, symbol, timeframe_name, start, end, feed, adjustment, mode):
        """Session filter, de-duplication, quality check and bar status for one symbol."""
        if df.empty:
            log.warning("No %s bars returned for %s (%s to %s, feed %s)", timeframe_name, symbol, start, end, feed.value)
            return pd.DataFrame()

        if timeframe_name != "1D":
            df = self.filter_regular_session(df)

        df = df[~df.index.duplicated(keep="last")]

        check_quality(df, symbol, timeframe_name, as_of=end)

        df = self.add_bar_status(df, timeframe_name)

        log.debug(
            "Fetched %s %s (%s feed, %s, adjustment %s): %d bars %s -> %s (partial last bar: %s)",
            symbol, timeframe_name, feed.value, mode, adjustment.value, len(df),
            df.index[0] if len(df) else None,
            df.index[-1] if len(df) else None,
            bool(df["is_partial"].iloc[-1]) if len(df) else None,
        )
        return df

    # =====================================================
    # DOWNLOAD ONE RANGE FROM ALPACA
    # =====================================================

    def _download(self, symbol, timeframe, start, end, feed, adjustment):
        """One symbol, one range (kept for callers and tests)."""
        return self._download_many([symbol], timeframe, start, end, feed, adjustment)[symbol.upper()]

    def _download_many(self, symbols, timeframe, start, end, feed, adjustment):
        """Download one range for many symbols in batches; returns a UTC OHLCV frame per symbol."""
        columns = ["open", "high", "low", "close", "volume", "trade_count", "vwap"]
        symbols = [symbol.upper() for symbol in symbols]
        empty = lambda: pd.DataFrame(columns=columns, index=pd.DatetimeIndex([], tz="UTC", name="timestamp"))
        frames = {symbol: empty() for symbol in symbols}
        batch_size = CONFIG["requests"]["batch_size"]

        for offset in range(0, len(symbols), batch_size):
            batch = symbols[offset:offset + batch_size]
            request = StockBarsRequest(
                symbol_or_symbols=batch[0] if len(batch) == 1 else batch,
                timeframe=timeframe,
                start=start,
                end=end,
                feed=feed,
                adjustment=adjustment
            )
            self._throttle()
            df = self.client.get_stock_bars(request).df
            self.request_count = getattr(self, "request_count", 0) + 1
            if df.empty:
                continue

            df = df.reset_index()
            if "symbol" not in df.columns:
                df["symbol"] = batch[0]
            df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
            for symbol, part in df.groupby("symbol", sort=False):
                part = part.set_index("timestamp")
                frames[str(symbol).upper()] = part[[c for c in columns if c in part.columns]].sort_index()
        return frames

    def _throttle(self):
        """Space requests to stay under the configured requests per minute."""
        interval = 60.0 / CONFIG["requests"]["requests_per_minute"]
        now = time_module.monotonic()
        last = getattr(self, "_last_request_at", None)
        if last is not None and now - last < interval:
            time_module.sleep(interval - (now - last))
        self._last_request_at = time_module.monotonic()

    # =====================================================
    # BUILD PROFESSIONAL 4H BARS
    # =====================================================

    @staticmethod
    def _last_sessions(df, days):
        """Keep whole trading days within `days` calendar days of the newest bar."""
        eastern_days = df.index.tz_convert(EASTERN).normalize()
        return df[eastern_days >= eastern_days[-1] - pd.Timedelta(days=days)]

    @staticmethod
    def aggregate_session_bars(df, minutes):
        """Combine intraday bars into buckets anchored at each session's open.

        With minutes=60 the hours are 09:30, 10:30, ... 15:30; the last bucket
        of a day ends at the session close (16:00, or 13:00 on early closes).
        OHLCV follows the source bars; VWAP is volume-weighted.
        """
        columns = ["open", "high", "low", "close", "volume", "trade_count", "vwap"]
        if df.empty:
            return pd.DataFrame(columns=columns, index=pd.DatetimeIndex([], tz="UTC", name="timestamp"))

        data = df.drop(columns=[c for c in ("is_current_bar", "is_partial", "is_complete") if c in df.columns])
        data = data.sort_index()
        opens, _ = _session_bounds_utc(data.index)
        valid = ~opens.isna()
        data, opens = data[valid], opens[valid]
        step = pd.Timedelta(minutes=minutes)
        bucket_start = opens + ((data.index - opens) // step) * step
        grouped = data.groupby(bucket_start)

        result = pd.DataFrame({
            "open": grouped["open"].first(),
            "high": grouped["high"].max(),
            "low": grouped["low"].min(),
            "close": grouped["close"].last(),
            "volume": grouped["volume"].sum(),
        })
        if "trade_count" in data.columns:
            result["trade_count"] = grouped["trade_count"].sum()
        if "vwap" in data.columns:
            dollar_volume = (data["vwap"] * data["volume"]).groupby(bucket_start).sum()
            result["vwap"] = (dollar_volume / result["volume"]).where(result["volume"] > 0)
        result.index = pd.DatetimeIndex(result.index, tz="UTC", name="timestamp")
        return result

    @staticmethod
    def build_4h_from_1h(df):

        if df.empty:
            return pd.DataFrame()

        required = [
            "open",
            "high",
            "low",
            "close",
            "volume"
        ]

        for column in required:

            if column not in df.columns:

                raise ValueError(
                    f"Missing required column: "
                    f"{column}"
                )

        data = df.copy()

        # =================================================
        # REMOVE STATUS COLUMNS FROM AGGREGATION INPUT
        # =================================================

        status_columns = [
            "is_current_bar",
            "is_partial",
            "is_complete"
        ]

        existing_status_columns = [
            column
            for column in status_columns
            if column in data.columns
        ]

        if existing_status_columns:

            data = data.drop(
                columns=existing_status_columns
            )

        # =================================================
        # CONVERT TO NEW YORK TIME
        # =================================================

        data = data.tz_convert(
            EASTERN
        )

        # =================================================
        # GROUP BY TRADING DATE
        # =================================================

        sessions = []

        for session_date, day in data.groupby(
            data.index.date
        ):

            day = day.sort_index()

            if day.empty:
                continue

            # =================================================
            # FIRST RTH BLOCK
            # 09:30 -> 13:30
            # =================================================

            morning = day.between_time(
                FOUR_HOUR_FIRST_START.strftime("%H:%M"),
                _one_second_before(FOUR_HOUR_FIRST_END).strftime("%H:%M:%S")
            )

            # =================================================
            # SECOND RTH BLOCK
            # 13:30 -> 16:00
            # =================================================

            afternoon = day.between_time(
                FOUR_HOUR_SECOND_START.strftime("%H:%M"),
                _one_second_before(FOUR_HOUR_SECOND_END).strftime("%H:%M:%S")
            )

            session = get_calendar().session(session_date)
            close_time = session.close.time() if session else FOUR_HOUR_SECOND_END

            blocks = [
                (
                    FOUR_HOUR_FIRST_START.strftime("%H:%M"),
                    min(FOUR_HOUR_FIRST_END, close_time).strftime("%H:%M"),
                    morning
                ),
                (
                    FOUR_HOUR_SECOND_START.strftime("%H:%M"),
                    min(FOUR_HOUR_SECOND_END, close_time).strftime("%H:%M"),
                    afternoon
                )
            ]

            for (
                start_label,
                end_label,
                block
            ) in blocks:

                if block.empty:
                    continue

                row = {}

                # =================================================
                # OHLCV
                # =================================================

                row["open"] = (
                    block["open"].iloc[0]
                )

                row["high"] = (
                    block["high"].max()
                )

                row["low"] = (
                    block["low"].min()
                )

                row["close"] = (
                    block["close"].iloc[-1]
                )

                row["volume"] = (
                    block["volume"].sum()
                )

                # =================================================
                # TRADE COUNT
                # =================================================

                if "trade_count" in block.columns:

                    row["trade_count"] = (
                        block["trade_count"].sum()
                    )

                # =================================================
                # VOLUME-WEIGHTED VWAP
                # =================================================

                if "vwap" in block.columns:

                    dollar_volume = (
                        block["vwap"]
                        *
                        block["volume"]
                    ).sum()

                    total_volume = (
                        block["volume"].sum()
                    )

                    if total_volume > 0:

                        row["vwap"] = (
                            dollar_volume
                            /
                            total_volume
                        )

                    else:

                        row["vwap"] = np.nan

                # =================================================
                # TIMESTAMP
                # =================================================

                hour = int(
                    start_label[:2]
                )

                minute = int(
                    start_label[3:]
                )

                timestamp = pd.Timestamp(
                    datetime.combine(
                        session_date,
                        time(
                            hour,
                            minute
                        )
                    ),
                    tz=EASTERN
                )

                row["session_date"] = (
                    session_date
                )

                row["bar_start"] = (
                    start_label
                )

                row["bar_end"] = (
                    end_label
                )

                sessions.append(
                    (
                        timestamp,
                        row
                    )
                )

        if not sessions:
            return pd.DataFrame()

        # =================================================
        # BUILD DATAFRAME
        # =================================================

        rows = [
            row
            for timestamp, row
            in sessions
        ]

        timestamps = [
            timestamp
            for timestamp, row
            in sessions
        ]

        result = pd.DataFrame(
            rows,
            index=pd.DatetimeIndex(
                timestamps
            )
        )

        # =================================================
        # RETURN UTC INDEX
        # =================================================

        result.index = (
            result.index
            .tz_convert("UTC")
        )

        result = result.sort_index()

        # =================================================
        # BAR COMPLETENESS
        # =================================================

        result = (
            MultiTimeframeDataEngine
            .add_bar_status(
                result,
                "4H"
            )
        )

        return result

    # =====================================================
    # GET ALL TIMEFRAMES
    # =====================================================

    def get_all_timeframes(
        self,
        symbol,
        daily_days=LOOKBACK_DAYS["1D"],
        hourly_days=LOOKBACK_DAYS["1H"],
        fifteen_min_days=LOOKBACK_DAYS["15Min"],
        five_min_days=LOOKBACK_DAYS["5Min"],
        one_min_days=LOOKBACK_DAYS["1Min"],
        mode="live"
    ):
        """All six timeframes for one symbol; raises that symbol's error."""
        data, errors = self.get_all_timeframes_many(
            [symbol], daily_days, hourly_days, fifteen_min_days, five_min_days, one_min_days, mode
        )
        if symbol.upper() in errors:
            raise errors[symbol.upper()]
        return data[symbol.upper()]

    def get_all_timeframes_many(
        self,
        symbols,
        daily_days=LOOKBACK_DAYS["1D"],
        hourly_days=LOOKBACK_DAYS["1H"],
        fifteen_min_days=LOOKBACK_DAYS["15Min"],
        five_min_days=LOOKBACK_DAYS["5Min"],
        one_min_days=LOOKBACK_DAYS["1Min"],
        mode="live"
    ):
        """All six timeframes for many symbols with batched requests.

        One 15Min download per symbol covers 15Min, 1H and 4H (all aligned to
        09:30). Returns (timeframes by symbol, first error by symbol).
        """
        symbols = list(dict.fromkeys(symbol.upper() for symbol in symbols))
        errors = {}

        daily, failed = self.fetch_bars_many(symbols, "1D", daily_days, mode)
        errors.update(failed)
        intraday, failed = self.fetch_bars_many(symbols, "15Min", max(hourly_days, fifteen_min_days), mode)
        errors.update({k: v for k, v in failed.items() if k not in errors})
        five, failed = self.fetch_bars_many(symbols, "5Min", five_min_days, mode)
        errors.update({k: v for k, v in failed.items() if k not in errors})
        one, failed = self.fetch_bars_many(symbols, "1Min", one_min_days, mode)
        errors.update({k: v for k, v in failed.items() if k not in errors})

        data = {}
        for symbol in symbols:
            if symbol in errors:
                continue
            source = intraday[symbol]
            hourly = self.aggregate_session_bars(source, 60)
            if not hourly.empty:
                hourly = self._last_sessions(hourly, hourly_days)
                hourly = self.add_bar_status(hourly, "1H")
            data[symbol] = {
                "1D": daily[symbol],
                "1H": hourly,
                "4H": self.build_4h_from_1h(hourly),
                "15Min": self._last_sessions(source, fifteen_min_days) if not source.empty else source,
                "5Min": five[symbol],
                "1Min": one[symbol],
            }
        return data, errors


# =========================================================
# TEST
# =========================================================

def main():

    log.info("=" * 70)
    log.info(
        "PROFESSIONAL MULTI-TIMEFRAME DATA ENGINE"
    )
    log.info("=" * 70)

    engine = MultiTimeframeDataEngine()

    symbol = CONFIG["general"]["default_symbol"]

    log.info(f"\nSymbol : {symbol}")
    log.info(f"Feed   : {resolve_feed('live')[0].value.upper()} (live)")
    log.info(
        "Session: Regular Trading Hours"
    )
    log.info(
        "Time   : America/New_York"
    )
    log.info("")

    data = engine.get_all_timeframes(
        symbol=symbol,

        # Enough daily history for EMA200,
        # volatility and structure.
        daily_days=LOOKBACK_DAYS["1D"],

        # Enough 1H history for robust indicators.
        hourly_days=LOOKBACK_DAYS["1H"],

        # Intraday history.
        fifteen_min_days=LOOKBACK_DAYS["15Min"],
        five_min_days=LOOKBACK_DAYS["5Min"],
        one_min_days=LOOKBACK_DAYS["1Min"]
    )

    for timeframe, df in data.items():

        log.info("-" * 70)
        log.info(timeframe)

        if df.empty:

            log.info("NO DATA")
            continue

        log.info(
            f"Rows           : {len(df)}"
        )

        log.info(
            f"Start          : {df.index[0]}"
        )

        log.info(
            f"End            : {df.index[-1]}"
        )

        log.info(
            f"Latest Close   : "
            f"${df['close'].iloc[-1]:.2f}"
        )

        if "volume" in df.columns:

            log.info(
                f"Latest Volume  : "
                f"{df['volume'].iloc[-1]:,.0f}"
            )

        if "is_current_bar" in df.columns:

            log.info(
                f"Latest Current : "
                f"{df['is_current_bar'].iloc[-1]}"
            )

        if "is_complete" in df.columns:

            log.info(
                f"Latest Complete: "
                f"{df['is_complete'].iloc[-1]}"
            )

        if "is_partial" in df.columns:

            log.info(
                f"Latest Partial : "
                f"{df['is_partial'].iloc[-1]}"
            )

        log.info("\nLatest row:")

        log.info(
            df.tail(1).to_string()
        )

    log.info("")

    log.info("=" * 70)
    log.info(
        "MULTI-TIMEFRAME DATA ENGINE TEST COMPLETE"
    )
    log.info("=" * 70)


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "multi_timeframe")
