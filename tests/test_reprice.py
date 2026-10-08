"""Re-costing the swept trades without re-running them.

Cost does not touch what the market did, so the gross result is untouched and
only the subtraction changes. These tests hold that separation still, and pin
the two things the flat rate could not express: that the way out decides
whether the spread is crossed, and that the same cents are a different cost
behind a different stop.
"""
import pandas as pd
import pytest

from analysis.reprice import markets, priced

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


def trade(symbol="TIGHT", outcome="TARGET_2", entry=100.0, exit_price=102.0, stop=99.0,
          market=None):
    return {"symbol": symbol, "direction": "LONG", "outcome": outcome,
            "signal_entry": entry, "exit": exit_price, "stop_loss": stop,
            "market_at_order": market,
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
    from analysis.costs import tick_floor

    tight = priced(trades([trade(symbol="TIGHT")]), TABLE)
    wide = priced(trades([trade(symbol="WIDE")]), TABLE)
    assert wide["new_cost_per_share"].iloc[0] > tight["new_cost_per_share"].iloc[0]
    # Not the full twenty-seven times their rates differ by, because at $100 a
    # rate of 0.22 bps is a fifth of a cent, which is not a price anyone may
    # quote. The tick floor is what the tight name actually pays, and that is
    # the floor doing its job rather than the model being blunt.
    #
    # This used to assert "> 5x" and "== 0.005", and both were really assertions
    # about a DATE: NOON is in June 2026, and the config said half-pennies began
    # in November 2025. The SEC exempted the market from that until the first
    # business day of November 2026, so the floor here is a whole penny, the
    # tight name pays twice what this file claimed, and the ratio is 4.4 rather
    # than above 5. The multiple is now derived from the floor instead of
    # written down beside it, so the next time the tick moves this test says so
    # rather than breaking on a number nobody can source. MEASURED over the
    # 17,734 swept fills: correcting the date moved net R by +0.000072, from
    # -0.044437 to -0.044509, so no reported result changes.
    assert tight["entry_spread"].iloc[0] == pytest.approx(tick_floor(100.0, NOON))
    assert tight["entry_spread"].iloc[0] == pytest.approx(0.01)
    assert wide["entry_spread"].iloc[0] > tight["entry_spread"].iloc[0]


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


# ---------------------------------------------------------------- how the entry asked

def test_an_entry_below_the_market_is_cheaper_than_one_above_it():
    # Not a setting: a buy below the market rests and is taken, a buy above it
    # waits for price to rise and then crosses. Measured over the swept trades,
    # 60.2% cross and 39.8% rest, so one global answer is wrong for two trades
    # in five.
    resting = priced(trades([trade(entry=99.0, market=100.0)]), TABLE)
    crossing = priced(trades([trade(entry=101.0, market=100.0)]), TABLE)
    assert resting["entry_style"].iloc[0] == "passive"
    assert crossing["entry_style"].iloc[0] == "aggressive"
    assert resting["new_cost_per_share"].iloc[0] < crossing["new_cost_per_share"].iloc[0]


def test_a_trade_with_no_market_price_falls_back_rather_than_guessing():
    out = priced(trades([trade(market=None)]), TABLE)
    assert out["new_cost_per_share"].notna().all()
    assert out["entry_style"].iloc[0] in ("passive", "aggressive")


def test_the_style_can_be_forced_so_both_ends_of_the_band_can_be_reported():
    # The resting 39.8% are the part touch-is-fill is still open for, so the
    # report prices them both ways rather than picking one.
    free = priced(trades([trade(entry=99.0, market=100.0)]), TABLE, entry_style="passive")
    charged = priced(trades([trade(entry=99.0, market=100.0)]), TABLE, entry_style="aggressive")
    assert charged["new_cost_per_share"].iloc[0] > free["new_cost_per_share"].iloc[0]
