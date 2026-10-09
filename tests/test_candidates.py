"""Candidate 1's measurement, with no network and no cache anywhere near it.

The test that matters most is `test_a_real_ladder_is_found`: a panel built with a
known correlation in it MUST come back with that correlation above the bar. Without
it, "below the bar" quietly means "the code cannot see a signal" -- which is the
same trap `tests/test_calibration.py` was written to avoid.

The second most important is `test_the_mirror_on_a_demeaned_panel_is_equal_by_construction`.
That one pins a guard that CANNOT FIRE: after cross-sectional demeaning the two
mirror sides are identically equal whatever the data says, and the first draft of
the report printed them side by side as though their agreement meant something.
"""
import numpy as np
import pandas as pd
import pytest

from analysis import candidates
from analysis.candidates import (claims, day_character, demeaned, forms, score,
                                 sign_rule, top_third)
from analysis.robustness import sidak_threshold

SYMBOLS = [f"N{i:02d}" for i in range(20)] + ["SPY"]
DAYS = 80


def panel(effect=0.0, market_effect=0.0, seed=0, noise=0.004):
    """A symbol x session panel with a known correlation built into it.

    Two separate dials, because the whole question about this candidate is which
    of them any real effect would be: `effect` puts the predictability inside the
    name (it survives demeaning) and `market_effect` puts it in the day's common
    factor (it does not). A single "common" dial conflated them, and the first
    draft of these tests set it to 1.0 expecting a correlation -- which gave a
    panel where signal and outcome were both pure market and INDEPENDENT.
    """
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2024-01-02", periods=DAYS, freq="B")
    rows = []
    for day_index, day in enumerate(dates):
        market_signal = rng.normal(0, 0.004)
        market_outcome = market_effect * market_signal + rng.normal(0, noise)
        for symbol in SYMBOLS:
            own = rng.normal(0, 0.004)
            signal = own + market_signal
            outcome = effect * own + market_outcome + rng.normal(0, noise)
            close = 100 + day_index * 0.1
            rows.append({"symbol": symbol, "date": day,
                         "first_window": signal, "last_half_hour": outcome,
                         "high": close * 1.01, "low": close * 0.99, "close": close,
                         "dollars": 1e8 * (1 + day_index / DAYS)})
    return pd.DataFrame(rows)


# --- the code can see a signal when there is one -----------------------------

def test_a_real_ladder_is_found():
    """A known correlation must come back ABOVE the bar. Otherwise "below the
    bar" means nothing, because it would also be what a broken reader prints."""
    row = score(panel(effect=1.0, noise=0.0005), "built", claims_so_far=345, cost_bps=1.76)
    assert row["r"] > 0.5, row["r"]
    assert abs(row["t_two_way"]) > row["bar"], row["t_two_way"]
    assert row["gross_bps"] > 0


def test_an_empty_panel_reads_as_noise():
    row = score(panel(effect=0.0, seed=7), "empty", claims_so_far=345, cost_bps=1.76)
    assert abs(row["t_two_way"]) < row["bar"]
    assert abs(row["r"]) < 0.1


def test_the_cost_is_subtracted_not_assumed_away():
    row = score(panel(effect=0.0, seed=3), "empty", claims_so_far=345, cost_bps=1.76)
    assert row["net_bps"] == pytest.approx(row["gross_bps"] - 1.76)


# --- the day's character is the DAY's, not each name's ------------------------

def test_the_day_is_characterised_from_one_reference_name():
    """The paper conditions on what kind of day it was, which is a property of
    the session. Reading it per name would make "a high-range day" mean something
    different for every row and turn one hypothesis into thirty-one."""
    frame = panel()
    character = day_character(frame)
    assert len(character) == DAYS
    assert set(character.columns) == {"range", "dollars"}
    assert character.index.is_unique


def test_a_missing_reference_name_raises_rather_than_guessing():
    frame = panel()
    with pytest.raises(ValueError, match="no SPY"):
        day_character(frame[frame["symbol"] != "SPY"])


def test_the_top_third_is_a_third_and_comes_from_config():
    from core.config import CONFIG
    assert CONFIG["power"]["condition_thirds"] == 3
    character = day_character(panel())
    chosen = top_third(character, "dollars")
    assert DAYS // 3 <= len(chosen) <= DAYS // 3 + 2, len(chosen)
    # And it is the TOP third: dollars rise with the day index in this fixture.
    assert min(chosen) > max(set(character.index) - chosen)


def test_an_unknown_characteristic_raises():
    with pytest.raises(ValueError, match="not a day characteristic"):
        top_third(day_character(panel()), "phase_of_the_moon")


# --- the market-neutral diagnostic -------------------------------------------

def test_demeaning_removes_a_pure_common_factor():
    """64% of a name's last-half-hour variance is one common factor, so an effect
    in the raw panel can be the market wearing thirty-one tickers. On a panel that
    is NOTHING BUT the common factor, demeaning must leave nothing."""
    frame = panel(effect=0.0, market_effect=1.0, seed=11, noise=0.0005)
    raw = score(frame, "raw", 345, 1.76)
    neutral = score(demeaned(frame), "neutral", 345, 1.76)
    assert abs(raw["r"]) > 0.3, raw["r"]
    assert abs(neutral["r"]) < 0.05, neutral["r"]


def test_the_mirror_on_a_demeaned_panel_cannot_read_as_beta():
    """A GUARD THAT CANNOT FIRE, and my first statement of WHY was too strong.

    After demeaning, each session's outcomes sum to zero, so the sum over the
    LONG rows equals minus the sum over the SHORT rows. The sign rule negates the
    short side, so BOTH side means equal that same sum divided by their own row
    count -- which makes them share a sign ALWAYS, whatever the data says, and
    `reads_as_beta` structurally False. I first wrote that they are "identically
    equal by construction"; they are not, because the two sides hold different
    numbers of rows. The exact identity is mean x count, and that is what is
    pinned here, so the claim in the code matches the arithmetic rather than
    overshooting it."""
    frame = demeaned(panel(effect=0.6, seed=5))
    row = score(frame, "neutral", 345, 1.76)
    traded = sign_rule(frame)
    n_long = int((traded["direction"] == "LONG").sum())
    n_short = int((traded["direction"] == "SHORT").sum())
    assert row["long"] * n_long == pytest.approx(row["short"] * n_short, rel=1e-9)
    assert (row["long"] > 0) == (row["short"] > 0)
    assert row["beta"] is False      # structurally, so it means nothing here


# --- the trade, and the counting ---------------------------------------------

def test_the_sign_rule_takes_the_sign_and_drops_a_flat_signal():
    frame = panel(effect=0.5, seed=2)
    frame.loc[frame.index[:5], "first_window"] = 0.0
    traded = sign_rule(frame)
    assert len(traded) == len(frame) - 5
    longs = traded[traded["direction"] == "LONG"]
    assert (longs["first_window"] > 0).all()
    assert longs["gross_bps"].iloc[0] == pytest.approx(
        longs["last_half_hour"].iloc[0] * 10_000)
    shorts = traded[traded["direction"] == "SHORT"]
    assert shorts["gross_bps"].iloc[0] == pytest.approx(
        -shorts["last_half_hour"].iloc[0] * 10_000)


def test_eight_claims_are_counted_and_the_demeaned_mirrors_are_not():
    """The pre-registration budgeted eight: two correlations, each side of each
    live mirror, and each demeaned diagnostic. The demeaned mirror is not counted
    because it is not a look -- it is an identity."""
    rows = forms(panel(effect=0.0, seed=4), claims_so_far=345, cost_bps=1.76)
    assert len(rows) == 4
    assert claims(rows) == 8


def test_the_bar_is_set_for_the_claims_the_run_will_make():
    """Not the ones it has made. A test scored against a cheaper bar than it costs
    is the accounting a hopeful person would choose."""
    row = score(panel(seed=6), "x", claims_so_far=345, cost_bps=1.76)
    assert row["bar"] == pytest.approx(sidak_threshold(345))
    assert row["required"] == pytest.approx(row["bar"] * row["se"])


def test_the_published_magnitude_is_the_single_predictor_one():
    """The paper's conditioned R-squareds use r1 AND r12 as joint predictors, so
    the 3.3% figure is an upper bound a one-signal rule cannot claim. The module
    scores every subset against the single-predictor 1.6%."""
    assert candidates.PUBLISHED_R == pytest.approx(np.sqrt(0.016))


# --- candidate 2: the fade, and the row-level conditioner --------------------

def test_the_fade_takes_the_other_side_of_the_signal():
    """Candidate 2's direction is PRE-REGISTERED as a fade, so the trade is
    -sign(signal). Getting this backwards would turn a measured reversal into a
    measured continuation and the report would never say so."""
    frame = panel(effect=0.0, seed=8)
    follow = sign_rule(frame, direction=candidates.FOLLOW)
    fade = sign_rule(frame, direction=candidates.FADE)
    assert (follow["gross_bps"] == -fade["gross_bps"]).all()
    rose = fade["first_window"] > 0
    assert (fade.loc[rose, "direction"] == "SHORT").all()
    assert (fade.loc[~rose, "direction"] == "LONG").all()


def test_a_negative_correlation_is_a_PROFITABLE_fade():
    """The sign that matters, pinned: a fade of a signal that genuinely reverses
    must come back with a NEGATIVE correlation and a POSITIVE gross."""
    frame = panel(effect=-1.0, noise=0.0005, seed=9)
    row = score(frame, "reversing", 353, 3.33, direction=candidates.FADE)
    assert row["r"] < -0.5, row["r"]
    assert row["gross_bps"] > 0, row["gross_bps"]
    assert row["fade"] is True


def test_the_row_conditioner_is_taken_within_each_name():
    """|gap| differs systematically across names, so a global top third by it
    selects the VOLATILE NAMES rather than the big-gap sessions -- a universe
    filter wearing a conditioner's name. Within each symbol, every name keeps a
    third of its own sessions."""
    frame = panel(seed=12)
    # One name made ten times as volatile as the rest.
    loud = frame["symbol"] == "N00"
    frame.loc[loud, "first_window"] = frame.loc[loud, "first_window"] * 10
    chosen = candidates.top_third_rows(frame, "first_window")
    per_name = chosen.groupby("symbol").size()
    assert per_name.min() >= DAYS // 3, per_name.min()
    assert per_name.max() <= DAYS // 3 + 2, per_name.max()
    # A GLOBAL third would OVER-REPRESENT the loud name several times over. Not
    # "almost all of it" -- one name of twenty-one holds at most 1/21 of the rows
    # and 80 of 1,680 here, so that was arithmetically impossible and the first
    # draft of this assertion said it anyway.
    fair_share = 1 / frame["symbol"].nunique()
    size = frame["first_window"].abs()
    global_third = frame[size >= size.quantile(2 / 3)]
    loud_share = (global_third["symbol"] == "N00").mean()
    assert loud_share > 2 * fair_share, (loud_share, fair_share)
    within = (chosen["symbol"] == "N00").mean()
    assert within == pytest.approx(fair_share, rel=0.05)


def test_an_unknown_row_conditioner_raises():
    with pytest.raises(ValueError, match="not a column"):
        candidates.top_third_rows(panel(), "phase_of_the_moon")


def test_candidate_2_counts_eight_claims_and_not_the_one_task_1_already_took():
    """Form A's correlation was recorded as trial 315. Counting it again is the
    accounting a hopeful person would choose, so the count picks up its MIRROR
    and not the correlation."""
    frame = panel(effect=-0.2, seed=13)
    frame["gap"] = frame["first_window"]
    frame["session"] = frame["last_half_hour"]
    rows = forms(frame, claims_so_far=353, cost_bps=3.33,
                 candidate=candidates.CANDIDATE_2)
    assert [row["form"][:1] for row in rows] == ["A", "C", "D"]
    assert claims(rows) == 8
    assert all(row["fade"] for row in rows)


def test_both_candidates_run_the_same_code_path():
    """One `score`, one `sign_rule`, one `demeaned`. A second copy of this
    arithmetic for the second candidate is how two answers to one question get
    published."""
    assert set(candidates.PLANS) == set(candidates.ORDER)
    for name, plan in candidates.PLANS.items():
        assert plan["direction"] in (candidates.FOLLOW, candidates.FADE)
        # Looked up by NAME, not by a position written down beside it: the
        # numbering in power.CANDIDATES is WAYS.md's (1, 2, 3, 4, 6) and not
        # task 5's running order, so a literal index could point a plan at the
        # wrong hypothesis after a reorder and nothing would say so.
        assert candidates.power.CANDIDATES[candidates._index_of(name)][0] == name
    with pytest.raises(ValueError, match="not one of"):
        candidates._index_of("99 a candidate that does not exist")
