"""How many names are doing well -- counted, never weighted, and never guessed."""
import json
import sqlite3

import pandas as pd
import pytest

import analysis.breadth as breadth
import analysis.market_regime as market_regime
from analysis.breadth import (NARROWING, STEADY, UNKNOWN, WIDENING, above_average, advance_decline,
                              advance_decline_line, breadth_trend, build_breadth)
from core.config import CONFIG
from data.multi_timeframe import completed_bars
from db import journal
from db.database import connect, migrate

BREADTH = CONFIG["breadth"]
AFTER_CLOSE = pd.Timestamp("2026-09-16 21:00", tz="UTC")
MID_SESSION = pd.Timestamp("2026-09-16 15:00", tz="UTC")


def closes(values, end="2026-09-16"):
    dates = pd.bdate_range(end=pd.Timestamp(end), periods=len(values))
    return pd.Series([float(value) for value in values], index=dates.tz_localize("America/New_York").tz_convert("UTC"))


def bars(values, end="2026-09-16"):
    series = closes(values, end)
    return pd.DataFrame({"open": series, "high": series, "low": series,
                         "close": series, "volume": 1.0}, index=series.index)


def rising(count=260, start=100.0, end_value=200.0):
    return closes(list(pd.Series(range(count)).map(
        lambda i: start + (end_value - start) * i / (count - 1))))


def falling(count=260):
    return rising(count, 200.0, 100.0)


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


# ---------------------------------------------------------------- counting

def test_everyone_above_their_own_average_is_a_hundred_percent():
    share, counted = above_average({"A": rising(), "B": rising()}, 50)
    assert share == 100.0 and counted == 2


def test_everyone_below_is_zero():
    assert above_average({"A": falling(), "B": falling()}, 50)[0] == 0.0


def test_the_share_is_of_the_members_counted():
    share, counted = above_average({"A": rising(), "B": falling(), "C": rising(), "D": falling()}, 50)
    assert share == 50.0 and counted == 4


def test_a_member_with_too_little_history_is_not_evidence_for_either_side():
    """Absent from the question, not counted as a 'no'."""
    share, counted = above_average({"A": rising(), "B": rising(20)}, 50)
    assert counted == 1 and share == 100.0


def test_no_one_measurable_is_no_answer():
    assert above_average({"A": rising(10)}, 50) == (None, 0)


# ---------------------------------------------------------------- advance / decline

def test_advances_and_declines_are_counted_on_the_last_closed_session():
    counts = advance_decline({"A": closes([1.0, 2.0]), "B": closes([2.0, 1.0]),
                              "C": closes([1.0, 1.0]), "D": closes([3.0, 4.0])})
    assert (counts["advancers"], counts["decliners"], counts["unchanged"]) == (2, 1, 1)
    assert counts["advance_decline_ratio"] == 2.0 and counts["members_counted"] == 4


def test_a_day_with_no_decliners_has_no_ratio_rather_than_an_infinite_one():
    assert advance_decline({"A": closes([1.0, 2.0])})["advance_decline_ratio"] is None


def test_the_line_is_the_running_total_of_net_advances():
    up, down = closes([1.0, 2.0, 3.0, 4.0]), closes([4.0, 3.0, 2.0, 1.0])
    assert advance_decline_line({"A": up, "B": up, "C": down}, 10) == 3      # (2-1) on each of 3 days
    assert advance_decline_line({}, 10) is None


# ---------------------------------------------------------------- the disagreement

@pytest.mark.parametrize("now_, before, ret, expected", [
    (40.0, 60.0, 2.0, NARROWING),      # the index rose while fewer names held up
    (60.0, 40.0, 2.0, WIDENING),
    (60.0, 40.0, -2.0, WIDENING),      # it fell but more names are holding up
    (40.0, 60.0, -2.0, STEADY),
    (50.0, 50.0, 1.0, STEADY),
    (None, 50.0, 1.0, UNKNOWN), (50.0, None, 1.0, UNKNOWN), (50.0, 50.0, None, UNKNOWN),
])
def test_an_index_rising_on_fewer_names_is_called_narrowing(now_, before, ret, expected):
    assert breadth_trend(now_, before, ret) == expected


def test_the_reading_notices_a_narrowing_market():
    """The members roll over in the last few weeks while the benchmark keeps rising."""
    import numpy as np

    rolled = list(np.linspace(100.0, 200.0, 240)) + list(np.linspace(200.0, 170.0, 20))
    members = {f"S{i}": closes(rolled) for i in range(12)}
    reading = build_breadth(members, rising())
    assert reading["above_ma50_pct"] == 0.0 and reading["breadth_change_pct"] < 0
    assert reading["benchmark_return_pct"] > 0
    assert reading["breadth_trend"] == NARROWING


# ---------------------------------------------------------------- the reading

def test_every_reading_says_which_universe_and_how_many_members():
    reading = build_breadth({f"S{i}": rising() for i in range(12)}, rising())
    assert reading["breadth_universe"] == BREADTH["universe"]
    assert reading["breadth_members"] == 12
    assert reading["breadth_as_of"] == "2026-09-16"


def test_too_few_members_is_no_reading_rather_than_a_thin_one():
    reading = build_breadth({"A": rising(), "B": rising()}, rising())
    assert reading["breadth_members"] == 2
    assert "advancers" not in reading and reading["breadth_trend"] == UNKNOWN


def test_nothing_at_all_still_returns_the_shape():
    reading = build_breadth({})
    assert reading["breadth_members"] == 0 and reading["above_ma50_pct"] is None
    assert reading["breadth_as_of"] is None


def test_the_reading_is_plain_json_so_it_can_be_stored():
    reading = build_breadth({f"S{i}": rising() for i in range(12)}, rising())
    assert json.loads(json.dumps(reading)) == reading


# ---------------------------------------------------------------- point in time

def test_a_session_that_has_not_closed_is_not_counted():
    assert len(completed_bars(bars([1.0, 2.0, 3.0]), MID_SESSION)) == 2
    assert len(completed_bars(bars([1.0, 2.0, 3.0]), AFTER_CLOSE)) == 3


def test_a_naive_moment_is_refused():
    with pytest.raises(ValueError, match="naive"):
        completed_bars(bars([1.0, 2.0]), pd.Timestamp("2026-09-16 21:00"))


def test_nothing_to_filter_is_nothing():
    assert completed_bars(None, AFTER_CLOSE) is None
    assert completed_bars(pd.DataFrame(), AFTER_CLOSE) is None


# ---------------------------------------------------------------- the universe

def test_the_members_are_stocks_from_the_research_universe_not_etfs():
    """An index fund is not a member of the market, it is a slice of it."""
    history = set(CONFIG["history"]["symbols"])
    etfs = set(CONFIG["sectors"]["etfs"]) | {"SPY", "QQQ", "IWM", "DIA"}
    members = set(BREADTH["symbols"])
    assert members <= history
    assert not (members & etfs)
    assert len(members) >= BREADTH["min_members"]


# ---------------------------------------------------------------- fetching

class Engine:
    def __init__(self, bars_by_symbol, errors=None):
        self.bars, self.errors, self.calls = bars_by_symbol, errors or {}, []

    def fetch_bars_many(self, symbols, timeframe, days, mode="live"):
        self.calls.append((tuple(symbols), timeframe, days, mode))
        return {s: self.bars[s] for s in symbols if s in self.bars}, self.errors


def frame_of(series):
    return pd.DataFrame({"open": series, "high": series, "low": series,
                         "close": series, "volume": 1.0}, index=series.index)


def test_the_benchmark_and_every_member_are_asked_for_in_one_request():
    engine = Engine({BREADTH["benchmark"]: frame_of(rising())})
    breadth.analyze_breadth(AFTER_CLOSE, engine)
    requested, timeframe, days, mode = engine.calls[0]
    assert requested[0] == BREADTH["benchmark"] and set(requested[1:]) == set(BREADTH["symbols"])
    assert (timeframe, days, mode) == ("1D", BREADTH["lookback_days"], "historical")


def test_one_missing_member_does_not_stop_the_count():
    present = dict.fromkeys(BREADTH["symbols"][:12])
    engine = Engine({BREADTH["benchmark"]: frame_of(rising()),
                     **{symbol: frame_of(rising()) for symbol in present}},
                    errors={BREADTH["symbols"][-1]: ValueError("no data")})
    assert breadth.analyze_breadth(AFTER_CLOSE, engine)["breadth_members"] == 12


# ---------------------------------------------------------------- in the regime

def assets():
    return {"SPY": {"bias": "BULLISH", "score": 40.0, "trend": "BULLISH", "momentum": "BULLISH",
                    "volatility_regime": "NORMAL", "complete_bar_timestamp": AFTER_CLOSE}}


def reading():
    return build_breadth({f"S{i}": rising() for i in range(12)}, rising())


def test_the_regime_carries_the_breadth_reading_and_says_where_it_came_from():
    regime = market_regime.build_market_regime(assets(), None, None, reading())
    assert regime["above_ma50_pct"] == 100.0 and regime["breadth_members"] == 12
    assert "breadth over 12 members" in regime["data_sources"]


def test_breadth_is_reported_but_does_not_move_the_regime_label_yet():
    narrow = build_breadth({f"S{i}": falling() for i in range(12)}, rising())
    wide = reading()
    assert narrow["above_ma50_pct"] != wide["above_ma50_pct"]
    assert market_regime.build_market_regime(assets(), None, None, narrow)["market_regime"] == \
           market_regime.build_market_regime(assets(), None, None, wide)["market_regime"]


def test_a_regime_without_a_breadth_reading_still_works():
    regime = market_regime.build_market_regime(assets())
    assert regime["breadth_members"] == 0 and "breadth over" not in regime["data_sources"]


# ---------------------------------------------------------------- stored daily

def regime_with_breadth():
    sectors = {"sectors": [{"symbol": "XLK", "sector": "Technology", "ratio": 104.5, "momentum": 2.0,
                            "relative_return_pct": 1.0, "phase": "LEADING", "sessions": 200,
                            "as_of": "2026-09-16", "rank": 1}],
               "sector_leaders": ["XLK"], "sector_laggards": ["XLK"], "sectors_as_of": "2026-09-16"}
    return market_regime.build_market_regime(assets(), None, sectors, reading())


def test_the_daily_breadth_number_is_written_into_the_record(db):
    run = journal.start_run(db, "test", started_at=AFTER_CLOSE)
    assert journal.record_regime(db, run, regime_with_breadth(), as_of=AFTER_CLOSE) == 2
    row = db.execute("SELECT * FROM regimes WHERE scope = 'market'").fetchone()
    stored = json.loads(row["inputs"])
    assert stored["above_ma50_pct"] == 100.0 and stored["breadth_members"] == 12
    assert stored["breadth_universe"] == BREADTH["universe"]
    assert row["label"] == "BULL" and row["score"] == 40.0


def test_each_sector_gets_its_own_row_so_the_record_can_be_grouped(db):
    run = journal.start_run(db, "test", started_at=AFTER_CLOSE)
    journal.record_regime(db, run, regime_with_breadth(), as_of=AFTER_CLOSE)
    row = db.execute("SELECT * FROM regimes WHERE scope = 'sector'").fetchone()
    assert row["key"] == "XLK" and row["label"] == "LEADING"
    assert row["score"] == pytest.approx(4.5)                 # the ratio, against its 100 baseline


def test_a_stored_regime_can_never_be_edited(db):
    run = journal.start_run(db, "test", started_at=AFTER_CLOSE)
    journal.record_regime(db, run, regime_with_breadth(), as_of=AFTER_CLOSE)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("UPDATE regimes SET label = 'BEAR'")


def test_two_days_are_two_snapshots_not_one_overwritten(db):
    run = journal.start_run(db, "test", started_at=AFTER_CLOSE)
    journal.record_regime(db, run, regime_with_breadth(), as_of=AFTER_CLOSE)
    journal.record_regime(db, run, regime_with_breadth(), as_of=AFTER_CLOSE + pd.Timedelta(days=1))
    assert db.execute("SELECT count(*) c FROM regimes WHERE scope = 'market'").fetchone()["c"] == 2
