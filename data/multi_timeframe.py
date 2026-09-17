import logging
import sys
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
from data.validate import check as check_quality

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

        if timeframe_name == "4H":
            raise ValueError(
                "4H is derived from 15Min data; use get_all_timeframes()."
            )

        if timeframe_name == "1H":
            # Alpaca's hourly bars start on the clock hour (10:00, 11:00, ...),
            # which drops 09:30-10:00. Build session-aligned hours from 15Min.
            source = self.fetch_bars(symbol, "15Min", days, mode)
            hourly = self.aggregate_session_bars(source, 60)
            if hourly.empty:
                return hourly
            check_quality(hourly, symbol, "1H", as_of=resolve_feed(mode)[1])
            return self.add_bar_status(hourly, "1H")

        timeframe = self.get_timeframe(
            timeframe_name
        )

        feed, end = resolve_feed(mode)

        start = (
            end
            -
            timedelta(days=days)
        )

        adjustment = resolve_adjustment(mode)

        def download(range_start, range_end):
            return self._download(symbol, timeframe, range_start, range_end, feed, adjustment)

        cache = getattr(self, "cache", None)
        if cache is not None:
            key = CacheKey(symbol.upper(), timeframe_name, feed.value, adjustment.value)
            df = cache.get(key, start, end, download)
        else:
            df = download(start, end)

        if df.empty:
            log.warning("No %s bars returned for %s (%s to %s, feed %s)", timeframe_name, symbol, start, end, feed.value)
            return pd.DataFrame()

        # =================================================
        # RTH FILTER
        # =================================================

        if timeframe_name != "1D":

            df = self.filter_regular_session(
                df
            )

        # =================================================
        # REMOVE DUPLICATE TIMESTAMPS
        # =================================================

        df = df[
            ~df.index.duplicated(
                keep="last"
            )
        ]

        # =================================================
        # BAR STATUS
        # =================================================

        check_quality(df, symbol, timeframe_name, as_of=end)

        df = self.add_bar_status(
            df,
            timeframe_name
        )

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
        """One Alpaca request, normalized to a UTC-indexed OHLCV frame."""

        request = StockBarsRequest(
            symbol_or_symbols=symbol,
            timeframe=timeframe,
            start=start,
            end=end,
            feed=feed,
            adjustment=adjustment
        )

        bars = self.client.get_stock_bars(
            request
        )

        df = bars.df

        if df.empty:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume", "trade_count", "vwap"],
                                index=pd.DatetimeIndex([], tz="UTC", name="timestamp"))

        # =================================================
        # NORMALIZE MULTIINDEX
        # =================================================

        if isinstance(
            df.index,
            pd.MultiIndex
        ):

            df = df.reset_index()

            if "symbol" in df.columns:

                df = df.drop(
                    columns=["symbol"]
                )

        else:

            df = df.reset_index()

        # =================================================
        # TIMESTAMP
        # =================================================

        if "timestamp" in df.columns:

            df["timestamp"] = pd.to_datetime(
                df["timestamp"],
                utc=True
            )

            df = df.set_index(
                "timestamp"
            )

        # =================================================
        # PREFERRED COLUMNS
        # =================================================

        preferred_columns = [
            "open",
            "high",
            "low",
            "close",
            "volume",
            "trade_count",
            "vwap"
        ]

        existing_columns = [
            column
            for column in preferred_columns
            if column in df.columns
        ]

        df = df[
            existing_columns
        ]

        df = df.sort_index()

        return df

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

        data = {}

        # =================================================
        # DAILY
        # =================================================

        data["1D"] = self.fetch_bars(
            symbol=symbol,
            timeframe_name="1D",
            days=daily_days,
            mode=mode
        )

        # =================================================
        # 1H
        # =================================================

        # One 15Min download covers 15Min, 1H and 4H (all aligned to 09:30).
        intraday_source = self.fetch_bars(
            symbol=symbol,
            timeframe_name="15Min",
            days=max(hourly_days, fifteen_min_days),
            mode=mode
        )

        hourly = self.aggregate_session_bars(intraday_source, 60)
        if not hourly.empty:
            hourly = self._last_sessions(hourly, hourly_days)
            hourly = self.add_bar_status(hourly, "1H")
        data["1H"] = hourly

        # =================================================
        # 4H
        # =================================================

        data["4H"] = (
            self.build_4h_from_1h(
                data["1H"]
            )
        )

        # =================================================
        # 15 MIN
        # =================================================

        data["15Min"] = (
            self._last_sessions(intraday_source, fifteen_min_days)
            if not intraday_source.empty else intraday_source
        )

        # =================================================
        # 5 MIN
        # =================================================

        data["5Min"] = self.fetch_bars(
            symbol=symbol,
            timeframe_name="5Min",
            days=five_min_days,
            mode=mode
        )

        # =================================================
        # 1 MIN
        # =================================================

        data["1Min"] = self.fetch_bars(
            symbol=symbol,
            timeframe_name="1Min",
            days=one_min_days,
            mode=mode
        )

        return data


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
