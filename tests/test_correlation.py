"""Two positions in names that move together are not two positions."""
import json

import numpy as np
import pandas as pd
import pytest

import analysis.correlation as correlation
import analysis.market_regime as market_regime
from analysis.correlation import (HIGH, LOW, NORMAL, UNKNOWN, average_correlation, build_correlation,
                                  closest_pairs, clusters, log_returns, matrix, state,
                                  symbol_correlation)
from core.config import CONFIG

CONF = CONFIG["correlation"]
WINDOW = CONF["window_sessions"]
AFTER_CLOSE = pd.Timestamp("2026-09-16 21:00", tz="UTC")
MID_SESSION = pd.Timestamp("2026-09-16 15:00", tz="UTC")


def prices(returns, start=100.0, end="2026-09-16"):
    """A price series with exactly these daily log returns."""
    values = [start]
    for step in returns:
        values.append(values[-1] * np.exp(step))
    dates = pd.bdate_range(end=pd.Timestamp(end), periods=len(values))
    return pd.Series(values, index=dates.tz_localize("America/New_York").tz_convert("UTC"))


def noise(count=120, seed=0, scale=0.01):
    return list(np.random.default_rng(seed).normal(0, scale, count))


def frame_of(series):
    return pd.DataFrame({"open": series, "high": series, "low": series,
                         "close": series, "volume": 1.0}, index=series.index)


# ---------------------------------------------------------------- returns

def test_returns_are_logarithmic_and_start_a_day_late():
    series = prices([0.0, 0.1, -0.1])
    returns = log_returns(series)
    assert len(returns) == 3 and returns.iloc[1] == pytest.approx(0.1)


def test_a_single_price_has_no_return():
    assert log_returns(prices([])) is None
    assert log_returns(None) is None


# ---------------------------------------------------------------- the matrix

def test_a_series_correlated_with_itself_is_one():
    steps = noise()
    values = matrix({"A": prices(steps), "B": prices(steps, start=50.0)})
    assert values.loc["A", "B"] == pytest.approx(1.0)


def test_a_mirror_image_is_minus_one():
    steps = noise()
    values = matrix({"A": prices(steps), "B": prices([-step for step in steps])})
    assert values.loc["A", "B"] == pytest.approx(-1.0)


def test_independent_series_are_near_zero():
    values = matrix({"A": prices(noise(seed=1)), "B": prices(noise(seed=2))})
    assert abs(values.loc["A", "B"]) < 0.3


def test_a_pair_without_enough_shared_history_is_unmeasured_not_uncorrelated():
    """The assumption that would understate risk."""
    long_ = prices(noise(120, seed=1))
    short = prices(noise(CONF["min_sessions"] - 5, seed=2))
    values = matrix({"A": long_, "B": short})
    assert pd.isna(values.loc["A", "B"])


def test_only_the_recent_window_counts():
    """Correlated a year ago, opposite lately: the recent window is what is reported."""
    steps = noise(200, seed=3)
    together = steps[:-WINDOW] + steps[-WINDOW:]
    opposed = steps[:-WINDOW] + [-step for step in steps[-WINDOW:]]
    values = matrix({"A": prices(together), "B": prices(opposed)})
    assert values.loc["A", "B"] < -0.9


def test_fewer_than_two_names_is_no_matrix():
    assert matrix({"A": prices(noise())}) is None
    assert matrix({}) is None


# ---------------------------------------------------------------- the average

def test_the_average_is_over_pairs_not_over_the_whole_grid():
    """Each pair once, and never the 1.0 a name has with itself."""
    values = pd.DataFrame([[1.0, 0.4], [0.4, 1.0]], index=["A", "B"], columns=["A", "B"])
    assert average_correlation(values) == 0.4


def test_the_average_ignores_pairs_that_could_not_be_measured():
    values = pd.DataFrame([[1.0, 0.6, np.nan], [0.6, 1.0, np.nan], [np.nan, np.nan, 1.0]],
                          index=list("ABC"), columns=list("ABC"))
    assert average_correlation(values) == 0.6


def test_nothing_measurable_is_no_average():
    assert average_correlation(None) is None


@pytest.mark.parametrize("average, expected", [
    (0.0, LOW), (CONF["market_thresholds"]["low"], LOW),
    (CONF["market_thresholds"]["low"] + 0.01, NORMAL),
    (CONF["market_thresholds"]["high"] - 0.01, NORMAL),
    (CONF["market_thresholds"]["high"], HIGH), (0.99, HIGH), (None, UNKNOWN),
])
def test_the_market_state_is_named_from_the_average(average, expected):
    assert state(average) == expected


# ---------------------------------------------------------------- clusters

def grid(values, names):
    return pd.DataFrame(values, index=list(names), columns=list(names))


def test_names_linked_above_the_threshold_are_one_group():
    values = grid([[1.0, 0.9], [0.9, 1.0]], "AB")
    assert clusters(values, 0.75) == [["A", "B"]]


def test_a_chain_counts_as_one_group():
    """A moves with B and B with C, so all three are sized as one -- conservative on purpose."""
    values = grid([[1.0, 0.9, 0.1], [0.9, 1.0, 0.9], [0.1, 0.9, 1.0]], "ABC")
    assert clusters(values, 0.75) == [["A", "B", "C"]]


def test_a_link_below_the_threshold_joins_nothing():
    values = grid([[1.0, 0.5], [0.5, 1.0]], "AB")
    assert clusters(values, 0.75) == []


def test_separate_groups_stay_separate_and_come_out_largest_first():
    values = grid([[1.0, 0.9, 0.9, 0.0, 0.0],
                   [0.9, 1.0, 0.9, 0.0, 0.0],
                   [0.9, 0.9, 1.0, 0.0, 0.0],
                   [0.0, 0.0, 0.0, 1.0, 0.8],
                   [0.0, 0.0, 0.0, 0.8, 1.0]], "ABCDE")
    assert clusters(values, 0.75) == [["A", "B", "C"], ["D", "E"]]


def test_an_unmeasured_pair_never_joins_a_group():
    values = grid([[1.0, np.nan], [np.nan, 1.0]], "AB")
    assert clusters(values, 0.75) == []


# ---------------------------------------------------------------- pairs and names

def test_the_closest_pairs_come_out_strongest_first_and_once_each():
    values = grid([[1.0, 0.9, 0.2], [0.9, 1.0, 0.5], [0.2, 0.5, 1.0]], "ABC")
    pairs = closest_pairs(values, 3)
    assert [pair["correlation"] for pair in pairs] == [0.9, 0.5, 0.2]
    assert pairs[0]["pair"] == ["A", "B"]


def test_a_name_is_never_correlated_with_itself_in_the_per_name_average():
    values = grid([[1.0, 0.4], [0.4, 1.0]], "AB")
    assert symbol_correlation(values) == {"A": 0.4, "B": 0.4}


# ---------------------------------------------------------------- the reading

def universe():
    return {"A": prices(noise(120, seed=1)), "B": prices(noise(120, seed=2)),
            "C": prices(noise(120, seed=3))}


def test_the_reading_carries_the_matrix_the_window_and_the_state():
    reading = build_correlation(universe())
    assert set(reading["correlation_symbols"]) == {"A", "B", "C"}
    assert len(reading["correlation_matrix"]["A"]) == 3
    assert reading["correlation_window_sessions"] == WINDOW
    assert reading["correlation_state"] in (LOW, NORMAL, HIGH)


def test_nothing_to_correlate_still_returns_the_shape():
    reading = build_correlation({})
    assert reading["average_correlation"] is None and reading["correlation_state"] == UNKNOWN
    assert reading["correlation_matrix"] == {} and reading["correlation_clusters"] == []


def test_the_reading_is_plain_json_so_the_matrix_can_be_stored():
    reading = build_correlation(universe())
    assert json.loads(json.dumps(reading)) == reading


# ---------------------------------------------------------------- fetching

class Engine:
    def __init__(self, bars, errors=None):
        self.bars, self.errors, self.calls = bars, errors or {}, []

    def fetch_bars_many(self, symbols, timeframe, days, mode="live"):
        self.calls.append((tuple(symbols), timeframe, days, mode))
        return {s: self.bars[s] for s in symbols if s in self.bars}, self.errors


def test_the_whole_universe_is_asked_for_in_one_request():
    engine = Engine({})
    correlation.analyze_correlation(AFTER_CLOSE, engine)
    requested, timeframe, days, mode = engine.calls[0]
    assert set(requested) == set(correlation.UNIVERSE)
    assert (timeframe, days, mode) == ("1D", CONF["lookback_days"], "historical")


def test_a_session_that_has_not_closed_is_not_correlated():
    steps = noise(120, seed=5)
    engine = Engine({"A": frame_of(prices(steps)), "B": frame_of(prices(steps))})
    during = correlation.analyze_correlation(MID_SESSION, engine, symbols=["A", "B"])
    after = correlation.analyze_correlation(AFTER_CLOSE, engine, symbols=["A", "B"])
    assert during["average_correlation"] == pytest.approx(1.0)
    assert after["average_correlation"] == pytest.approx(1.0)


def test_one_missing_symbol_does_not_stop_the_rest():
    steps = noise(120, seed=6)
    engine = Engine({"A": frame_of(prices(steps)), "B": frame_of(prices(steps))},
                    errors={"C": ValueError("no data")})
    reading = correlation.analyze_correlation(AFTER_CLOSE, engine, symbols=["A", "B", "C"])
    assert reading["correlation_symbols"] == ["A", "B"]


# ---------------------------------------------------------------- in the regime

def assets():
    return {"SPY": {"bias": "BULLISH", "score": 40.0, "trend": "BULLISH", "momentum": "BULLISH",
                    "volatility_regime": "NORMAL", "complete_bar_timestamp": AFTER_CLOSE}}


def together():
    steps = noise(120, seed=7)
    return build_correlation({"A": prices(steps), "B": prices(steps), "C": prices(steps)})


def test_the_regime_carries_the_matrix_and_says_so():
    regime = market_regime.build_market_regime(assets(), None, None, None, None, together())
    assert regime["average_correlation"] == pytest.approx(1.0)
    assert regime["correlation_clusters"] == [["A", "B", "C"]]
    assert "correlation of 3 names" in regime["data_sources"]


def test_correlation_is_reported_but_does_not_move_the_regime_label_yet():
    apart = build_correlation(universe())
    assert market_regime.build_market_regime(assets(), None, None, None, None, apart)["market_regime"] == \
           market_regime.build_market_regime(assets(), None, None, None, None, together())["market_regime"]


def test_a_regime_without_a_correlation_reading_still_works():
    regime = market_regime.build_market_regime(assets())
    assert regime["correlation_state"] == UNKNOWN and "correlation of" not in regime["data_sources"]


# ---------------------------------------------------------------- stored daily

def stored(db):
    from db import journal

    run = journal.start_run(db, "test", started_at=AFTER_CLOSE)
    regime = market_regime.build_market_regime(assets(), None, None, None, None, together())
    return journal.record_regime(db, run, regime, as_of=AFTER_CLOSE)


@pytest.fixture
def db():
    from db.database import connect, migrate

    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


def test_the_daily_matrix_is_written_into_the_record(db):
    stored(db)
    inputs = json.loads(db.execute("SELECT inputs FROM regimes WHERE scope = 'market'").fetchone()["inputs"])
    assert inputs["correlation_matrix"]["A"]["B"] == pytest.approx(1.0)
    assert inputs["correlation_window_sessions"] == WINDOW


def test_each_name_gets_a_row_saying_whether_it_moves_with_others(db):
    rows = stored(db)
    assert rows == 1 + 3                                   # the market row, plus one per name
    row = db.execute("SELECT * FROM regimes WHERE scope = 'symbol' AND key = 'A'").fetchone()
    assert row["label"] == "GROUPED" and row["score"] == pytest.approx(100.0)
    assert json.loads(row["inputs"])["group"] == ["A", "B", "C"]


def test_a_name_that_moves_alone_says_so(db):
    from db import journal

    run = journal.start_run(db, "test", started_at=AFTER_CLOSE)
    regime = market_regime.build_market_regime(assets(), None, None, None, None,
                                               build_correlation(universe()))
    journal.record_regime(db, run, regime, as_of=AFTER_CLOSE)
    labels = {row["key"]: row["label"]
              for row in db.execute("SELECT * FROM regimes WHERE scope = 'symbol'")}
    assert set(labels.values()) == {"ALONE"}
