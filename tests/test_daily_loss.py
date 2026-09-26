"""The day's loss must count what is still open -- and only ever tighten.

Three positions open and bleeding used to read as a flat day, because only
closed trades were counted, and the fourth trade was waved through. These tests
pin the fix, and pin the half of it that is easy to get backwards: open PROFIT
must never buy more trading, because profit that has not been taken can
evaporate between one bar and the next.
"""
import pytest

from types import SimpleNamespace

MARKET_CONTEXT = {"market_regime": "BULL"}
OPEN_SESSION = {"phase": "CORE", "is_trading_day": True, "is_open": True,
                "minutes_since_open": 120.0, "minutes_to_close": 240.0,
                "early_close": False, "day_type": "TREND_UP"}
BROKER_ASSET = {"symbol": "AAPL", "tradable": True, "shortable": True,
                "easy_to_borrow": True, "marginable": True}

from analysis.risk_engine import daily_pnl_view, evaluate_trade

LONG_PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
LIMIT = 0.02                # [risk].max_daily_loss_pct


def account(closed=0.0, still_open=0.0, start=100_000.0):
    """An account whose day is `closed` realized and `still_open` unrealized."""
    total = closed + still_open
    return {"equity": start + total, "last_equity": start,
            "equity_change": total, "realized_pnl": closed,
            "positions": [], "open_orders": []}


def test_open_loss_now_counts_against_the_day():
    """The whole point: -$300 closed and -$2,200 open is a $2,500 day, not $300."""
    decision = evaluate_trade(LONG_PLAN, "TEST", account(closed=-300, still_open=-2_200))
    assert not decision["approved"] and decision["shares"] == 0
    assert "2,500.00" in decision["reasons"][0]


def test_that_same_day_used_to_be_approved():
    """The old reading -- closed trades only -- would have let this through."""
    old_view = evaluate_trade(LONG_PLAN, "TEST",
                              {"equity": 97_500, "daily_realized_pnl": -300})
    assert old_view["approved"], "the old rule really was blind to open losses"


def test_open_profit_never_unlocks_more_trading():
    """Closed -$2,600, open +$1,600. The day nets -$1,000, but $2,600 is gone."""
    decision = evaluate_trade(LONG_PLAN, "TEST", account(closed=-2_600, still_open=1_600))
    assert not decision["approved"]
    assert "2,600.00" in decision["reasons"][0]


def test_a_winning_day_is_not_a_losing_one():
    assert evaluate_trade(LONG_PLAN, "TEST", account(closed=200, still_open=1_300))["approved"]


def test_a_small_loss_still_trades():
    assert evaluate_trade(LONG_PLAN, "TEST", account(closed=-100, still_open=-400))["approved"]


def test_limit_is_a_share_of_equity_at_the_open_not_equity_now():
    """A limit measured against falling equity is one nobody can state in advance."""
    day = daily_pnl_view(account(closed=-1_990, start=100_000))
    assert day["start_equity"] == 100_000
    # 2% of the open = $2,000; 2% of equity NOW ($98,010) would be $1,960.20.
    assert evaluate_trade(LONG_PLAN, "TEST", account(closed=-1_990))["approved"]
    assert not evaluate_trade(LONG_PLAN, "TEST", account(closed=-2_000))["approved"]


def test_an_account_that_only_knows_what_it_closed_still_works():
    """Backwards compatible: no equity_change means the old reading, unchanged."""
    day = daily_pnl_view({"equity": 100_000, "daily_realized_pnl": -500})
    assert day == {"start_equity": 100_000.0, "total": -500.0, "realized": -500.0,
                   "open": 0.0, "worst": -500.0}


def test_missing_last_equity_falls_back_to_current_equity():
    day = daily_pnl_view({"equity": 50_000, "last_equity": 0.0, "equity_change": -100,
                          "realized_pnl": -100})
    assert day["start_equity"] == 50_000


@pytest.mark.parametrize("closed,still_open", [(-3_000, 2_900), (-100, -2_500),
                                               (-2_500, -100), (0, -2_001)])
def test_the_new_rule_never_approves_what_the_old_one_rejected(closed, still_open):
    """The whole change can only reject more often -- which is why it is safe."""
    new = evaluate_trade(LONG_PLAN, "TEST", account(closed=closed, still_open=still_open))
    old = evaluate_trade(LONG_PLAN, "TEST",
                         {"equity": 100_000 + closed + still_open, "daily_realized_pnl": closed})
    assert not (new["approved"] and not old["approved"])


def test_every_rejection_still_reports_the_day():
    """main() prints the day on every path, so every path must carry it."""
    for plan, kwargs in [({"action": "WAIT", "risk_plan": None}, {}),
                         (LONG_PLAN, {"positions": [{"symbol": "TEST", "market_value": 1}]}),
                         (LONG_PLAN, {"open_orders": [{"symbol": "TEST"}]})]:
        decision = evaluate_trade(plan, "TEST", account(), **kwargs)
        assert not decision["approved"]
        assert set(decision["day"]) == {"start_equity", "total", "realized", "open", "worst"}


def test_the_printed_report_formats_on_every_path(monkeypatch, caplog):
    """The command Saber runs must not die formatting a line it has never printed.

    No network here, so the two analysts and the broker are stubbed. Logging is
    stubbed too: a test must never write into the real logs/ directory.
    """
    import sys
    from types import SimpleNamespace

    import core.logging_setup
    import analysis.risk_engine as engine

    monkeypatch.setattr(core.logging_setup, "setup_logging", lambda *a, **k: None)
    monkeypatch.setattr(engine, "analyze_symbol", lambda symbol: LONG_PLAN)
    monkeypatch.setattr(engine, "analyze_regime", lambda: (
        SimpleNamespace(abstain=False, confidence=0.4, summary=lambda: "regime SPY LONG +76.0"),
        {"market_regime": "BULL"}))

    monkeypatch.setattr(engine, "MultiTimeframeDataEngine",
                        lambda *a, **k: SimpleNamespace(fetch_bars=lambda *b, **c: None))
    monkeypatch.setattr(engine, "liquidity_reading",
                        lambda *a, **k: {"price": 100.0, "dollar_volume": 500e6, "spread": 0.02})
    monkeypatch.setattr(engine, "analyze_intraday_regime",
                        lambda *a, **k: {"day_type": "TREND_UP"})
    monkeypatch.setattr(engine, "session_window", lambda *a, **k: {"phase": "CORE", "is_trading_day": True, "is_open": True, "minutes_since_open": 120.0, "minutes_to_close": 240.0, "early_close": False, "day_type": "TREND_UP"})

    for name, state in [("flat", account()),
                        ("open loss over the limit", account(closed=-300, still_open=-2_200)),
                        ("open profit masking a loss", account(closed=-2_600, still_open=1_600))]:
        monkeypatch.setattr(engine, "snapshot", lambda state=state: state)
        monkeypatch.setattr(sys, "argv", ["risk_engine.py"])
        caplog.clear()
        with caplog.at_level("INFO"):
            engine.main()
        printed = caplog.text
        assert "Day so far" in printed and "Daily loss limit" in printed, name
        assert "$2,000.00 (2.0% of $100,000.00 at the open)" in printed, name
