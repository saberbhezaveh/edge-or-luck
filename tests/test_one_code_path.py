"""One decision path: the live call and the historical call are the same call.

The plan's criterion is that the difference between a backtest and Paper is
not in the logic, only in the execution --
the difference between a backtest and paper trading must be the bars and the
order, never the logic. That is a claim about code, so these tests are about
code: what differs between the two in reality, and what used to differ silently.

What differs in reality is that a live frame carries the bar that is still
forming and a historical frame does not. The first group holds that still: the
same bars decide the same way whether or not an unfinished bar is sitting on the
end of them.

What used to differ silently was the missing-timeframe policy -- the live path
skipped a timeframe with no complete bar and let the alignment renormalise its
weights, while both backtest paths refused the moment. The second group pins the
strict policy and proves the refusal is a CHOICE: a decision was available on
the remaining timeframes and is declined on purpose, because a decision taken on
five timeframes is not the decision this system was measured making on six.

`tests/test_call_sites.py` holds the other half, which no test here can: that
nothing but `core/decide.py` is allowed to build a plan in the first place.
"""
import pandas as pd
import pytest

from core.decide import DAILY, decide, results_at, why_not
from tests.conftest import load_bars

THREE = ("1D", "1H", "5Min")       # enough for a real plan; six would be slower, not truer


@pytest.fixture
def bars():
    return {"1D": load_bars("bars_1d_uptrend.csv"),
            "1H": load_bars("bars_1h_rth.csv"),
            "5Min": load_bars("bars_5min_rth.csv")}


@pytest.fixture
def at(bars):
    """A moment mid-session, which is when a live decision is actually taken.

    Not the end of the last session: a bar stamped exactly at the close is read
    as complete at the close (bar ends are clipped to their session's close), so
    a test that appends one there would be appending a bar that cannot exist --
    `filter_regular_session` is left-inclusive and never produces it.
    """
    return bars["5Min"].index[-50] + pd.Timedelta(minutes=5)


@pytest.fixture
def after_everything(bars):
    """Later than every bar in every frame, so "now" and this moment agree."""
    return max(frame.index[-1] for frame in bars.values()) + pd.Timedelta(days=5)


def forming(frame, stamp):
    """`frame` with one more bar on the end, the one still being built."""
    row = frame.iloc[-1:].copy()
    row.index = pd.DatetimeIndex([stamp], name=frame.index.name)
    return pd.concat([frame, row])


# ------------------------------------- the one thing that really differs: a live
# ------------------------------------- frame carries the bar still forming

def test_an_unfinished_bar_on_the_end_changes_nothing(bars, at):
    historical = decide(bars, at, timeframes=THREE)
    live = decide({**bars, "5Min": forming(bars["5Min"], at)}, at, timeframes=THREE)
    assert historical is not None
    assert live == historical


def test_an_unfinished_bar_on_every_timeframe_changes_nothing(bars, at):
    live = {name: forming(frame, at) for name, frame in bars.items()}
    assert decide(live, at, timeframes=THREE) == decide(bars, at, timeframes=THREE)


def test_a_bar_from_the_future_cannot_reach_back_into_the_decision(bars, at):
    # Not the same test: above the extra bar is in progress, here it has closed
    # but after the moment being judged. Both must be invisible.
    ahead = forming(bars["5Min"], at + pd.Timedelta(hours=3))
    assert decide({**bars, "5Min": ahead}, at, timeframes=THREE) == decide(bars, at, timeframes=THREE)


def test_asking_for_now_is_asking_for_a_moment_after_the_last_bar(bars, after_everything):
    # `at=None` means now, and these fixtures are entirely in the past, so the
    # live call and the historical call must land on the same decision. This is
    # the whole claim of the module, in one assertion.
    assert decide(bars, timeframes=THREE) == decide(bars, after_everything, timeframes=THREE)


# ------------------------------------- the policy that used to differ in silence

def test_a_timeframe_with_no_complete_bar_refuses_the_whole_moment(bars, at):
    early = bars["5Min"].index[0]          # nothing has completed yet at the first stamp
    assert results_at(bars, early, timeframes=THREE) is None
    assert decide(bars, early, timeframes=THREE) is None


def test_the_refusal_names_what_was_missing(bars, at):
    early = bars["5Min"].index[0]
    missing = why_not(bars, early, timeframes=THREE)
    assert "5Min" in missing and "1H" in missing
    assert DAILY not in missing            # the daily frame starts well before


def test_a_missing_frame_is_refused_and_not_quietly_skipped(bars, at):
    without = {name: frame for name, frame in bars.items() if name != "5Min"}
    assert decide(without, at, timeframes=THREE) is None
    assert "5Min" in why_not(without, at, timeframes=THREE)


def test_the_refusal_is_a_choice_and_not_an_inability(bars, at):
    # The old live path would have decided here, on two timeframes, with the
    # alignment renormalising the weights of the ones that showed up. It still
    # CAN -- which is exactly why refusing has to be deliberate.
    available = results_at(bars, at, timeframes=("1D", "1H"))
    assert available is not None and set(available) == {"1D", "1H"}
    assert decide(bars, at, timeframes=THREE) is not None       # with all three, it decides
    assert decide({k: v for k, v in bars.items() if k != "5Min"},
                  at, timeframes=THREE) is None                 # without one, it does not


def test_no_daily_frame_means_no_decision(bars, at):
    # Every timeframe's day-based levels come from the daily frame. Without it
    # the 52-week levels are NaN and the decision would be built on them.
    assert decide({k: v for k, v in bars.items() if k != DAILY}, at, timeframes=THREE) is None


# ------------------------------------- every timeframe gets the same day

def test_every_timeframe_is_analysed_against_the_same_daily_history(bars, at, monkeypatch):
    # The bug this guards against has already happened once: four entry points
    # dropped the daily bars, and the 52-week levels came back NaN without
    # anyone being told. One daily slice, shared by all of them.
    import analysis.mtf_technical as module

    seen = []
    real = module.analyze_timeframe

    def watch(history, timeframe=None, daily=None):
        seen.append((timeframe, None if daily is None else (len(daily), daily.index[-1])))
        return real(history, timeframe, daily=daily)

    monkeypatch.setattr(module, "analyze_timeframe", watch)
    assert results_at(bars, at, timeframes=THREE) is not None
    assert [name for name, _ in seen] == list(THREE)
    assert len({day for _, day in seen}) == 1
    assert all(day is not None for _, day in seen)


def test_the_history_bound_is_applied_and_is_the_same_for_all_of_them(bars, at, monkeypatch):
    import analysis.mtf_technical as module

    lengths = {}
    real = module.analyze_timeframe

    def watch(history, timeframe=None, daily=None):
        lengths[timeframe] = len(history)
        return real(history, timeframe, daily=daily)

    monkeypatch.setattr(module, "analyze_timeframe", watch)
    assert results_at(bars, at, warmup=50, timeframes=THREE) is not None
    assert set(lengths.values()) == {50}
