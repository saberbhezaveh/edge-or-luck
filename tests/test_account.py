"""The risk engine sizes against the real book, or it stops."""
from types import SimpleNamespace

import pytest

import analysis.risk_engine as risk_engine
from core.config import CONFIG
from data import account as account_module
from data.account import AccountError, order_row, position_row, snapshot


class Enum:
    """Stands in for alpaca's enums, which carry the name in `.value`."""

    def __init__(self, value):
        self.value = value


def alpaca_account(**changes):
    fields = dict(status=Enum("ACTIVE"), currency="USD", equity="101000.50",
                  last_equity="100000.00", cash="50000.25", buying_power="200000.00",
                  daytrading_buying_power="400000.00", pattern_day_trader=False,
                  daytrade_count="1", trading_blocked=False, account_blocked=False,
                  shorting_enabled=True)
    fields.update(changes)
    return SimpleNamespace(**fields)


def alpaca_position(symbol="AAPL", side="long", quantity="10", market_value="3400.0",
                    intraday_pl="20.0"):
    return SimpleNamespace(symbol=symbol, side=Enum(side), qty=quantity,
                           avg_entry_price="338.00", market_value=market_value,
                           cost_basis="3380.0", unrealized_pl="20.0",
                           unrealized_intraday_pl=intraday_pl)


def alpaca_order(symbol="AAPL", status="new", side="buy"):
    return SimpleNamespace(symbol=symbol, side=Enum(side), qty="10", filled_qty="0",
                           order_type=Enum("limit"), status=Enum(status),
                           client_order_id="abc", submitted_at=None)


class Client:
    def __init__(self, account=None, positions=(), orders=(), error=None):
        self.account, self.positions, self.orders, self.error = (
            account or alpaca_account(), list(positions), list(orders), error)

    def _maybe_fail(self):
        if self.error:
            raise self.error

    def get_account(self):
        self._maybe_fail()
        return self.account

    def get_all_positions(self):
        self._maybe_fail()
        return self.positions

    def get_orders(self):
        self._maybe_fail()
        return self.orders


# ---------------------------------------------------------------- reading it

def test_the_snapshot_carries_what_a_risk_decision_could_depend_on():
    reading = snapshot(Client())
    assert reading["equity"] == 101000.50 and reading["cash"] == 50000.25
    assert reading["buying_power"] == 200000.0 and reading["status"] == "ACTIVE"
    assert reading["daytrade_count"] == 1 and reading["paper"] is True


def test_the_days_change_is_equity_against_the_previous_close():
    assert snapshot(Client())["equity_change"] == 1000.50


def test_a_short_positions_exposure_is_still_capital_at_risk():
    """Its market value is negative at the broker; exposure is not."""
    row = position_row(alpaca_position(side="short", quantity="-10", market_value="-3400.0"))
    assert row["market_value"] == 3400.0 and row["quantity"] == -10.0 and row["side"] == "short"


def test_a_position_carries_its_real_sector():
    assert position_row(alpaca_position())["sector"] == "Technology"      # AAPL
    assert position_row(alpaca_position(symbol="XOM"))["sector"] == "Energy"


def test_an_unmapped_holding_has_no_sector_rather_than_a_shared_one():
    """None, not "UNKNOWN": an absent sector must not look like a sector that
    several unrelated names happen to share."""
    assert position_row(alpaca_position(symbol="ZZZZ"))["sector"] is None


def test_only_orders_that_are_still_open_are_counted():
    client = Client(orders=[alpaca_order(status="new"), alpaca_order(symbol="MSFT", status="filled"),
                            alpaca_order(symbol="NVDA", status="canceled"),
                            alpaca_order(symbol="TSLA", status="partially_filled")])
    symbols = {order["symbol"] for order in snapshot(client)["open_orders"]}
    assert symbols == {"AAPL", "TSLA"}


def test_an_order_is_read_into_plain_fields():
    row = order_row(alpaca_order())
    assert row["symbol"] == "AAPL" and row["side"] == "buy" and row["type"] == "limit"
    assert row["status"] == "new" and row["quantity"] == 10.0


def test_a_broker_that_cannot_be_reached_raises_rather_than_returning_an_empty_account():
    """Sizing against an imaginary balance is worse than stopping."""
    with pytest.raises(AccountError, match="could not read the Alpaca account"):
        snapshot(Client(error=RuntimeError("connection refused")))


def test_without_keys_there_is_no_client(monkeypatch):
    monkeypatch.setattr(account_module, "load_dotenv", lambda *args, **kwargs: None, raising=False)
    monkeypatch.setenv("ALPACA_API_KEY", "")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "")
    with pytest.raises(AccountError, match="must be set in .env"):
        account_module.trading_client()


# ---------------------------------------------------------------- what it changes

def plan():
    return {"action": "LONG", "risk_plan": {"entry": 100.0, "stop_loss": 99.0, "target_1": 101.0,
                                            "target_2": 102.0, "risk_per_share": 1.0,
                                            "reward_risk_target_2": 2.0}}


def test_a_real_open_position_in_the_symbol_blocks_a_second_one():
    live = snapshot(Client(positions=[alpaca_position("AAPL")]))
    decision = risk_engine.evaluate_trade(plan(), "AAPL", live, positions=live["positions"])
    assert not decision["approved"]
    assert any("already exists in AAPL" in reason for reason in decision["reasons"])


def test_an_unfilled_order_is_a_position_waiting_to_happen():
    live = snapshot(Client(orders=[alpaca_order("AAPL")]))
    decision = risk_engine.evaluate_trade(plan(), "AAPL", live, open_orders=live["open_orders"])
    assert not decision["approved"]
    assert any("order is already open in AAPL" in reason for reason in decision["reasons"])


def test_an_order_in_another_symbol_blocks_nothing():
    live = snapshot(Client(orders=[alpaca_order("MSFT")]))
    decision = risk_engine.evaluate_trade(plan(), "AAPL", live, open_orders=live["open_orders"])
    assert decision["approved"] and decision["shares"] > 0


def test_a_blocked_account_may_not_trade_at_all():
    for blocked in ("trading_blocked", "account_blocked"):
        live = snapshot(Client(alpaca_account(**{blocked: True})))
        decision = risk_engine.evaluate_trade(plan(), "AAPL", live)
        assert not decision["approved"]
        assert any("Trading is blocked" in reason for reason in decision["reasons"])


def test_the_real_book_is_what_the_exposure_limits_now_measure():
    """Three rules that could never bite against a pretend account with no positions."""
    equity = 101000.50
    crowded = [alpaca_position(f"SYM{i}", market_value=str(equity * 0.12)) for i in range(4)]
    live = snapshot(Client(positions=crowded))
    decision = risk_engine.evaluate_trade(plan(), "AAPL", live, positions=live["positions"])
    assert decision["portfolio_exposure_before"] == pytest.approx(equity * 0.48, rel=1e-3)
    assert decision["shares"] < 100                  # what is left under the 50% portfolio cap


def test_the_pretend_account_is_still_there_for_demonstrations():
    account, sector, label = risk_engine.demo_account()
    assert account["equity"] == CONFIG["risk"]["demo"]["equity"]
    assert account["positions"] == [] and account["open_orders"] == []
    assert sector == CONFIG["risk"]["demo"]["sector"] and "DEMO" in label


def test_the_day_splits_into_closed_and_still_open():
    """equity_change is the whole day; what the open book did is measurable."""
    client = Client(account=alpaca_account(equity="99000.00", last_equity="100000.00"),
                    positions=[alpaca_position(intraday_pl="-700.0"),
                               alpaca_position(symbol="MSFT", intraday_pl="-100.0")])
    state = snapshot(client=client)
    assert state["equity_change"] == -1000.0
    assert state["open_pnl"] == -800.0
    assert state["realized_pnl"] == -200.0      # the rest was closed today


def test_open_pnl_is_todays_move_not_pnl_since_entry():
    """A position held overnight has two different P&Ls; only one is today's."""
    client = Client(positions=[alpaca_position(intraday_pl="5.0")])
    position = snapshot(client=client)["positions"][0]
    assert position["unrealized_pl"] == 20.0        # since entry
    assert position["unrealized_intraday_pl"] == 5.0  # since the previous close


def test_a_flat_book_makes_the_whole_day_realized():
    state = snapshot(client=Client(account=alpaca_account(equity="99500.00",
                                                          last_equity="100000.00")))
    assert state["open_pnl"] == 0.0 and state["realized_pnl"] == -500.0
