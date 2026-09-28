import pandas as pd
import pytest

import data.validate as validate
from data.validate import DataQualityError, validate_bars
from tests.conftest import load_bars


@pytest.fixture
def five():
    return load_bars("bars_5min_rth.csv")


def _as_of_after(bars, step="5min"):
    return bars.index[-1] + pd.Timedelta(step) + pd.Timedelta("1h")


def checks(report, severity=None):
    return {i.check for i in report.issues if severity is None or i.severity == severity}


def test_clean_fixture_passes(five):
    report = validate_bars(five, "TEST", "5Min", as_of=_as_of_after(five))
    assert report.ok and not report.issues, report.summary()


def test_daily_fixture_passes():
    from data.market_calendar import rules_calendar

    days = rules_calendar().trading_days("2025-01-02", "2025-12-31")
    index = pd.DatetimeIndex([pd.Timestamp(d, tz="America/New_York") for d in days]).tz_convert("UTC")
    bars = pd.DataFrame({"open": 10.0, "high": 11.0, "low": 9.0, "close": 10.5, "volume": 100.0}, index=index)
    before_open = pd.Timestamp("2026-01-02 12:00", tz="UTC")
    during_session = pd.Timestamp("2026-01-02 15:00", tz="UTC")
    after_close = pd.Timestamp("2026-01-02 22:00", tz="UTC")
    assert validate_bars(bars, "TEST", "1D", as_of=before_open).ok
    assert validate_bars(bars, "TEST", "1D", as_of=during_session).ok        # today's bar may not exist yet
    late = validate_bars(bars, "TEST", "1D", as_of=after_close)              # session closed, bar still missing
    assert {"missing_sessions", "stale"} <= checks(late, "ERROR")


def test_invalid_ohlc_is_an_error(five):
    bad = five.copy()
    bad.iloc[10, bad.columns.get_loc("high")] = bad.iloc[10]["low"] - 1
    bad.iloc[20, bad.columns.get_loc("close")] = -5
    report = validate_bars(bad, "TEST", "5Min", as_of=_as_of_after(five))
    assert "invalid_ohlc" in checks(report, "ERROR")
    assert next(i for i in report.issues if i.check == "invalid_ohlc").count == 2


def test_duplicates_and_bars_outside_session_are_errors(five):
    duplicate = pd.concat([five, five.iloc[[5]]]).sort_index()
    extra = five.iloc[[0]].copy()
    extra.index = pd.DatetimeIndex([pd.Timestamp("2026-06-01 20:30", tz="UTC")])     # 16:30 ET
    report = validate_bars(pd.concat([duplicate, extra]).sort_index(), "TEST", "5Min", as_of=_as_of_after(five))
    assert {"duplicates", "outside_session"} <= checks(report, "ERROR")


def test_missing_trading_day_is_an_error(five):
    eastern = five.index.tz_convert("America/New_York")
    day = sorted(set(eastern.date))[5]
    report = validate_bars(five[eastern.date != day], "TEST", "5Min", as_of=_as_of_after(five))
    assert "missing_sessions" in checks(report, "ERROR")


def test_stale_data_is_an_error(five):
    as_of = five.index[-1] + pd.Timedelta(days=3)       # several sessions later, no new bars
    assert "stale" in checks(validate_bars(five, "TEST", "5Min", as_of=as_of), "ERROR")


def test_intraday_not_stale_during_quiet_weekend(five):
    friday_evening = pd.Timestamp("2026-06-26 23:00", tz="UTC")
    bars = five[five.index < pd.Timestamp("2026-06-27", tz="UTC")]
    assert "stale" not in checks(validate_bars(bars, "TEST", "5Min", as_of=friday_evening + pd.Timedelta(days=1)))


def test_sparse_session_zero_volume_jump_and_vwap_are_warnings(five):
    bars = five.copy()
    eastern = bars.index.tz_convert("America/New_York")
    day = sorted(set(eastern.date))[8]
    sparse_mask = (eastern.date == day) & (eastern.hour >= 10)
    bars = bars[~sparse_mask]
    bars.iloc[:100, bars.columns.get_loc("volume")] = 0
    bars.iloc[300, bars.columns.get_loc("close")] *= 1.3
    bars.iloc[300, bars.columns.get_loc("high")] = bars.iloc[300]["close"]
    bars.iloc[400, bars.columns.get_loc("vwap")] = bars.iloc[400]["high"] * 1.05
    report = validate_bars(bars, "TEST", "5Min", as_of=_as_of_after(five))
    assert report.ok
    assert {"sparse_sessions", "zero_volume", "price_jump", "vwap_outside_range"} <= checks(report, "WARN")


def test_check_blocks_bad_data(five, monkeypatch):
    bad = five.copy()
    bad.iloc[3, bad.columns.get_loc("low")] = bad.iloc[3]["high"] * 2
    with pytest.raises(DataQualityError, match="invalid_ohlc"):
        validate.check(bad, "TEST", "5Min", as_of=_as_of_after(five))
    monkeypatch.setattr(validate, "RULES", {**validate.RULES, "block_on_error": False})
    assert not validate.check(bad, "TEST", "5Min", as_of=_as_of_after(five)).ok


class _Client:
    def __init__(self, bars):
        self.bars = bars

    def get_stock_bars(self, request):
        frame = self.bars.copy()
        frame["symbol"] = request.symbol_or_symbols
        return type("Bars", (), {"df": frame.reset_index().set_index(["symbol", "timestamp"])})()


def test_engine_stops_on_corrupt_download(five, monkeypatch):
    import data.multi_timeframe as mtf

    bad = five.copy()
    bad.iloc[50, bad.columns.get_loc("high")] = 0.01
    end = five.index[-1] + pd.Timedelta("5min")
    monkeypatch.setattr(mtf, "resolve_feed", lambda mode: (mtf.FEEDS["sip"], end.to_pydatetime()))
    engine = mtf.MultiTimeframeDataEngine.__new__(mtf.MultiTimeframeDataEngine)
    engine.client, engine.cache = _Client(bad), None
    with pytest.raises(DataQualityError):
        engine.fetch_bars("TEST", "5Min", days=40, mode="historical")
    engine.client = _Client(five)
    assert len(engine.fetch_bars("TEST", "5Min", days=40, mode="historical")) == len(five)


def test_overnight_gap_at_the_open_is_not_a_bad_tick(five):
    bars = five.copy()
    eastern = bars.index.tz_convert("America/New_York")
    later = eastern.date >= sorted(set(eastern.date))[10]
    bars.loc[later, ["open", "high", "low", "close", "vwap"]] *= 1.25      # earnings gap: every later bar is 25% higher
    first_bar = bars.index[later][0]
    bars.loc[first_bar, "open"] = five.loc[first_bar, "open"] * 1.25
    report = validate_bars(bars, "TEST", "5Min", as_of=_as_of_after(five))
    assert "price_jump" not in checks(report)


# ---------------------------------------------------------------- known vendor gaps

def test_a_documented_gap_warns_instead_of_failing(monkeypatch):
    """Retrying cannot conjure bars the vendor never published.

    Before this existed, five series failed the quality check on the same date
    every run, were retried five times each with a minute between, and an hour
    of a download went on re-fetching data that was already on disk.
    """
    import datetime

    import data.validate as validate

    monkeypatch.setattr(validate, "RULES", {**validate.RULES, "known_gaps": [
        {"date": "2022-03-08", "symbols": ["jnj"], "note": "vendor hole"}]})
    assert validate.is_known_gap("JNJ", datetime.date(2022, 3, 8))
    assert validate.is_known_gap("jnj", datetime.date(2022, 3, 8))     # case is not the point


def test_the_excuse_names_exactly_what_it_excuses(monkeypatch):
    # A blanket tolerance would silence the check that catches a broken
    # download, which is the thing it is for.
    import datetime

    import data.validate as validate

    monkeypatch.setattr(validate, "RULES", {**validate.RULES, "known_gaps": [
        {"date": "2022-03-08", "symbols": ["JNJ"], "note": "vendor hole"}]})
    assert not validate.is_known_gap("AAPL", datetime.date(2022, 3, 8))   # another symbol
    assert not validate.is_known_gap("JNJ", datetime.date(2022, 3, 9))    # another day


def test_with_no_list_nothing_is_excused(monkeypatch):
    import datetime

    import data.validate as validate

    monkeypatch.setattr(validate, "RULES", {k: v for k, v in validate.RULES.items() if k != "known_gaps"})
    assert validate.known_gaps() == set()
    assert not validate.is_known_gap("JNJ", datetime.date(2022, 3, 8))


def test_a_quality_verdict_is_not_retried(monkeypatch):
    """A bad download is retried; absent data is not."""
    import pandas as pd

    import data.history as history
    from data.validate import ERROR, DataQualityError, Issue, QualityReport

    attempts = {"quality": 0, "network": 0}

    class Engine:
        def fetch_bars(self, symbol, timeframe, **kwargs):
            if symbol == "GAPPY":
                attempts["quality"] += 1
                report = QualityReport(symbol, timeframe, rows=0,
                                       issues=[Issue(ERROR, "missing_sessions",
                                                     "1 trading day without bars")])
                raise DataQualityError(report)
            attempts["network"] += 1
            if attempts["network"] < 3:
                raise TimeoutError("the network, which retrying can fix")
            return pd.DataFrame({"close": [1.0]})

    waited = []
    rows = history.download_history(Engine(), ["GAPPY", "FLAKY"], ["5Min"], sleep=waited.append)
    assert attempts["quality"] == 1, "a quality verdict was retried"
    assert attempts["network"] == 3, "a timeout was not retried"
    assert list(rows["status"]) == ["failed", "ok"]
    assert len(waited) == 2, "waited between retries only for the retryable one"
