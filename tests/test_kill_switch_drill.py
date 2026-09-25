"""The drill itself has to be right, or it proves nothing on the real account.

No network here, so the broker is a fake that behaves the way Alpaca does:
a submitted order shows up in the open orders, and cancelling empties them.
"""
from types import SimpleNamespace

import pytest

from risk import kill_switch
from scripts.kill_switch_drill import DrillRefused, drill


class Enum:
    def __init__(self, value):
        self.value = value


class Broker:
    """Submits, lists and cancels -- and can be told to do one of them badly."""

    def __init__(self, paper=True, cancel_works=True):
        self.orders, self.cancel_works, self.paper = [], cancel_works, paper

    def get_account(self):
        return SimpleNamespace(status=Enum("ACTIVE"), currency="USD", equity="100000",
                               last_equity="100000", cash="100000", buying_power="400000",
                               daytrading_buying_power="400000", pattern_day_trader=False,
                               daytrade_count="0", trading_blocked=False,
                               account_blocked=False, shorting_enabled=True)

    def get_all_positions(self):
        return []

    def get_orders(self):
        return list(self.orders)

    def submit_order(self, request):
        order = SimpleNamespace(id="order-1", symbol="AAPL", side=Enum("buy"), qty="1",
                                filled_qty="0", order_type=Enum("limit"), status=Enum("new"),
                                client_order_id="drill", submitted_at=None)
        self.orders.append(order)
        return order

    def cancel_orders(self):
        if not self.cancel_works:
            raise ConnectionError("the broker did not answer")
        cancelled, self.orders = self.orders, []
        return cancelled


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr("scripts.kill_switch_drill.time.sleep", lambda seconds: None)


def place(client, symbol, limit_price=1.0):
    return client.submit_order(None)


def test_a_passing_drill_places_an_order_and_finds_it_gone():
    broker = Broker()
    report = drill(client=broker, symbol="AAPL", place=place)
    assert report["passed"], report["steps"]
    assert dict((name, ok) for name, ok, _ in report["steps"]) == {
        "account read": True, "order placed": True, "switch engaged": True,
        "orders cancelled": True, "risk engine refuses": True, "whole drill under 10 s": True}
    assert broker.orders == []


def test_the_drill_leaves_the_switch_engaged():
    """A script that cleaned up after itself would be the hole we are closing."""
    drill(client=Broker(), symbol="AAPL", place=place)
    assert kill_switch.is_engaged()


def test_a_broker_that_will_not_cancel_fails_the_drill():
    report = drill(client=Broker(cancel_works=False), symbol="AAPL", place=place)
    assert not report["passed"]
    assert report["errors"], "a silent failure here would be the worst outcome of all"
    assert kill_switch.is_engaged(), "entries are blocked even so"


def test_it_refuses_to_run_when_the_switch_is_already_engaged():
    """Otherwise it ends by telling you to release a switch someone meant."""
    kill_switch.engage("a real problem", client=Broker())
    with pytest.raises(DrillRefused, match="already engaged"):
        drill(client=Broker(), symbol="AAPL", place=place)
    assert kill_switch.state()["reason"] == "a real problem"


def test_the_risk_engine_step_really_is_the_switch_talking():
    report = drill(client=Broker(), symbol="AAPL", place=place)
    reason = dict((name, detail) for name, _, detail in report["steps"])["risk engine refuses"]
    assert "kill switch is engaged" in reason
