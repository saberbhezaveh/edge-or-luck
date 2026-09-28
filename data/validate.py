"""Data quality checks for bar series, before any indicator sees them.

Severity
- ERROR: the data cannot be trusted (invalid OHLC, duplicates, bars outside the
  session, missing trading days, stale data). With block_on_error the data
  engine raises DataQualityError and analysis stops.
- WARN: suspicious but usable (sparse sessions, zero volume, huge jumps, VWAP
  outside the bar range). Logged and reported.

    python data/validate.py        # validate every cached series of the [history] universe
"""
import logging
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG, project_path
from data.market_calendar import EASTERN, get_calendar

log = logging.getLogger("data.validate")

RULES = CONFIG["validation"]
DURATION = {"1Min": pd.Timedelta("1min"), "5Min": pd.Timedelta("5min"),
            "15Min": pd.Timedelta("15min"), "1H": pd.Timedelta("1h")}
ERROR, WARN = "ERROR", "WARN"


class DataQualityError(RuntimeError):
    def __init__(self, report):
        self.report = report
        super().__init__(f"Data quality check failed for {report.label}: " + "; ".join(
            f"{issue.check}: {issue.detail}" for issue in report.errors))


@dataclass
class Issue:
    severity: str
    check: str
    detail: str
    count: int = 1


@dataclass
class QualityReport:
    symbol: str
    timeframe: str
    rows: int
    issues: list = field(default_factory=list)

    @property
    def label(self):
        return f"{self.symbol} {self.timeframe}"

    @property
    def errors(self):
        return [issue for issue in self.issues if issue.severity == ERROR]

    @property
    def warnings(self):
        return [issue for issue in self.issues if issue.severity == WARN]

    @property
    def ok(self):
        return not self.errors

    def add(self, severity, check, detail, count=1):
        self.issues.append(Issue(severity, check, detail, int(count)))

    def summary(self):
        if not self.issues:
            return f"{self.label}: OK ({self.rows:,} bars)"
        parts = [f"{i.severity} {i.check} ({i.detail})" for i in self.issues]
        return f"{self.label}: " + " | ".join(parts)


def known_gaps():
    """(symbol, date) pairs the vendor is known not to have, from config."""
    pairs = set()
    for gap in RULES.get("known_gaps", []):
        day = pd.Timestamp(gap["date"]).date()
        for symbol in gap["symbols"]:
            pairs.add((symbol.upper(), day))
    return pairs


def is_known_gap(symbol, day):
    """Whether this exact symbol and date is on the documented list.

    Per symbol and per date on purpose. A blanket tolerance for missing sessions
    would silence the check that catches a broken download, which is the thing it
    is for; an exception is only safe when it names what it excuses.
    """
    return (str(symbol).upper(), day) in known_gaps()


def _examples(index, limit=3):
    return ", ".join(str(stamp) for stamp in list(index)[:limit])


def _latest_market_moment(as_of):
    """The newest moment for which bars can exist: as_of inside a session, else the last close."""
    calendar = get_calendar()
    as_of = pd.Timestamp(as_of)
    day = as_of.tz_convert(EASTERN).date()
    session = calendar.session(day)
    if session and pd.Timestamp(session.open) <= as_of:
        return min(as_of, pd.Timestamp(session.close))
    previous = calendar.previous_trading_day(day)
    return pd.Timestamp(calendar.session(previous).close)


def validate_bars(bars, symbol, timeframe, as_of=None):
    """Check one session-filtered bar series; as_of is when the data was requested (UTC)."""
    report = QualityReport(symbol.upper(), timeframe, len(bars))
    if bars.empty:
        report.add(ERROR, "empty", "no bars returned")
        return report

    index = bars.index
    calendar = get_calendar()
    as_of = pd.Timestamp(as_of or datetime.now(timezone.utc))
    as_of = as_of.tz_localize("UTC") if as_of.tzinfo is None else as_of.tz_convert("UTC")

    # ---- structure
    if not index.is_monotonic_increasing:
        report.add(ERROR, "order", "timestamps are not increasing")
    duplicated = index[index.duplicated()]
    if len(duplicated):
        report.add(ERROR, "duplicates", f"{len(duplicated)} duplicate timestamps, e.g. {_examples(duplicated)}", len(duplicated))

    # ---- OHLC sanity
    o, h, l, c = (bars[col] for col in ("open", "high", "low", "close"))
    prices = bars[["open", "high", "low", "close"]]
    bad = prices.isna().any(axis=1) | (prices <= 0).any(axis=1) | (h < l) | (h < np.maximum(o, c)) | (l > np.minimum(o, c))
    if bad.any():
        report.add(ERROR, "invalid_ohlc", f"{int(bad.sum())} bars, e.g. {_examples(index[bad])}", bad.sum())
    if "volume" in bars:
        negative = bars["volume"] < 0
        if negative.any():
            report.add(ERROR, "negative_volume", f"{int(negative.sum())} bars", negative.sum())
        zero_share = float((bars["volume"] == 0).mean())
        if zero_share > RULES["max_zero_volume_share"]:
            report.add(WARN, "zero_volume", f"{zero_share:.1%} of bars", (bars["volume"] == 0).sum())
    if "vwap" in bars:
        tolerance = RULES["vwap_tolerance"]
        outside = bars["vwap"].notna() & ((bars["vwap"] > h * (1 + tolerance)) | (bars["vwap"] < l * (1 - tolerance)))
        if outside.any():
            report.add(WARN, "vwap_outside_range", f"{int(outside.sum())} bars, e.g. {_examples(index[outside])}", outside.sum())

    # ---- jumps (bad ticks or unadjusted corporate actions)
    limit = RULES["jump_warn"]["1D" if timeframe == "1D" else "intraday"]
    moves = c.pct_change().abs()
    if timeframe != "1D":
        # The first bar of a session carries the overnight gap (earnings, news);
        # that belongs to the daily check, not to bad-tick detection.
        session_day = pd.Series(index.tz_convert(EASTERN).date, index=index)
        moves = moves.where(session_day.eq(session_day.shift()))
    jumps = moves > limit
    if jumps.any():
        report.add(WARN, "price_jump", f"{int(jumps.sum())} moves above {limit:.0%}, e.g. {_examples(index[jumps])}", jumps.sum())

    # ---- sessions
    eastern_days = pd.Series(index.tz_convert(EASTERN).date, index=index)
    moment = _latest_market_moment(as_of)
    sessions = [calendar.session(day) for day in calendar.trading_days(eastern_days.iloc[0], moment.tz_convert(EASTERN).date())]
    sessions = [s for s in sessions if pd.Timestamp(s.open) <= moment]
    have = set(eastern_days)

    unique_days = pd.unique(eastern_days.to_numpy())
    session_of = {day: calendar.session(day) for day in unique_days}
    trading = eastern_days.map(lambda day: session_of[day] is not None)
    off_calendar = eastern_days[~trading.astype(bool)]
    if len(off_calendar):
        report.add(ERROR, "non_trading_day", f"{len(off_calendar)} bars on closed days, e.g. {_examples(off_calendar.index)}", len(off_calendar))

    # A daily bar for a session that is still open may not exist yet.
    finished = sessions if timeframe in DURATION else [s for s in sessions if pd.Timestamp(s.close) <= moment]
    missing = [s.day for s in finished if s.day not in have]
    excused = [day for day in missing if is_known_gap(symbol, day)]
    missing = [day for day in missing if day not in set(excused)]
    if excused:
        report.add(WARN, "known_gap", f"{len(excused)} session(s) the vendor does not have, "
                                      f"listed in [validation].known_gaps: {', '.join(map(str, excused[:3]))}",
                   len(excused))
    if len(missing) > RULES["max_missing_sessions"]:
        report.add(ERROR, "missing_sessions", f"{len(missing)} trading days without bars, e.g. {', '.join(map(str, missing[:3]))}", len(missing))

    if timeframe in DURATION:
        step = DURATION[timeframe]
        open_of = {d: (pd.Timestamp(x.open).tz_convert("UTC") if x else pd.NaT) for d, x in session_of.items()}
        close_of = {d: (pd.Timestamp(x.close).tz_convert("UTC") if x else pd.NaT) for d, x in session_of.items()}
        opens = pd.DatetimeIndex(eastern_days.map(open_of).to_numpy(), tz="UTC")
        closes = pd.DatetimeIndex(eastern_days.map(close_of).to_numpy(), tz="UTC")
        known = ~opens.isna()
        outside = known & ((index < opens) | (index >= closes))
        if outside.any():
            report.add(ERROR, "outside_session", f"{int(outside.sum())} bars, e.g. {_examples(index[outside])}", outside.sum())
        off_grid = known & (((index - opens) % step) != pd.Timedelta(0))
        if off_grid.any():
            report.add(WARN, "off_grid", f"{int(off_grid.sum())} bars not on the {timeframe} grid from the open", off_grid.sum())

        counts = eastern_days.groupby(eastern_days).size()
        sparse = []
        for session in sessions[1:]:                     # first day may be cut by the request start
            if session.day not in counts:
                continue
            session_end = min(pd.Timestamp(session.close), moment)
            expected = int(np.ceil((session_end - pd.Timestamp(session.open)) / step))
            if session_end < pd.Timestamp(session.close):   # session still running: only closed bars expected
                expected = int((session_end - pd.Timestamp(session.open)) // step)
            if expected and counts[session.day] < RULES["sparse_session_ratio"] * expected:
                sparse.append(f"{session.day} {counts[session.day]}/{expected}")
        if sparse:
            report.add(WARN, "sparse_sessions", f"{len(sparse)} sessions, e.g. {', '.join(sparse[:3])}", len(sparse))

        last_end = index[-1] + step
        allowed = pd.Timedelta(minutes=RULES["stale_after_minutes"][timeframe])
        if moment - min(last_end, moment) > allowed:
            report.add(ERROR, "stale", f"newest bar ends {last_end}, market data expected up to {moment}")
    else:  # daily
        last_day = eastern_days.iloc[-1]
        moment_day = moment.tz_convert(EASTERN).date()
        latest_session = calendar.session(moment_day)
        required = moment_day if latest_session and moment >= pd.Timestamp(latest_session.close) else calendar.previous_trading_day(moment_day)
        if last_day < required:
            report.add(ERROR, "stale", f"newest daily bar {last_day}, expected at least {required}")

    return report


def check(bars, symbol, timeframe, as_of=None):
    """Validate, log, and raise DataQualityError on errors when blocking is on."""
    if not RULES["enabled"]:
        return None
    report = validate_bars(bars, symbol, timeframe, as_of)
    if report.errors:
        log.error("Data quality %s", report.summary())
        if RULES["block_on_error"]:
            raise DataQualityError(report)
    elif report.warnings:
        log.warning("Data quality %s", report.summary())
    else:
        log.debug("Data quality %s", report.summary())
    return report


def main():
    from data.bar_cache import BarCache, CacheKey
    from data.multi_timeframe import MultiTimeframeDataEngine, resolve_adjustment, resolve_feed

    history = CONFIG["history"]
    feed, _ = resolve_feed("historical")
    adjustment = resolve_adjustment("historical")
    cache = BarCache()
    rows = []
    for timeframe in ("1D", "15Min", "5Min", "1Min"):
        for symbol in history["symbols"]:
            bars, meta = cache.load(CacheKey(symbol, timeframe, feed.value, adjustment.value))
            if bars is None:
                rows.append({"symbol": symbol, "timeframe": timeframe, "rows": 0, "status": "NOT CACHED", "issues": ""})
                continue
            if timeframe != "1D":
                bars = MultiTimeframeDataEngine.filter_regular_session(bars)
            report = validate_bars(bars, symbol, timeframe, as_of=meta["coverage_end"])
            status = "ERROR" if report.errors else "WARN" if report.warnings else "OK"
            rows.append({"symbol": symbol, "timeframe": timeframe, "rows": report.rows, "status": status,
                         "issues": " | ".join(f"{i.severity} {i.check}: {i.detail}" for i in report.issues)})
            if report.issues:
                (log.error if report.errors else log.warning)(report.summary())

    frame = pd.DataFrame(rows)
    report_dir = project_path(RULES["report_dir"])
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"quality_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.csv"
    frame.to_csv(path, index=False)
    log.info("")
    log.info("DATA QUALITY")
    for timeframe, part in frame.groupby("timeframe", sort=False):
        counts = part["status"].value_counts()
        log.info(f"{timeframe:5} | OK {counts.get('OK', 0):>2} | WARN {counts.get('WARN', 0):>2} | "
                 f"ERROR {counts.get('ERROR', 0):>2} | not cached {counts.get('NOT CACHED', 0)}")
    log.info(f"Full report: {path}")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "validate")
