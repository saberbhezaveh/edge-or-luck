"""What kind of day it is -- a different question from which way the market has been going."""
import json

import pandas as pd
import pytest

import analysis.intraday_regime as intraday
from analysis.intraday_regime import (ABOVE, BELOW, GAP_DOWN, GAP_UP, INSIDE, NO_GAP, RANGE,
                                      REVERSAL, TREND_DOWN, TREND_UP, UNKNOWN,
                                      build_intraday_regime, day_shape, gap, intraday_breadth,
                                      opening_range, previous_close, session_bars)
from core.config import CONFIG
from db import journal
from db.database import connect, migrate

CONF = CONFIG["regime"]["intraday"]
OPEN_MINUTES = CONF["opening_minutes"]
OPEN = pd.Timestamp("2026-09-16 13:30", tz="UTC")        # 09:30 ET
CLOSE = pd.Timestamp("2026-09-16 20:00", tz="UTC")       # 16:00 ET


def bars(prices, start=OPEN, minutes=5, highs=None, lows=None):
    index = pd.date_range(start, periods=len(prices), freq=f"{minutes}min", tz="UTC")
    closes = pd.Series([float(p) for p in prices], index=index)
    return pd.DataFrame({
        "open": closes.shift(1).fillna(closes.iloc[0]),
        "high": closes if highs is None else pd.Series([float(h) for h in highs], index=index),
        "low": closes if lows is None else pd.Series([float(l) for l in lows], index=index),
        "close": closes, "volume": 1.0}, index=index)


def session(shape, yesterday=None):
    """A full session of 5-minute bars, optionally preceded by a previous day."""
    today = bars(shape)
    if yesterday is None:
        return today
    before = bars(yesterday, start=OPEN - pd.Timedelta(days=1))
    return pd.concat([before, today])


# The opening hour, oscillating between 99 and 100 so the range has a width.
OPENING_HOUR = ([99.5, 100.0, 99.0] * OPEN_MINUTES)[:OPEN_MINUTES // 5]


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


# ---------------------------------------------------------------- the session

def test_only_todays_bars_are_the_session():
    frame = session([100.0] * 20, yesterday=[90.0] * 20)
    today = session_bars(frame, CLOSE)
    assert len(today) == 20 and float(today["close"].iloc[0]) == 100.0


def test_yesterdays_last_price_comes_from_the_same_frame():
    frame = session([100.0] * 20, yesterday=[90.0, 91.0, 92.0])
    assert previous_close(frame, CLOSE) == 92.0


def test_with_no_previous_day_there_is_no_previous_close():
    assert previous_close(session([100.0] * 20), CLOSE) is None


def test_a_naive_moment_is_refused():
    with pytest.raises(ValueError, match="naive"):
        session_bars(session([100.0] * 20), pd.Timestamp("2026-09-16 20:00"))


# ---------------------------------------------------------------- too early to say

def test_before_the_day_has_shown_itself_the_answer_is_unknown():
    """Not a failure: a label invented at 09:35 is noise sold as information."""
    reading = build_intraday_regime(session([100.0] * 4), OPEN + pd.Timedelta(minutes=25))
    assert reading["day_type"] == UNKNOWN
    assert "has not shown itself" in reading["day_reason"]
    assert reading["session_minutes"] == pytest.approx(25.0, abs=5)


def test_with_no_bars_at_all_there_is_no_day():
    assert build_intraday_regime(None, CLOSE)["day_type"] == UNKNOWN
    assert build_intraday_regime(pd.DataFrame(), CLOSE)["day_type"] == UNKNOWN


# ---------------------------------------------------------------- the opening range

def test_the_opening_range_is_the_first_hour():
    frame = bars([100.0, 101.0, 99.0] + [200.0] * 20)
    window = opening_range(frame)
    assert window["bars"] == OPEN_MINUTES // 5
    assert window["low"] == 99.0


# ---------------------------------------------------------------- the shape of the day

def shape_of(after, opening=None):
    frame = bars(OPENING_HOUR + list(after))
    return day_shape(frame, opening or {"high": 100.0, "low": 99.0, "bars": 12})


def test_leaving_the_range_upward_and_staying_is_a_trend_day_up():
    result = shape_of([101.0, 102.0, 103.0])
    assert result["day_type"] == TREND_UP and result["position"] == ABOVE
    assert result["broke_up"] and not result["broke_down"]


def test_leaving_the_range_downward_and_staying_is_a_trend_day_down():
    result = shape_of([98.0, 97.0, 96.0])
    assert result["day_type"] == TREND_DOWN and result["position"] == BELOW


def test_never_leaving_the_range_is_a_range_day():
    result = shape_of([99.5, 99.8, 99.2])
    assert result["day_type"] == RANGE and result["position"] == INSIDE
    assert not result["broke_up"] and not result["broke_down"]


def test_one_bar_poking_out_is_not_a_trend_day():
    """A break counts only past `trend_excursion` range widths."""
    barely = 100.0 + CONF["trend_excursion"] * 1.0 * 0.5      # half of what is required
    assert shape_of([barely, 99.5])["day_type"] == RANGE


def test_breaking_one_side_and_coming_back_is_a_failed_break_not_a_trend():
    result = shape_of([102.0, 103.0, 99.5])
    assert result["broke_up"] and result["position"] == INSIDE
    assert result["day_type"] == RANGE


def test_breaking_both_sides_is_a_reversal_day():
    result = shape_of([102.0, 103.0, 98.0, 96.0])
    assert result["day_type"] == REVERSAL
    assert result["broke_up"] and result["broke_down"]


def test_a_range_with_no_width_cannot_name_a_day():
    assert shape_of([101.0], opening={"high": 100.0, "low": 100.0, "bars": 12})["day_type"] == UNKNOWN


def test_the_excursion_says_how_far_beyond_in_range_widths():
    result = shape_of([102.0], opening={"high": 100.0, "low": 98.0, "bars": 12})
    assert result["excursion_widths"] == pytest.approx(1.0)


# ---------------------------------------------------------------- the gap

@pytest.mark.parametrize("open_price, expected", [
    (101.0, GAP_UP), (99.0, GAP_DOWN), (100.05, NO_GAP), (100.0, NO_GAP),
])
def test_the_gap_is_measured_against_yesterdays_close(open_price, expected):
    assert gap(open_price, 100.0)["gap_state"] == expected


def test_without_yesterday_there_is_no_gap():
    assert gap(100.0, None)["gap_state"] == UNKNOWN
    assert gap(None, 100.0)["gap_pct"] is None


def test_a_gap_smaller_than_the_threshold_is_not_a_gap():
    just_under = 100.0 * (1 + (CONF["gap_flat_pct"] - 0.01) / 100.0)
    assert gap(just_under, 100.0)["gap_state"] == NO_GAP


# ---------------------------------------------------------------- intraday breadth

def test_breadth_counts_members_up_against_yesterdays_close():
    up = session([101.0] * 20, yesterday=[100.0] * 5)
    down = session([99.0] * 20, yesterday=[100.0] * 5)
    counts = intraday_breadth({"A": up, "B": up, "C": down}, CLOSE)
    assert counts["intraday_up_pct"] == pytest.approx(66.67, abs=0.01)
    assert counts["intraday_members"] == 3


def test_a_member_without_a_previous_close_is_not_counted():
    counts = intraday_breadth({"A": session([101.0] * 20)}, CLOSE)
    assert counts["intraday_members"] == 0 and counts["intraday_up_pct"] is None


def test_breadth_is_optional_because_one_symbol_should_not_fetch_a_universe():
    reading = build_intraday_regime(session(OPENING_HOUR + [102.0] * 5), CLOSE)
    assert reading["day_type"] != UNKNOWN and reading["intraday_members"] == 0


# ---------------------------------------------------------------- the whole reading

def full_day(after=(102.0, 103.0, 104.0)):
    return session(OPENING_HOUR + list(after), yesterday=[99.0] * 5)


def test_the_reading_explains_itself():
    reading = build_intraday_regime(full_day(), CLOSE)
    assert reading["day_type"] == TREND_UP
    assert "trend day up" in reading["day_reason"] and "opened +0.51%" in reading["day_reason"]


def test_the_reading_is_plain_json_so_it_can_be_stored():
    reading = build_intraday_regime(full_day(), CLOSE)
    assert json.loads(json.dumps(reading)) == reading


def test_the_day_type_can_change_as_the_day_goes_on():
    """The same session is a trend day at noon and a reversal by the close."""
    frame = session(OPENING_HOUR + [102.0, 103.0] + [97.0, 96.0])
    midday = frame.index[len(OPENING_HOUR) + 1] + pd.Timedelta(minutes=5)
    assert build_intraday_regime(frame, midday)["day_type"] == TREND_UP
    assert build_intraday_regime(frame, CLOSE)["day_type"] == REVERSAL


# ---------------------------------------------------------------- fetching

class Engine:
    def __init__(self, frames, errors=None):
        self.frames, self.errors, self.calls = frames, errors or {}, []

    def fetch_bars_many(self, symbols, timeframe, days, mode="live"):
        self.calls.append((tuple(symbols), timeframe, days, mode))
        return {s: self.frames[s] for s in symbols if s in self.frames}, self.errors


def test_the_proxy_is_asked_for_at_the_configured_timeframe():
    engine = Engine({CONF["proxy"]: full_day()})
    intraday.analyze_intraday_regime(CLOSE, engine)
    requested, timeframe, days, mode = engine.calls[0]
    assert requested == (CONF["proxy"],)
    assert (timeframe, days, mode) == (CONF["timeframe"], CONF["lookback_days"], "historical")


def test_without_the_proxy_the_day_cannot_be_read():
    assert intraday.analyze_intraday_regime(CLOSE, Engine({}))["day_type"] == UNKNOWN


def test_members_are_fetched_in_the_same_request_when_asked_for():
    engine = Engine({CONF["proxy"]: full_day(), "AAPL": full_day()})
    reading = intraday.analyze_intraday_regime(CLOSE, engine, members=["AAPL"])
    assert set(engine.calls[0][0]) == {CONF["proxy"], "AAPL"}
    assert reading["intraday_members"] == 1


# ---------------------------------------------------------------- on every decision

def test_the_shape_of_the_day_is_recorded_with_its_own_clock(db):
    run = journal.start_run(db, "test", started_at=CLOSE)
    reading = build_intraday_regime(full_day(), CLOSE)
    regime_id = journal.record_intraday_regime(db, run, reading, as_of=CLOSE)
    row = db.execute("SELECT * FROM regimes WHERE id = ?", (regime_id,)).fetchone()
    assert row["scope"] == "intraday" and row["label"] == TREND_UP
    assert json.loads(row["inputs"])["opening_range_high"] is not None


def test_every_decision_points_at_the_day_it_was_made_in(db):
    """The criterion: an intraday decision carries the kind of day it belongs to."""
    run = journal.start_run(db, "test", started_at=CLOSE)
    regime_id = journal.record_intraday_regime(db, run, build_intraday_regime(full_day(), CLOSE),
                                               as_of=CLOSE)
    plan = {"action": "WAIT", "candidate_direction": "LONG", "setup": None, "reasons": [],
            "mtf": {}, "last_close": 100.0}
    decision_id, _ = journal.record_plan(db, run, "AAPL", plan, decided_at=CLOSE, regime_id=regime_id)
    row = db.execute(
        "SELECT d.id, r.label, r.scope FROM decisions d JOIN regimes r ON r.id = d.regime_id"
        " WHERE d.id = ?", (decision_id,)).fetchone()
    assert row["scope"] == "intraday" and row["label"] == TREND_UP


def test_a_decision_without_a_day_is_still_allowed(db):
    run = journal.start_run(db, "test", started_at=CLOSE)
    plan = {"action": "WAIT", "candidate_direction": "LONG", "setup": None, "reasons": [],
            "mtf": {}, "last_close": 100.0}
    decision_id, _ = journal.record_plan(db, run, "AAPL", plan, decided_at=CLOSE)
    assert db.execute("SELECT regime_id FROM decisions WHERE id = ?",
                      (decision_id,)).fetchone()["regime_id"] is None


def test_the_score_centres_intraday_breadth_on_zero(db):
    run = journal.start_run(db, "test", started_at=CLOSE)
    for share, expected in ((100.0, 100.0), (50.0, 0.0), (0.0, -100.0)):
        regime_id = journal.record_intraday_regime(
            db, run, {"day_type": RANGE, "intraday_up_pct": share}, as_of=CLOSE)
        assert db.execute("SELECT score FROM regimes WHERE id = ?",
                          (regime_id,)).fetchone()["score"] == pytest.approx(expected)


# --- the session is the one `at` is in, not the one the last bar was in ------

def _friday_session():
    """A full Friday of 5Min bars, 09:30 to 16:00 New York."""
    index = pd.date_range("2026-09-25 13:30", "2026-09-25 19:55", freq="5min", tz="UTC")
    return pd.DataFrame({"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5,
                         "volume": 1_000.0}, index=index)


def test_before_the_first_bar_closes_there_is_no_session_yet():
    """The bug this replaced: the day came from the last completed bar, so at
    09:31 on Monday the last bar was Friday's and the reading came back with a
    full session elapsed and yesterday's shape -- which silently disarmed the
    "the day has not shown itself yet" guard in the minutes it exists for."""
    monday_open = pd.Timestamp("2026-09-28 13:31", tz="UTC")
    assert session_bars(_friday_session(), monday_open) is None


def test_a_day_that_is_not_a_session_has_no_bars_of_its_own():
    saturday = pd.Timestamp("2026-09-26 15:00", tz="UTC")
    assert session_bars(_friday_session(), saturday) is None


def test_the_reading_is_unknown_when_today_has_no_bars():
    monday_open = pd.Timestamp("2026-09-28 13:31", tz="UTC")
    reading = build_intraday_regime(_friday_session(), monday_open)
    assert reading["day_type"] == "UNKNOWN"


def test_during_a_session_its_own_bars_are_used():
    at = pd.Timestamp("2026-09-25 17:00", tz="UTC")
    bars = session_bars(_friday_session(), at)
    assert bars is not None
    assert bars.index[0] == pd.Timestamp("2026-09-25 13:30", tz="UTC")
    assert bars.index[-1] <= at
