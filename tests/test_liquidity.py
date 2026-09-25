"""Rules that cannot bind yet, written from principle and saying so.

Over the 32 cached symbols the thinnest name turns over $212M a day and the
cheapest trades at $39, so every floor here excludes exactly zero of them.
That is the honest state of this filter: it is correct, it is tested, and it
starts to matter when phase 16 widens the universe. Tests are therefore about
the SHAPE of each rule, not about a measured cut.
"""
import math

import pandas as pd
import pytest

from analysis.risk_engine import (DEFAULT_RISK_LIMITS, LIQUIDITY, evaluate_trade,
                                  liquidity_refusal, participation_shares)
from data.quotes import dollar_volume, latest_quote, liquidity_reading

PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
ACCOUNT = {"equity": 100_000, "last_equity": 100_000, "equity_change": 0.0, "realized_pnl": 0.0}
HEALTHY = {"price": 100.0, "dollar_volume": 500e6, "spread": 0.02}


def decide(liquidity):
    return evaluate_trade(PLAN, "TEST", ACCOUNT, liquidity=liquidity, day_type="TREND_UP")


# --- the three refusals ------------------------------------------------------

def test_a_healthy_name_passes():
    assert decide(HEALTHY)["approved"]


def test_below_five_dollars_is_refused():
    """Reg T marginability: below it, borrow, increments and spreads all change."""
    decision = decide({**HEALTHY, "price": 3.0})
    assert not decision["approved"] and "below the $5.00 floor" in decision["reasons"][0]


def test_a_thin_tape_is_refused():
    decision = decide({**HEALTHY, "dollar_volume": 8e6})
    assert not decision["approved"] and "on a normal day" in decision["reasons"][0]


def test_a_wide_quote_is_refused():
    decision = decide({**HEALTHY, "spread": 0.35})
    assert not decision["approved"] and "paid as a toll" in decision["reasons"][0]


# --- the spread is judged against the risk, not in cents ---------------------

def test_the_same_spread_passes_on_a_wider_stop_and_fails_on_a_tighter_one():
    """A toll of $0.15 is cheap against $2.00 of risk and ruinous against $0.20."""
    wide = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.00}}
    tight = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 0.20}}
    liquidity = {**HEALTHY, "spread": 0.15}
    assert evaluate_trade(wide, "TEST", ACCOUNT, liquidity=liquidity, day_type="TREND_UP")["approved"]
    assert not evaluate_trade(tight, "TEST", ACCOUNT, liquidity=liquidity,
                              day_type="TREND_UP")["approved"]


def test_the_limit_is_the_configured_share_of_one_r():
    risk = 2.0
    allowed = LIQUIDITY["max_spread_r_fraction"] * risk
    assert liquidity_refusal("TEST", {**HEALTHY, "spread": allowed}, risk) is None
    assert liquidity_refusal("TEST", {**HEALTHY, "spread": allowed * 1.01}, risk)


def test_reusing_the_minimum_reward_risk_alone_would_be_absurd():
    """At a 2R target, (2-x)/(1+x) >= 1.0 allows x <= 0.5 -- half of 1R as a
    toll. That says min_reward_risk = 1.0 is low, not that spreads may be wide."""
    from core.config import CONFIG

    target, minimum = CONFIG["entry"]["target_2_r"], CONFIG["entry"]["min_reward_risk"]
    implied = (target - minimum) / (1 + minimum)
    assert implied > LIQUIDITY["max_spread_r_fraction"], "the explicit cap must be the tighter one"
    assert implied == pytest.approx(0.5)


# --- participation caps size, it does not refuse -----------------------------

def test_participation_caps_shares_rather_than_refusing():
    shares = participation_shares({"dollar_volume": 1e6}, entry=100.0)
    assert shares == math.floor(1e6 * LIQUIDITY["max_participation_pct"] / 100.0) == 100


def test_participation_cannot_bind_on_this_account_and_here_is_where_it_would():
    """With a $20M floor and a 10% position cap, the position cap is always the
    tighter one until equity is in the millions. Stating the crossing point is
    the honest version of "this rule does nothing today"."""
    allowed_notional = LIQUIDITY["min_dollar_volume"] * LIQUIDITY["max_participation_pct"]
    crossing_equity = allowed_notional / DEFAULT_RISK_LIMITS["max_position_pct"]
    assert crossing_equity == pytest.approx(2_000_000)
    assert ACCOUNT["equity"] < crossing_equity


def test_no_volume_means_no_participation_cap():
    assert participation_shares({}, entry=100.0) == math.inf
    assert participation_shares(None, entry=100.0) == math.inf


# --- absence is absence, not approval ----------------------------------------

def test_nothing_supplied_says_so_out_loud():
    decision = decide(None)
    assert decision["approved"]
    assert any("NOT applied" in reason for reason in decision["reasons"])


def test_a_missing_piece_only_silences_its_own_rule():
    """No quote must not make a liquid stock look illiquid."""
    decision = decide({"price": 100.0, "dollar_volume": 500e6})
    assert decision["approved"]
    thin = decide({"price": 3.0})
    assert not thin["approved"], "the price rule still works without volume or a quote"


# --- the reading -------------------------------------------------------------

def bars(closes, volumes):
    index = pd.date_range("2026-09-01", periods=len(closes), freq="D", tz="UTC")
    return pd.DataFrame({"close": closes, "volume": volumes}, index=index)


def test_dollar_volume_uses_the_median_not_the_mean():
    """One earnings day can triple a mean and keep a thin name looking tradable."""
    frame = bars([10.0] * 5, [1_000, 1_000, 1_000, 1_000, 1_000_000])
    assert dollar_volume(frame) == 10_000
    assert (frame["close"] * frame["volume"]).mean() > 2_000_000


def test_an_empty_history_has_no_volume():
    assert dollar_volume(bars([], [])) is None
    assert dollar_volume(None) is None


def test_a_quote_that_cannot_be_read_is_none_not_a_number():
    class Broken:
        def get_stock_latest_quote(self, request):
            raise ConnectionError("no")

    assert latest_quote("TEST", client=Broken()) is None


def test_a_nonsensical_quote_is_refused_rather_than_used():
    from types import SimpleNamespace

    class Crossed:
        def get_stock_latest_quote(self, request):
            return {"TEST": SimpleNamespace(bid_price=10.0, ask_price=9.0, timestamp=None)}

    assert latest_quote("TEST", client=Crossed()) is None


def test_the_reading_keeps_volume_and_quote_apart():
    frame = bars([100.0] * 5, [1_000_000] * 5)
    reading = liquidity_reading("TEST", frame, quote={"spread": 0.01, "mid": 100.0, "as_of": None})
    assert reading["dollar_volume"] == 100_000_000
    assert reading["price"] == 100.0 and reading["spread"] == 0.01


def test_a_one_sided_book_is_not_a_broken_one(caplog):
    """Outside regular hours IEX often carries only a bid. That is the clock,
    not bad data, and the log must not blame the data for it."""
    from types import SimpleNamespace

    class OneSided:
        def get_stock_latest_quote(self, request):
            return {"TEST": SimpleNamespace(bid_price=333.21, ask_price=0.0, timestamp=None)}

    with caplog.at_level("INFO"):
        assert latest_quote("TEST", client=OneSided()) is None
    assert "only one side of the book" in caplog.text
    assert "nonsensical" not in caplog.text
    assert not [record for record in caplog.records if record.levelname == "WARNING"]


def test_a_crossed_quote_really_is_a_warning(caplog):
    from types import SimpleNamespace

    class Crossed:
        def get_stock_latest_quote(self, request):
            return {"TEST": SimpleNamespace(bid_price=10.0, ask_price=9.0, timestamp=None)}

    with caplog.at_level("INFO"):
        assert latest_quote("TEST", client=Crossed()) is None
    assert "crossed quote" in caplog.text


def test_a_quote_already_looked_up_is_not_looked_up_again():
    """`quote=None` means "there is none, I checked", not "go and find one"."""
    calls = []

    class Counting:
        def get_stock_latest_quote(self, request):
            calls.append(1)
            raise ConnectionError("should not be reached")

    frame = bars([100.0] * 5, [1_000_000] * 5)
    reading = liquidity_reading("TEST", frame, quote=None, client=Counting())
    assert calls == [] and "spread" not in reading
    liquidity_reading("TEST", frame, client=Counting())
    assert calls == [1], "omitting the quote should still look one up"
