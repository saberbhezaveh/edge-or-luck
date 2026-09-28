"""Download long bar history into the local cache and report coverage and gaps.

    python data/history.py                          # everything in [history]
    python data/history.py --symbols SPY AAPL --timeframes 1D 5Min
    python data/history.py --report-only            # just re-check what is on disk

Downloads go through the bar cache, so an interrupted run resumes where it
stopped and a repeat run only fetches new bars. Uses historical mode (SIP,
split + dividend adjusted); see docs/data-feed-decision.md.
"""
import argparse
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG, project_path
from data.bar_cache import INTRADAY_DURATION, CacheKey
from data.validate import DataQualityError
from data.market_calendar import EASTERN, get_calendar

log = logging.getLogger("data.history")

HISTORY = CONFIG["history"]
TIMEFRAME_ORDER = ("1D", "15Min", "5Min", "1Min")  # 1H and 4H are built from 15Min


def download_history(engine, symbols, timeframes, sleep=time.sleep):
    """Fetch every symbol/timeframe; returns one status row per series."""
    results = []
    total = len(symbols) * len(timeframes)
    done = 0
    for timeframe in timeframes:
        days = int(HISTORY["years"][timeframe] * 365.25) + 7
        for symbol in symbols:
            done += 1
            started = time.monotonic()
            for attempt in range(1, HISTORY["max_attempts"] + 1):
                try:
                    bars = engine.fetch_bars(symbol, timeframe, days=days, mode="historical")
                    results.append({"symbol": symbol, "timeframe": timeframe, "status": "ok", "rows": len(bars),
                                    "seconds": round(time.monotonic() - started, 1), "error": ""})
                    log.info(f"[{done}/{total}] {symbol:6} {timeframe:5} {len(bars):>9,} RTH bars")
                    break
                except DataQualityError as error:
                    # Retrying cannot change what the vendor published. The first
                    # version treated this like a timeout and spent five attempts
                    # and four minutes per series re-downloading the same hole --
                    # an hour of one run, on data that was already on disk.
                    results.append({"symbol": symbol, "timeframe": timeframe, "status": "failed", "rows": 0,
                                    "seconds": round(time.monotonic() - started, 1), "error": str(error)[:200]})
                    log.error(f"[{done}/{total}] {symbol} {timeframe} failed the quality check, not retried "
                              f"(a bad download is retried; absent data is not): {error}")
                    break
                except Exception as error:  # rate limits, timeouts, API errors
                    if attempt == HISTORY["max_attempts"]:
                        results.append({"symbol": symbol, "timeframe": timeframe, "status": "failed", "rows": 0,
                                        "seconds": round(time.monotonic() - started, 1), "error": str(error)[:200]})
                        log.error(f"[{done}/{total}] {symbol} {timeframe} failed after {attempt} attempts: {error}")
                    else:
                        log.warning(f"{symbol} {timeframe} attempt {attempt} failed ({error}); retrying in "
                                    f"{HISTORY['retry_wait_seconds']}s")
                        sleep(HISTORY["retry_wait_seconds"])
    return pd.DataFrame(results)


def _expected_bars(session, timeframe):
    """Bars whose start lies inside the session on the timeframe's clock grid."""
    step = pd.Timedelta(INTRADAY_DURATION[timeframe])
    open_utc = pd.Timestamp(session.open).tz_convert("UTC")
    close_utc = pd.Timestamp(session.close).tz_convert("UTC")
    first = open_utc.ceil(step)
    return max(0, len(pd.date_range(first, close_utc, freq=step, inclusive="left")))


def series_coverage(bars, timeframe, symbol, now=None):
    """Coverage and gap summary for one cached raw series."""
    calendar = get_calendar()
    row = {"symbol": symbol, "timeframe": timeframe, "rows": len(bars), "first_bar": None, "last_bar": None,
           "sessions_expected": 0, "sessions_missing": 0, "sessions_partial": 0,
           "first_missing": "", "first_rth_bar_et": ""}
    if bars.empty:
        return row

    row["first_bar"], row["last_bar"] = bars.index[0], bars.index[-1]
    now = pd.Timestamp(now or datetime.now(timezone.utc))
    sessions = [calendar.session(day) for day in calendar.trading_days(bars.index[0], bars.index[-1])]
    sessions = [s for s in sessions if pd.Timestamp(s.close) <= now]
    row["sessions_expected"] = len(sessions)
    eastern_dates = pd.Series(bars.index.tz_convert(EASTERN).date, index=bars.index)

    if timeframe == "1D":
        have = set(eastern_dates)
        missing = [s.day for s in sessions if s.day not in have]
    else:
        missing, partial, first_times = [], 0, []
        by_day = {day: group for day, group in eastern_dates.groupby(eastern_dates)}
        for session in sessions:
            group = by_day.get(session.day)
            in_session = (
                group.index[(group.index >= pd.Timestamp(session.open)) & (group.index < pd.Timestamp(session.close))]
                if group is not None else []
            )
            if len(in_session) == 0:
                missing.append(session.day)
                continue
            first_times.append(in_session[0].tz_convert(EASTERN).strftime("%H:%M"))
            if len(in_session) < HISTORY["partial_session_ratio"] * _expected_bars(session, timeframe):
                partial += 1
        row["sessions_partial"] = partial
        if first_times:
            row["first_rth_bar_et"] = pd.Series(first_times).mode().iloc[0]

    row["sessions_missing"] = len(missing)
    row["first_missing"] = ", ".join(str(day) for day in missing[:5])
    return row


def coverage_report(cache, symbols, timeframes, feed, adjustment, now=None):
    rows = []
    for timeframe in timeframes:
        for symbol in symbols:
            bars, meta = cache.load(CacheKey(symbol.upper(), timeframe, feed, adjustment))
            if bars is None:
                rows.append({"symbol": symbol, "timeframe": timeframe, "rows": 0, "first_bar": None, "last_bar": None,
                             "sessions_expected": 0, "sessions_missing": 0, "sessions_partial": 0,
                             "first_missing": "NOT DOWNLOADED", "first_rth_bar_et": ""})
            else:
                rows.append(series_coverage(bars, timeframe, symbol, now))
    return pd.DataFrame(rows)


def main():
    from data.bar_cache import BarCache
    from data.multi_timeframe import MultiTimeframeDataEngine, resolve_adjustment, resolve_feed

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--symbols", nargs="+", default=list(HISTORY["symbols"]))
    parser.add_argument("--timeframes", nargs="+", default=list(TIMEFRAME_ORDER), choices=TIMEFRAME_ORDER)
    parser.add_argument("--report-only", action="store_true", help="skip downloads, only report what is cached")
    args = parser.parse_args()
    symbols = [symbol.upper() for symbol in args.symbols]
    timeframes = [tf for tf in TIMEFRAME_ORDER if tf in args.timeframes]

    feed, _ = resolve_feed("historical")
    adjustment = resolve_adjustment("historical")
    cache = BarCache()
    report_dir = project_path(HISTORY["report_dir"])
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    if not args.report_only:
        log.info(f"Downloading {len(symbols)} symbols x {len(timeframes)} timeframes "
                 f"({feed.value}, {adjustment.value}) into {cache.root}")
        status = download_history(MultiTimeframeDataEngine(cache=cache), symbols, timeframes)
        status.to_csv(report_dir / f"download_{stamp}.csv", index=False)
        failed = status[status["status"] == "failed"]
        log.info(f"Download finished: {len(status) - len(failed)} ok, {len(failed)} failed")

    report = coverage_report(cache, symbols, timeframes, feed.value, adjustment.value)
    path = report_dir / f"coverage_{stamp}.csv"
    report.to_csv(path, index=False)

    log.info("")
    log.info("COVERAGE")
    for timeframe in timeframes:
        part = report[report["timeframe"] == timeframe]
        firsts = pd.to_datetime(part["first_bar"].dropna(), utc=True)
        log.info(
            f"{timeframe:5} | {int((part['rows'] > 0).sum())}/{len(part)} symbols | {int(part['rows'].sum()):>11,} bars | "
            f"from {firsts.min().date() if len(firsts) else '-'} | missing sessions {int(part['sessions_missing'].sum())} | "
            f"partial sessions {int(part['sessions_partial'].sum())}"
            + (f" | first RTH bar {part['first_rth_bar_et'].mode().iloc[0]} ET" if timeframe != "1D" and part['first_rth_bar_et'].str.len().gt(0).any() else "")
        )
    problems = report[(report["sessions_missing"] > 0) | (report["rows"] == 0)]
    for row in problems.itertuples():
        log.warning(f"{row.symbol} {row.timeframe}: {row.sessions_missing} missing sessions ({row.first_missing})")
    log.info(f"Full report: {path}")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "history")
