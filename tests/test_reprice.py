"""Re-costing the swept trades without re-running them.

Cost does not touch what the market did, so the gross result is untouched and
only the subtraction changes. These tests hold that separation still, and pin
the two things the flat rate could not express: that the way out decides
whether the spread is crossed, and that the same cents are a different cost
behind a different stop.
"""
import pandas as pd
import pytest

from analysis.reprice import priced

TABLE = {
    "by_symbol": {"WIDE": {"bps": 6.0, "n": 40}, "TIGHT": {"bps": 0.22, "n": 60}},
    "opening": {"first": {"multiple": 2.787}, "early": {"multiple": 1.776},
                "rest": {"multiple": 1.0}},
    "pooled_bps": 1.78,
}
NOON = pd.Timestamp("2026-06-01 16:00", tz="UTC")       # midday in New York


def trades(rows):
    frame = pd.DataFrame(rows)
    frame["filled"] = frame["outcome"] != "NO_FILL"
    risk = (frame["signal_entry"] - frame["stop_loss"]).abs()
    frame["risk_per_share"] = risk
    frame["gross_r"] = frame["gross_pnl_per_share"] / risk
    frame["cost_r"] = frame["estimated_costs_per_share"] / risk
    return frame


def trade(symbol="TIGHT", outcome="TARGET_2", entry=100.0, exit_price=102.0, stop=99.0):
    return {"symbol": symbol, "direction": "LONG", "outcome": outcome,
            "signal_entry": entry, "exit": exit_price, "stop_loss": stop,
            "gross_pnl_per_share": exit_price - entry,
            "estimated_costs_per_share": 0.05,
            "fill_timestamp": NOON, "exit_timestamp": NOON}


def test_re_costing_does_not_touch_what_the_market_did():
    frame = trades([trade()])
    out = priced(frame, TABLE)
    assert out["gross_r"].iloc[0] == frame["gross_r"].iloc[0]
    assert out["net_r_new"].iloc[0] == pytest.approx(
        out["gross_r"].iloc[0] - out["new_cost_r"].iloc[0])


def test_a_signal_that_never_filled_is_not_costed():
    out = priced(trades([trade(outcome="NO_FILL"), trade()]), TABLE)
    assert len(out) == 1


def test_leaving_by_the_target_is_cheaper_than_being_stopped_out():
    # The asymmetry a flat rate cannot express: a target rests and is taken, a
    # stop goes to the market.
    target = priced(trades([trade(outcome="TARGET_2")]), TABLE)["new_cost_per_share"].iloc[0]
    stopped = priced(trades([trade(outcome="STOP")]), TABLE)["new_cost_per_share"].iloc[0]
    assert target < stopped


def test_a_wide_name_costs_more_than_a_tight_one_at_the_same_price():
    tight = priced(trades([trade(symbol="TIGHT")]), TABLE)
    wide = priced(trades([trade(symbol="WIDE")]), TABLE)
    assert wide["new_cost_per_share"].iloc[0] > 5 * tight["new_cost_per_share"].iloc[0]
    # Not the full twenty-seven times their rates differ by, because at $100 a
    # rate of 0.22 bps is a fifth of a cent, which is not a price anyone may
    # quote. The tick floor is what the tight name actually pays, and that is
    # the floor doing its job rather than the model being blunt.
    assert tight["entry_spread"].iloc[0] == pytest.approx(0.005)
    assert wide["entry_spread"].iloc[0] > 0.005


def test_the_same_cents_are_a_bigger_cost_behind_a_narrower_stop():
    near = priced(trades([trade(stop=99.5)]), TABLE)["new_cost_r"].iloc[0]
    far = priced(trades([trade(stop=90.0)]), TABLE)["new_cost_r"].iloc[0]
    assert near > far


def test_a_symbol_that_was_never_measured_is_kept_blank_rather_than_dropped():
    # Dropped rows would quietly shrink the sample and the count of what could
    # not be priced would go with them.
    out = priced(trades([trade(symbol="NEVERSEEN"), trade()]), TABLE)
    assert len(out) == 2
    assert out["new_cost_per_share"].isna().sum() == 1
    assert out["why_unpriced"].notna().sum() == 1
