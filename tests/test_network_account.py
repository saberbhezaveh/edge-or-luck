"""Live check: the Alpaca paper account really answers, and answers sanely.

    RUN_NETWORK_TESTS=1 python -m pytest tests/test_network_account.py
"""
import pytest

from data.account import snapshot


@pytest.mark.network
def test_the_paper_account_answers():
    account = snapshot()
    assert account["paper"] is True
    assert account["status"] == "ACTIVE", f"account status is {account['status']}"
    assert account["equity"] > 0 and account["cash"] >= 0
    assert account["buying_power"] >= 0
    assert not account["account_blocked"], "the account is blocked"


@pytest.mark.network
def test_positions_and_orders_come_back_in_the_shape_the_risk_engine_expects():
    account = snapshot()
    for position in account["positions"]:
        assert position["symbol"] == position["symbol"].upper()
        assert position["market_value"] >= 0        # exposure, never negative
        assert "sector" in position
    for order in account["open_orders"]:
        assert order["symbol"] == order["symbol"].upper()
        assert order["quantity"] >= order["filled_quantity"]


@pytest.mark.network
def test_the_risk_engine_can_size_against_it():
    from analysis.risk_engine import evaluate_trade

    account = snapshot()
    plan = {"action": "LONG", "risk_plan": {"entry": 100.0, "stop_loss": 99.0, "target_1": 101.0,
                                            "target_2": 102.0, "risk_per_share": 1.0,
                                            "reward_risk_target_2": 2.0}}
    decision = evaluate_trade(plan, "ZZZZ", account, positions=account["positions"],
                              open_orders=account["open_orders"])
    assert decision["shares"] >= 0
    assert decision["max_risk_dollars"] == pytest.approx(
        account["equity"] * 0.005, rel=1e-6)
