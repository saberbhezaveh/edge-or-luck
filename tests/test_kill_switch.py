"""A switch that resets itself is not a kill switch, it is a pause.

These tests pin the three properties the device is worth nothing without: it
lives on disk, it blocks entries before it touches the broker, and only a
person clears it.
"""
import json
import re
from pathlib import Path

import pytest

from analysis.risk_engine import evaluate_trade
from risk import kill_switch
from risk.kill_switch import KillSwitchEngaged

ROOT = Path(__file__).resolve().parents[1]
LONG_PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
ACCOUNT = {"equity": 100_000, "last_equity": 100_000, "equity_change": 0.0, "realized_pnl": 0.0}


class Broker:
    def __init__(self, fail_cancel=False):
        self.fail_cancel, self.cancelled, self.closed = fail_cancel, 0, 0

    def cancel_orders(self):
        if self.fail_cancel:
            raise ConnectionError("the network is down")
        self.cancelled += 1
        return [object(), object()]

    def close_all_positions(self, cancel_orders=True):
        self.closed += 1
        return [object()]


def test_a_fresh_system_is_not_engaged():
    assert kill_switch.state() is None and not kill_switch.is_engaged()


def test_engaging_writes_the_state_to_disk():
    kill_switch.engage("data looks wrong", client=Broker())
    record = json.loads(kill_switch.state_path().read_text())
    assert record["reason"] == "data looks wrong" and record["source"] == "manual"
    assert kill_switch.is_engaged()


def test_a_file_made_by_hand_counts_as_engaged():
    """`touch data/store/KILL_SWITCH` from any terminal must stop the system."""
    kill_switch.state_path().parent.mkdir(parents=True, exist_ok=True)
    kill_switch.state_path().touch()
    assert kill_switch.is_engaged()
    assert "by hand" in kill_switch.state()["reason"]


def test_an_unreadable_file_fails_towards_stopped():
    """In doubt, a safety device stops. It does not shrug and carry on."""
    kill_switch.state_path().parent.mkdir(parents=True, exist_ok=True)
    kill_switch.state_path().write_text("{ this is not json")
    assert kill_switch.is_engaged()


def test_the_state_is_read_from_disk_every_time():
    """A cached boolean would miss a switch thrown in another terminal."""
    assert not kill_switch.is_engaged()
    kill_switch.state_path().parent.mkdir(parents=True, exist_ok=True)
    kill_switch.state_path().write_text("{}")          # another shell, mid-run
    assert kill_switch.is_engaged()


def test_re_engaging_keeps_the_first_reason():
    """The first thing that went wrong is the one worth reading later."""
    kill_switch.engage("the original problem", client=Broker())
    report = kill_switch.engage("a later symptom", client=Broker())
    assert report["already_engaged"]
    assert kill_switch.state()["reason"] == "the original problem"


def test_engaging_cancels_open_orders():
    broker = Broker()
    report = kill_switch.engage("stop", client=broker)
    assert broker.cancelled == 1 and report["orders_cancelled"] == 2


def test_entries_are_blocked_even_when_the_broker_cannot_be_reached():
    """The point of writing the file first: cancelling is what tends to fail."""
    report = kill_switch.engage("network trouble", client=Broker(fail_cancel=True))
    assert report["entries_blocked"] and kill_switch.is_engaged()
    assert report["orders_cancelled"] is None
    assert any("cancel" in error for error in report["errors"])


def test_a_broker_that_cannot_be_built_still_leaves_the_switch_engaged():
    report = kill_switch.engage("everything is on fire")   # no client, no network
    assert kill_switch.is_engaged() and report["entries_blocked"]
    assert report["errors"], "an unreachable broker must be reported, not swallowed"


def test_positions_are_kept_by_default():
    """Liquidating is itself a trade; this switch exists to stop trading."""
    broker = Broker()
    report = kill_switch.engage("stop", client=broker)
    assert report["policy"] == "keep" and broker.closed == 0
    assert report["positions_closed"] is None


def test_flatten_is_opt_in():
    broker = Broker()
    report = kill_switch.engage("stop", client=broker, position_policy="flatten")
    assert broker.closed == 1 and report["positions_closed"] == 1


@pytest.mark.parametrize("kwargs", [{"source": "sneaky"}, {"position_policy": "sell_everything"}])
def test_nonsense_arguments_are_refused(kwargs):
    with pytest.raises(ValueError):
        kill_switch.engage("stop", client=Broker(), **kwargs)


def test_release_without_a_person_is_refused():
    kill_switch.engage("stop", client=Broker())
    with pytest.raises(KillSwitchEngaged):
        kill_switch.release()
    with pytest.raises(KillSwitchEngaged):
        kill_switch.release(confirmed="yes")       # truthy is not confirmation
    assert kill_switch.is_engaged()


def test_release_with_a_person_clears_it():
    kill_switch.engage("stop", client=Broker())
    previous = kill_switch.release(confirmed=True)
    assert previous["reason"] == "stop" and not kill_switch.is_engaged()


def test_releasing_a_clear_switch_is_harmless():
    assert kill_switch.release(confirmed=True) is None


def test_it_does_not_expire_with_age():
    """No new day, no timeout, no restart clears it."""
    kill_switch.state_path().parent.mkdir(parents=True, exist_ok=True)
    kill_switch.state_path().write_text(json.dumps(
        {"reason": "engaged long ago", "source": "manual", "engaged_at": "2020-01-01T00:00:00+00:00"}))
    assert kill_switch.is_engaged()


def test_nothing_in_the_codebase_releases_the_switch():
    """The rule, not the symptom: no automatic path may resume trading."""
    caller = re.compile(r"kill_switch\s*\.\s*release|from\s+risk\.kill_switch\s+import[^\n]*\brelease\b")
    offenders = []
    for path in ROOT.glob("*/*.py"):
        if path.parts[-2] in {"tests", ".venv"} or path == ROOT / "risk" / "kill_switch.py":
            continue
        if caller.search(path.read_text()):
            offenders.append(str(path.relative_to(ROOT)))
    assert not offenders, f"these release the kill switch automatically: {offenders}"


def test_require_clear_raises_where_a_rejection_is_not_enough():
    kill_switch.engage("stop", client=Broker())
    with pytest.raises(KillSwitchEngaged, match="kill switch is engaged"):
        kill_switch.require_clear()


def test_the_risk_engine_refuses_every_trade_while_it_is_engaged():
    assert evaluate_trade(LONG_PLAN, "TEST", ACCOUNT)["approved"]
    kill_switch.engage("stop trading", client=Broker())
    decision = evaluate_trade(LONG_PLAN, "TEST", ACCOUNT)
    assert not decision["approved"] and decision["shares"] == 0
    assert "kill switch is engaged" in decision["reasons"][0]


def test_the_switch_outranks_every_other_rule():
    """Engaged is engaged: not a WAIT, not a blocked account, nothing else shows."""
    kill_switch.engage("stop trading", client=Broker())
    decision = evaluate_trade({"action": "WAIT", "risk_plan": None}, "TEST",
                              {**ACCOUNT, "trading_blocked": True})
    assert len(decision["reasons"]) == 1 and "kill switch" in decision["reasons"][0]


def test_engaging_takes_a_moment_not_a_minute():
    """Engaging within seconds -- with the broker answering, it is instant."""
    assert kill_switch.engage("stop", client=Broker())["seconds"] < 2.0


def test_the_risk_engine_stops_before_it_analyses_anything(monkeypatch, caplog):
    """Stopped means now, not after the market data comes back."""
    import core.logging_setup
    import analysis.risk_engine as engine

    def refuse(*args, **kwargs):
        raise AssertionError("the kill switch must stop the run before any analysis")

    monkeypatch.setattr(core.logging_setup, "setup_logging", lambda *a, **k: None)
    monkeypatch.setattr(engine, "analyze_regime", refuse)
    monkeypatch.setattr(engine, "analyze_symbol", refuse)
    monkeypatch.setattr(engine, "snapshot", lambda: ACCOUNT)
    monkeypatch.setattr("sys.argv", ["risk_engine.py"])
    kill_switch.engage("stop everything", client=Broker())
    with caplog.at_level("INFO"):
        engine.main()
    assert "kill switch is engaged" in caplog.text
