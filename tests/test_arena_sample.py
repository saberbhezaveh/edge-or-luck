"""Is a thinner arena payable? The arithmetic, with no network anywhere near it.

The test that matters most is `test_the_whole_pipeline_runs_against_a_fake_book`:
this module's only untestable part is the quote call, so everything else is run
end to end against a fake one before the command is handed over. The second most
important is `test_no_name_is_ever_chosen_by_hand` -- a hand-picked basket of
thin names would be the purest cherry-pick available in this project, so the
draw has to be shown to be a draw.
"""
import numpy as np
import pandas as pd
import pytest

from data import arena_sample
from data.arena_sample import (BANDS, banded, candidates, eligible, explains,
                               grid_legs, liquidity, payable, per_name,
                               sessions_from, to_measure, typed)

MILLION = 1_000_000


def asset(symbol, tradable=True, status="active", asset_class="us_equity"):
    return {"symbol": symbol, "tradable": tradable, "status": status,
            "asset_class": asset_class, "exchange": "NASDAQ",
            "shortable": True, "marginable": True}


def daily(price=100.0, volume=1e6, sessions=260, seed=0):
    index = pd.date_range("2024-01-02", periods=sessions, freq="B", tz="UTC")
    rng = np.random.default_rng(seed)
    close = price * (1 + 0.01 * rng.standard_normal(sessions)).cumprod()
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99,
                         "close": close, "volume": volume, "vwap": close,
                         "trade_count": 100.0}, index=index)


# --- nothing is chosen by hand ------------------------------------------------

def test_no_name_is_ever_chosen_by_hand():
    """The draw is a draw: a different seed gives a different sample."""
    assets = [asset(f"S{i:03d}") for i in range(200)]
    first = candidates(assets, count=20, seed=1)
    second = candidates(assets, count=20, seed=2)
    assert len(first) == len(second) == 20
    assert set(first["symbol"]) != set(second["symbol"])


def test_the_same_seed_gives_the_same_sample():
    assets = [asset(f"S{i:03d}") for i in range(200)]
    assert list(candidates(assets, 20, 7)["symbol"]) == list(candidates(assets, 20, 7)["symbol"])


def test_asking_for_more_than_exists_returns_everything_rather_than_repeating():
    assets = [asset(f"S{i}") for i in range(5)]
    assert len(candidates(assets, count=50)) == 5


def test_a_row_whose_class_cannot_be_read_is_dropped_not_kept():
    """A sample may be smaller than hoped. It may not be wrong."""
    assets = [asset("GOOD"), asset("UNTRADABLE", tradable=False),
              asset("INACTIVE", status="inactive"), asset("CRYPTO", asset_class="crypto"),
              {"symbol": "BLANK"}]
    assert list(eligible(assets)["symbol"]) == ["GOOD"]


def test_objects_work_as_well_as_dicts():
    """The broker returns objects; the tests feed dicts. Both must read."""
    class Row:
        symbol, tradable, status, asset_class = "OBJ", True, "active", "us_equity"
        exchange, shortable, marginable = "NYSE", True, False
    assert list(eligible([Row()])["symbol"]) == ["OBJ"]


# --- the readings -------------------------------------------------------------

def test_dollar_volume_is_the_median_not_the_mean():
    """One headline day must not make a thin name look liquid."""
    bars = daily(price=100.0, volume=1e5, sessions=60)
    bars.iloc[-1, bars.columns.get_loc("volume")] = 1e9
    reading = liquidity({"THIN": bars})
    assert reading["dollar_volume"].iloc[0] < 1e8


def test_a_name_with_too_little_history_is_absent_rather_than_guessed_at():
    assert liquidity({"NEW": daily(sessions=5)}).empty
    assert liquidity({"NONE": None}).empty


def test_the_tick_floor_is_read_off_the_price():
    reading = liquidity({"CHEAP": daily(price=5.0, sessions=60),
                         "DEAR": daily(price=500.0, sessions=60)})
    floors = dict(zip(reading["symbol"], reading["tick_floor_bps"]))
    assert floors["CHEAP"] > floors["DEAR"]
    # A penny on a $5 share is 20bps whatever the depth. That is the whole point.
    assert floors["CHEAP"] == pytest.approx(20.0, rel=0.25)


def test_bands_straddle_our_own_floor():
    """Our thinnest name trades $212M a day, so it must not land in the top band
    alone -- the bands have to describe where we are AND where we might go."""
    assert 500 in BANDS and 200 in BANDS and 20 in BANDS
    frame = pd.DataFrame({"symbol": ["A", "B", "C", "D"],
                          "dollar_volume": [9e8, 2.12e8, 3e7, 1e6]})
    assert list(banded(frame)["band"]) == [500.0, 200.0, 20.0, 0.0]


def test_a_few_names_per_band_not_a_basket():
    frame = pd.DataFrame({"symbol": [f"S{i}" for i in range(40)],
                          "kind": ["stock"] * 40,
                          "dollar_volume": [1e9] * 20 + [1e7] * 20})
    chosen = to_measure(frame, per_band=3)
    assert len(chosen) == 6
    assert chosen.groupby("band").size().unique().tolist() == [3]


# --- the quote grid -----------------------------------------------------------

def test_the_grid_draws_inside_the_session_and_never_after_the_bell():
    """A half day closes at 13:00, and the calendar is what knows that."""
    days = pd.date_range("2025-06-02", periods=10, freq="B", tz="UTC")
    frame = pd.DataFrame({"symbol": ["SPY"], "price": [500.0], "kind": ["fund"],
                          "dollar_volume": [1e10], "band": [500.0]})
    legs = grid_legs(frame, days, per_symbol=40, seed=3)
    assert len(legs) == 40
    eastern = legs["when"].dt.tz_convert("America/New_York")
    assert (eastern.dt.strftime("%H:%M") >= "09:30").all()
    assert (eastern.dt.strftime("%H:%M") < "16:00").all()


def test_the_moment_is_drawn_inside_the_bar_not_at_its_open():
    """Phase 7 measured why: asking at the open stamp put every question about
    the first bar at 09:30:00, where the book has not refilled -- 17.4bps
    against 1.4 for the rest of the day."""
    days = pd.date_range("2025-06-02", periods=5, freq="B", tz="UTC")
    frame = pd.DataFrame({"symbol": ["SPY"], "price": [500.0], "kind": ["fund"],
                          "dollar_volume": [1e10], "band": [500.0]})
    legs = grid_legs(frame, days, per_symbol=30, seed=4)
    assert (legs["offset_seconds"] > 0).any()
    assert (legs["offset_seconds"] < 5 * 60).all()
    assert (legs["when"] >= legs["bar_open"]).all()


def test_an_empty_frame_or_no_sessions_asks_for_nothing():
    days = pd.date_range("2025-06-02", periods=3, freq="B", tz="UTC")
    frame = pd.DataFrame({"symbol": ["SPY"], "price": [500.0], "kind": ["fund"],
                          "dollar_volume": [1e10], "band": [500.0]})
    assert grid_legs(frame.iloc[:0], days).empty
    assert grid_legs(frame, pd.DatetimeIndex([])).empty


def test_sessions_are_taken_from_a_real_index_rather_than_invented():
    index = pd.date_range("2025-01-02", periods=100, freq="B", tz="UTC")
    drawn = sessions_from(index, 10, seed=5)
    assert len(drawn) == 10
    assert set(drawn).issubset(set(index))
    assert list(drawn) == sorted(drawn)


# --- the verdict --------------------------------------------------------------

def measured_names(round_trips, mids=None, volumes=None, kinds=None):
    mids = mids or [100.0] * len(round_trips)
    volumes = volumes or [1e9] * len(round_trips)
    kinds = kinds or ["stock"] * len(round_trips)
    return pd.DataFrame({
        "symbol": [f"S{i}" for i in range(len(round_trips))],
        "quotes": 20, "band": [500.0] * len(round_trips), "kind": kinds,
        "dollar_volume": volumes, "mid": mids,
        "round_trip_bps": round_trips,
        "tick_floor_bps": [10_000 * 0.01 / mid for mid in mids],
        "above_the_floor": 1.0, "ticks_wide": 1.0})


def test_no_band_is_ever_payable_at_the_two_hour_horizon():
    """Not a measurement and not a judgement: on a 36bps stop even the tightest
    name ever measured costs 0.049 R, against a whole gross R interval of
    [-0.019, +0.037]. The column is False by construction and says so."""
    for round_trip in (0.2, 1.78, 5.0, 50.0):
        verdict = payable(measured_names([round_trip]))
        assert verdict["payable_intraday"].iloc[0] is False or \
            not verdict["payable_intraday"].iloc[0]


def test_a_cheap_enough_band_is_payable_at_the_daily_horizon():
    """And the module must be able to say YES, or every NO means nothing."""
    cheap = payable(measured_names([2.0]))
    assert bool(cheap["payable_daily"].iloc[0]) is True
    dear = payable(measured_names([60.0]))
    assert bool(dear["payable_daily"].iloc[0]) is False


def test_the_break_even_is_where_cost_equals_the_whole_required_edge():
    from core.config import CONFIG
    edge = CONFIG["arena"]["required_edge_bps"]
    verdict = payable(measured_names([edge]))
    assert verdict["share_of_edge"].iloc[0] == pytest.approx(1.0)
    assert not bool(verdict["payable_daily"].iloc[0])


def test_cost_in_r_is_far_worse_at_the_intraday_stop():
    verdict = payable(measured_names([20.0]))
    assert verdict["cost_r_intraday"].iloc[0] > 20 * verdict["cost_r_daily"].iloc[0]
    assert verdict["cost_r_intraday"].iloc[0] == pytest.approx(0.556, abs=0.01)


def test_an_empty_measurement_concludes_nothing():
    assert payable(pd.DataFrame()).empty
    assert per_name(pd.DataFrame()).empty
    assert explains(pd.DataFrame()) is None


# --- P5: which axis explains the spread ---------------------------------------

def test_a_pure_tick_floor_shows_price_explaining_it():
    """Built so the answer is known: the spread IS the tick floor, so it is
    exactly one penny over the price and volume carries nothing."""
    mids = [5.0, 10.0, 20.0, 50.0, 100.0, 200.0, 400.0]
    rng = np.random.default_rng(1)
    frame = measured_names([10_000 * 0.01 / mid for mid in mids], mids=mids,
                           volumes=list(rng.uniform(1e6, 1e10, len(mids))))
    model = explains(frame)
    assert model["price_explains_more"] is True
    assert model["per_log_unit"]["log_price"] == pytest.approx(-1.0, abs=0.05)


def test_a_spread_driven_by_volume_shows_volume_explaining_it():
    """The mirror of the test above, so a True is not just what the code says."""
    volumes = [1e6, 3e6, 1e7, 3e7, 1e8, 3e8, 1e9]
    rng = np.random.default_rng(2)
    frame = measured_names([1e9 / volume for volume in volumes],
                           mids=list(rng.uniform(20, 400, len(volumes))),
                           volumes=volumes)
    assert explains(frame)["price_explains_more"] is False


def test_too_few_names_to_fit_says_nothing():
    assert explains(measured_names([1.0, 2.0])) is None


# --- the whole thing, with the network faked ----------------------------------

def test_the_whole_pipeline_runs_against_a_fake_book(caplog):
    """The only part of this module that needs a network is the quote call, so
    everything else is run end to end against a fake one BEFORE the command is
    handed over. A command nobody has run is not a command, it is a hope."""
    import logging

    # Half of them funds, by name, because the pooling of funds with stocks is
    # the flaw this module exists to avoid and a frame of nothing but stocks
    # cannot show that it does. Run 2's own frame was 331 funds of 600.
    assets = [dict(asset(f"N{i:03d}"),
                   name=(f"Nominal {i} ETF" if i % 2 else f"Nominal {i} Inc"))
              for i in range(120)]
    drawn = candidates(assets, count=60, seed=11)
    assert set(drawn["kind"]) == {"stock", "fund"}, "the frame has to hold both"
    prices = np.linspace(4.0, 400.0, len(drawn))
    volumes = np.geomspace(1e6, 2e9, len(drawn))
    bars = {row.symbol: daily(price=float(price), volume=float(volume / price), seed=i)
            for i, (row, price, volume) in enumerate(zip(drawn.itertuples(), prices, volumes))}
    # `typed`, not a bare `banded(liquidity(...))`: THIS LINE IS THE BUG RUN 2
    # SHIPPED. `liquidity` builds its rows from the bar dict's keys, so the kind
    # never crossed over, and this test passed because it asserted only that
    # bands existed -- it rehearsed a pipeline `main()` did not run.
    readings = typed(banded(liquidity(bars)), drawn)
    assert not readings.empty and readings["band"].nunique() >= 3
    assert set(readings["kind"]) == {"stock", "fund"}

    wanted = to_measure(readings, per_band=2, seed=11)
    assert set(wanted["kind"]) == {"stock", "fund"}
    days = pd.date_range("2025-06-02", periods=40, freq="B", tz="UTC")
    legs = grid_legs(wanted, days, per_symbol=6, seed=11)
    assert len(legs) == len(wanted) * 6

    mid_of = dict(zip(readings["symbol"], readings["price"]))

    def fake_quote(symbol, when):
        mid = float(mid_of[symbol])
        spread = max(0.01, round(mid * 3e-4, 2))      # a penny floor, then a rate
        return {"bid": mid - spread / 2, "ask": mid + spread / 2, "spread": spread,
                "mid": mid, "bid_size": 100, "ask_size": 100, "as_of": when}

    measured = arena_sample.measure(legs, fake_quote, report_every=10_000)
    assert measured["why_missing"].isna().all(), measured["why_missing"].dropna().unique()

    good = arena_sample.describe(measured)
    names = per_name(good)
    assert len(names) == len(wanted)
    assert (names["round_trip_bps"] > 0).all()
    assert (names["above_the_floor"] >= 1 - 1e-9).all(), "a spread below its own tick is a bug"

    verdict = payable(names)
    assert set(verdict["band"]) == set(names["band"])
    # The split is a split: more verdict rows than bands, because each band is
    # reported per instrument. Run 2 produced exactly one row per band.
    assert set(verdict["kind"]) == {"stock", "fund"}
    assert len(verdict) > names["band"].nunique()
    model = explains(names)
    with caplog.at_level(logging.INFO, logger="data.arena_sample"):
        arena_sample._report(names, verdict, model, drawn)
    assert "IS A THINNER ARENA PAYABLE?" in caplog.text
    assert "False BY ARITHMETIC" in caplog.text
    assert "[history].symbols is untouched" in caplog.text
    # The name text beside the kind, because that text is all the classifier
    # reads and a misclassification has to be visible rather than averaged.
    assert "company / fund name" in caplog.text
    assert "ETF" in caplog.text


def test_a_quote_that_cannot_be_read_is_recorded_with_its_reason():
    """A sample that silently loses its hardest cases measures the easy ones."""
    frame = pd.DataFrame({"symbol": ["THIN"], "price": [5.0], "kind": ["stock"],
                          "dollar_volume": [1e6], "band": [0.0]})
    days = pd.date_range("2025-06-02", periods=5, freq="B", tz="UTC")
    legs = grid_legs(frame, days, per_symbol=3, seed=1)

    def refuses(symbol, when):
        return None

    measured = arena_sample.measure(legs, refuses, sleep=lambda seconds: None, attempts=1)
    assert len(measured) == 3
    assert measured["why_missing"].notna().all()
    assert arena_sample.describe(measured) is None


def test_the_brokers_own_enum_reads_as_active():
    """The request is built with AssetClass/AssetStatus enums, so the rows come
    back carrying them -- and `str(AssetStatus.ACTIVE)` is not "active"."""
    from alpaca.trading.enums import AssetClass, AssetStatus

    class Row:
        symbol, tradable = "ENUM", True
        status, asset_class = AssetStatus.ACTIVE, AssetClass.US_EQUITY
        exchange, shortable, marginable = "NYSE", True, True
    assert list(eligible([Row()])["symbol"]) == ["ENUM"]


# --- the instrument kinds, which the first run showed were being pooled -------

def test_a_warrant_a_right_and_a_unit_are_dropped_not_measured():
    """Not instruments this system would send an order for, so their spreads
    describe an arena that is not on offer. Every one of these came up in the
    first run's own frame."""
    assets = [asset("NVA.WS"), asset("PLUN.RT"), asset("MOBXW"), asset("SCATU"),
              asset("COST"), asset("BESS")]
    for row, name in (("NVA.WS", "Nuvation Warrant"), ("PLUN.RT", "Plutonian Right"),
                      ("MOBXW", "Mobix Warrant"), ("SCATU", "Scage Unit")):
        pass
    kept = eligible(assets)
    assert set(kept["symbol"]) == {"COST", "BESS"}


def test_a_fund_and_a_preferred_are_kept_but_typed():
    """Our own universe is fifteen index products beside sixteen single names,
    so funds belong in the arena -- separately, never pooled."""
    assets = [dict(asset("ITB"), name="iShares U.S. Home Construction ETF"),
              dict(asset("STRF"), name="Strategy Series A Perpetual Preferred Stock"),
              dict(asset("COST"), name="Costco Wholesale Corporation")]
    kept = eligible(assets).set_index("symbol")["kind"].to_dict()
    assert kept == {"ITB": "fund", "STRF": "preferred", "COST": "stock"}


def test_the_classifier_reads_every_shape_the_first_run_produced():
    from data.arena_sample import kind_of
    assert kind_of("COST", "Costco Wholesale Corporation") == "stock"
    assert kind_of("DIVO", "Amplify CWP Enhanced Dividend Income ETF") == "fund"
    assert kind_of("UTWY", "Innovator U.S. Equity Ultra Buffer ETF") == "fund"
    assert kind_of("TEN.PRE", "Tenneco") == "preferred"
    assert kind_of("CAIIW", "") == "warrant"
    assert kind_of("PLUN.RT", "") == "right"
    assert kind_of("SCATU", "") == "unit"
    # Four letters ending in W is a name, not a warrant: the fifth-letter
    # convention is about FIVE-letter symbols.
    assert kind_of("SNOW", "Snowflake Inc") == "stock"


def test_a_thin_fund_and_a_thin_stock_are_never_one_number():
    """The flaw the first run found in its own sample: funds came back at
    14.67bps under $20M a day against the stocks' 51.70, so a pooled band
    median described neither instrument."""
    frame = measured_names([52.0, 50.0, 14.0, 15.0],
                           kinds=["stock", "stock", "fund", "fund"])
    verdict = payable(frame)
    assert len(verdict) == 2
    by_kind = verdict.set_index("kind")["round_trip_bps"].to_dict()
    assert by_kind["stock"] == pytest.approx(51.0)
    assert by_kind["fund"] == pytest.approx(14.5)
    assert not bool(verdict.set_index("kind").loc["stock", "break_even_daily"])
    assert bool(verdict.set_index("kind").loc["fund", "break_even_daily"])


def test_a_one_key_groupby_does_not_raise():
    """`groupby(["band"])` yields ONE-element tuples in current pandas, so
    `isinstance(key, tuple)` was True for a single key and key[1] raised."""
    from data.arena_sample import _key_values
    assert _key_values(("a",)) == ("a",)
    assert _key_values("a") == ("a",)
    assert _key_values(("a", "b")) == ("a", "b")
    assert not payable(measured_names([5.0]).drop(columns=["kind"])).empty


def test_the_two_daily_thresholds_answer_two_questions():
    """Break-even is where cost equals the WHOLE required edge, which is the
    same as having no edge. Affordable is a tenth of it."""
    from core.config import CONFIG
    edge = CONFIG["arena"]["required_edge_bps"]
    middling = payable(measured_names([edge / 2]))
    assert bool(middling["break_even_daily"].iloc[0])
    assert not bool(middling["payable_daily"].iloc[0])


# --- the kind that never crossed over, which is run 2's whole story ----------

def test_the_kind_crosses_from_the_frame_to_the_readings():
    """RUN 2's BUG. Thirty-six names were measured and every one read "stock",
    EFA and SQQQ among them, because `liquidity` builds its rows from the bar
    dict's KEYS and so dropped the column `eligible` had worked out. The split
    the whole re-run existed for was not a split."""
    drawn = pd.DataFrame({"symbol": ["EFA", "COST", "TEN.PRA"],
                          "kind": ["fund", "stock", "preferred"],
                          "name": ["iShares MSCI EAFE ETF", "Costco", "Tenneco Pfd"]})
    bars = {"EFA": daily(90.0, 5e6, seed=1), "COST": daily(900.0, 2e6, seed=2),
            "TEN.PRA": daily(20.0, 1e4, seed=3)}
    readings = typed(banded(liquidity(bars)), drawn)
    assert dict(zip(readings["symbol"], readings["kind"])) == \
        {"EFA": "fund", "COST": "stock", "TEN.PRA": "preferred"}
    assert "iShares" in readings.set_index("symbol").loc["EFA", "name"]


def test_a_name_with_no_kind_raises_rather_than_reading_as_a_stock():
    """The default is what hid the bug for a whole run and a whole download, so
    the absence is an exception now."""
    drawn = pd.DataFrame({"symbol": ["COST"], "kind": ["stock"], "name": ["Costco"]})
    bars = {"COST": daily(900.0, 2e6, seed=2), "SURPRISE": daily(10.0, 1e6, seed=4)}
    with pytest.raises(ValueError, match="SURPRISE"):
        typed(banded(liquidity(bars)), drawn)
    with pytest.raises(ValueError, match="no instrument kind"):
        typed(banded(liquidity(bars)), drawn.drop(columns=["kind"]))


def test_the_sampler_refuses_a_band_only_draw():
    """`to_measure` fell back to grouping on band alone and said nothing. That
    fallback IS the pooling flaw, so it raises instead."""
    frame = pd.DataFrame({"symbol": ["A", "B"], "dollar_volume": [1e9, 1e7]})
    with pytest.raises(ValueError, match="band-only draw"):
        to_measure(frame, per_band=2)


def test_the_draw_is_per_band_and_per_kind():
    """Six per band pooled is not six per band per kind: with funds three in
    five of the frame, a band-only draw of six comes back mostly funds, which
    is how the first run's thin bands happened."""
    frame = pd.DataFrame({
        "symbol": [f"S{i}" for i in range(40)],
        "kind": (["fund"] * 15 + ["stock"] * 5) * 2,
        "dollar_volume": [1e9] * 20 + [1e7] * 20})
    chosen = to_measure(frame, per_band=3)
    counts = chosen.groupby(["band", "kind"]).size().to_dict()
    # $1,000M a day bands at 500; $10M a day bands at 5.
    assert counts == {(500.0, "fund"): 3, (500.0, "stock"): 3,
                      (5.0, "fund"): 3, (5.0, "stock"): 3}


def test_a_quote_without_its_kind_is_never_asked_for():
    frame = pd.DataFrame({"symbol": ["SPY"], "price": [500.0],
                          "dollar_volume": [1e10], "band": [500.0]})
    days = pd.date_range("2025-06-02", periods=5, freq="B", tz="UTC")
    with pytest.raises(ValueError, match="instrument kind"):
        grid_legs(frame, days, per_symbol=2, seed=1)


def test_measured_quotes_without_a_kind_cannot_be_turned_into_names():
    frame = pd.DataFrame({"symbol": ["A"], "bps": [5.0], "mid": [100.0],
                          "band": [500.0], "dollar_volume": [1e9],
                          "ticks_wide": [1.0]})
    with pytest.raises(ValueError, match="no instrument kind"):
        per_name(frame)


def test_a_single_kind_result_says_so_out_loud(caplog, tmp_path):
    """Run 2's output read exactly like this and nothing in it said so; I caught
    it by recognising two tickers by eye, which is not a guard."""
    import argparse, logging

    names = measured_names([5.0, 6.0, 7.0], mids=[50.0, 100.0, 200.0],
                           volumes=[1e9, 5e8, 2e8])
    arguments = argparse.Namespace(out=str(tmp_path / "x.parquet"))
    with caplog.at_level(logging.WARNING, logger="data.arena_sample"):
        arena_sample._finish(names, pd.DataFrame(), arguments, taken=False)
    assert "the split is NOT a split" in caplog.text


def test_a_proshares_product_is_not_a_stock():
    """SQQQ and XPP sat in run 2's table labelled "stock". Their names carry no
    "etf" anywhere, so the issuer is the only thing left to read. PROVISIONAL,
    like the rest of the classifier -- which is why the name text is printed."""
    from data.arena_sample import kind_of
    assert kind_of("SQQQ", "ProShares UltraPro Short QQQ") == "fund"
    assert kind_of("XPP", "ProShares Ultra FTSE China 50") == "fund"
    assert kind_of("TQQQ", "ProShares UltraPro QQQ") == "fund"
    # And the words chosen have no operating-company namesake: SCHW is a bank,
    # so "schwab" is deliberately not one of them.
    assert kind_of("SCHW", "Charles Schwab Corporation") == "stock"


# --- what run 3's printed name column caught ---------------------------------

def test_an_american_depositary_share_is_a_stock_not_a_preferred():
    """BHP, Sea Limited and Futu all sat in run 3's PREFERRED column, because
    "depositary" is in PREFERRED_WORDS. An American Depositary share is the
    common stock of a foreign company in a US wrapper. US "depositary shares"
    really are the preferred usage, so the word stays and the American ones are
    named first."""
    from data.arena_sample import kind_of
    assert kind_of("BHP", "BHP Group Limited American Depositary Shares") == "stock"
    assert kind_of("SE", "Sea Limited American Depositary Shares") == "stock"
    assert kind_of("FUTU", "Futu Holdings Limited American Depositary Shares") == "stock"
    # And the US preferred usage is untouched.
    assert kind_of("WHR.PRA", "Whirlpool Corporation Depositary Shares") == "preferred"


def test_a_preferred_stock_etf_is_a_fund_not_a_preferred():
    """Three of the twelve rows in run 3's preferred column were ETFs, because
    PREFERRED_WORDS was tested before FUND_WORDS. An ETF's spread reported as a
    preferred's is the pooling flaw again, one level down."""
    from data.arena_sample import kind_of
    assert kind_of("PGX", "Invesco Preferred ETF") == "fund"
    assert kind_of("PFFD", "Global X U.S. Preferred ETF") == "fund"
    assert kind_of("FPFD", "Fidelity Preferred Securities & Income ETF") == "fund"


def test_ordinary_shares_are_not_a_fund():
    """" shares" matched "Ordinary Shares" and put Logitech and SKK Holdings --
    two operating companies -- in the fund column. A fund says ETF, Fund or
    Trust somewhere, or names its issuer."""
    from data.arena_sample import kind_of
    assert kind_of("LOGI", "Logitech International S.A. Ordinary Shares") == "stock"
    assert kind_of("SKK", "SKK Holdings Limited Class A Ordinary Shares") == "stock"
    assert kind_of("COST", "Costco Wholesale Corporation Common Shares") == "stock"
    # The issuers that DO need catching still are.
    assert kind_of("SKDD", "GraniteShares ETF Trust GraniteShares 2x Long") == "fund"
    assert kind_of("EFA", "iShares MSCI EAFE ETF") == "fund"


def test_one_table_compares_a_spread_against_one_floor():
    """Run 3 printed "2.0 ticks" and "1.00x floor" on the same row: `describe`
    set ticks_wide from the DATED tick and `per_name` set the floor from the
    undated penny. The stamp-versus-date family, and the sixth of them."""
    from analysis.costs import tick_floor
    when = pd.Timestamp("2026-11-03T15:00:00Z")      # a half-penny date
    good = pd.DataFrame({"symbol": ["A"] * 3, "bps": [1.0, 1.0, 1.0],
                         "mid": [100.0] * 3, "band": [500.0] * 3,
                         "kind": ["stock"] * 3, "dollar_volume": [1e9] * 3,
                         "ticks_wide": [2.0] * 3, "when": [when] * 3})
    row = per_name(good).iloc[0]
    assert row["tick_floor_bps"] == pytest.approx(10_000 * tick_floor(100.0, when) / 100.0)
    assert row["tick_floor_bps"] == pytest.approx(0.5)      # a half-penny on $100
    # And with no date at all it still answers, with the strict floor.
    assert per_name(good.drop(columns=["when"])).iloc[0]["tick_floor_bps"] == pytest.approx(1.0)
