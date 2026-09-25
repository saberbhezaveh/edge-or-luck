"""Automatic stops, each with a declared promise about how long it lasts.

    python risk/breakers.py

A breaker is not one thing. Stopping until the data comes back, stopping for
the rest of a bad day, and stopping until a person looks at it are three
different promises, and collapsing them into one boolean produces either a
system that shrugs off a month of losses or one that sulks after a dropped
packet. So every breaker declares a **tier**:

    condition — blocks entries while it is true; clears itself when it is not
    session   — locks the rest of today; tomorrow starts clean
    kill      — throws the kill switch, and only a person clears it

The mapping follows one rule: **the longer the evidence window, the harder the
lock.** A burst of API errors is seconds of evidence and means the network
hiccuped. A monthly drawdown is a month of evidence and probably means the
strategy is wrong -- and code running that strategy must not be allowed to
forgive that by itself.

Nothing here latches in memory. `session` breakers read the record, which is
why they clear at the next session without anyone resetting anything, and why
a restart cannot lose one. The only state that outlives a process is the kill
switch file, which is the one that is supposed to.
"""
import argparse
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG                    # noqa: E402
from core.timestamps import moment, now, utc      # noqa: E402
from risk import kill_switch                      # noqa: E402

log = logging.getLogger("risk.breakers")

BREAKERS = CONFIG["breakers"]
TIERS = ("condition", "session", "kill")
LOSS_EXITS = ("stop",)          # a labelled outcome that lost; `horizon` can be either


@dataclass(frozen=True)
class Trip:
    """One breaker, tripped, with the numbers that tripped it."""

    breaker: str
    tier: str
    reason: str
    limit: float = None
    actual: float = None
    detail: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.tier not in TIERS:
            raise ValueError(f"tier must be one of {TIERS}, not {self.tier!r}")

    def row(self, run_id=None, at=None):
        from db.journal import to_json

        return {"run_id": run_id, "at": utc(at or now()), "breaker": self.breaker,
                "tier": self.tier, "reason": self.reason, "limit_value": self.limit,
                "actual_value": self.actual, "detail": to_json(self.detail)}


def _setting(name):
    return BREAKERS[name]


def consecutive_losses(evidence):
    """N losing trades in a row *today*. Locks the day, not the week.

    Read as "did it ever happen today", not "is it true right now": a win after
    the third loss does not un-happen the third loss, and a breaker that could
    be talked out of itself by one lucky exit is not a breaker. Scanning only
    today is also what makes the lock expire on its own at the next session.
    """
    setting = _setting("consecutive_losses")
    if not setting["enabled"]:
        return None
    outcomes = list(evidence.get("outcomes_today") or ())
    limit = int(setting["count"])
    streak = longest = 0
    for exit_reason in outcomes:
        streak = streak + 1 if exit_reason in LOSS_EXITS else 0
        longest = max(longest, streak)
    if longest < limit:
        return None
    return Trip("consecutive_losses", "session",
                f"{longest} losing trades in a row today (limit {limit}): today is not working.",
                limit=limit, actual=longest, detail={"outcomes_today": outcomes})


def drawdown(evidence):
    """Peak-to-now over a week and a month. The only breaker that needs a person.

    With too few equity points it has **no opinion** -- it does not trip. A
    drawdown breaker with no history knows nothing, and throwing a permanent
    switch on an absence of evidence would be the wrong kind of caution.
    """
    setting = _setting("drawdown")
    if not setting["enabled"]:
        return None
    history = evidence.get("equity_history") or {}
    points = sorted((moment(when), float(value)) for when, value in dict(history).items())
    if len(points) < int(setting["min_sessions"]):
        return None
    latest_at, latest = points[-1]
    for window_days, key in ((30, "monthly_pct"), (7, "weekly_pct")):
        cutoff = latest_at - _days(window_days)
        inside = [value for when, value in points if when >= cutoff]
        peak = max(inside)
        fall = 0.0 if peak <= 0 else (peak - latest) / peak
        limit = float(setting[key])
        if fall >= limit:
            return Trip("drawdown", "kill",
                        f"equity is {fall:.1%} below its {window_days}-day peak "
                        f"(limit {limit:.0%}): a person needs to look at this before it trades again.",
                        limit=limit, actual=round(fall, 4),
                        detail={"window_days": window_days, "peak": peak, "equity": latest,
                                "sessions": len(inside)})
    return None


def _days(count):
    import pandas as pd

    return pd.Timedelta(days=count)


def stale_data(evidence):
    """Data older than the limit, **while the market is open**.

    A closed market is not stale data: every bar is old at 3 a.m. and nothing
    is wrong. Without knowing the session is open this breaker says nothing.
    """
    setting = _setting("stale_data")
    if not setting["enabled"] or not evidence.get("market_open"):
        return None
    data_as_of = evidence.get("data_as_of")
    if data_as_of is None:
        return None
    age = (moment(evidence.get("at") or now()) - moment(data_as_of)).total_seconds() / 60.0
    limit = float(setting["max_age_minutes"])
    if age < limit:
        return None
    return Trip("stale_data", "condition",
                f"the newest data is {age:.0f} minutes old with the market open "
                f"(limit {limit:.0f}): decide on nothing until it catches up.",
                limit=limit, actual=round(age, 1), detail={"data_as_of": utc(data_as_of)})


def api_errors(evidence):
    """Repeated failures in a short window: the connection, not the market."""
    setting = _setting("api_errors")
    if not setting["enabled"]:
        return None
    at = moment(evidence.get("at") or now())
    window = _days(0) + _days(float(setting["window_minutes"]) / (24 * 60))
    recent = [moment(when) for when in (evidence.get("api_errors") or ())]
    inside = [when for when in recent if at - when <= window]
    limit = int(setting["count"])
    if len(inside) < limit:
        return None
    return Trip("api_errors", "condition",
                f"{len(inside)} API failures in {setting['window_minutes']} minutes "
                f"(limit {limit}): the problem is this end, not the trade.",
                limit=limit, actual=len(inside),
                detail={"window_minutes": setting["window_minutes"]})


def extreme_volatility(evidence):
    """A high percentile AND a high level. Either alone is a false alarm.

    Over 9,028 sessions the 95th percentile on its own fired 7.40% of the time,
    with VIX anywhere from 14.6 to 82.7 -- half of those were calm markets that
    had merely stopped being very calm, and refusing to trade in a calm market
    is not risk control. Requiring both leaves 3.68% of sessions, and they fall
    in 1998, 2001-02, 2008, 2011, 2020 and 2022.
    """
    setting = _setting("extreme_volatility")
    if not setting["enabled"]:
        return None
    percentile, level = evidence.get("vix_percentile"), evidence.get("vix_level")
    if percentile is None or level is None:
        return None
    min_percentile, min_level = float(setting["vix_percentile"]), float(setting["vix_level"])
    if percentile < min_percentile or level < min_level:
        return None
    return Trip("extreme_volatility", "condition",
                f"VIX {level:.1f} at its {percentile:.0f}th percentile "
                f"(needs both {min_percentile:.0f}th and {min_level:.0f}): "
                f"size is already cut, this stops entry.",
                limit=min_level, actual=level,
                detail={"vix_percentile": percentile, "vix_level": level})


ALL = (consecutive_losses, drawdown, stale_data, api_errors, extreme_volatility)


def evaluate(evidence):
    """Every breaker, in order. Returns the trips; changes nothing."""
    return [trip for trip in (breaker(dict(evidence)) for breaker in ALL) if trip]


def enforce(trips, connection=None, run_id=None, client=None):
    """Record every trip, and throw the kill switch for the ones that mean it.

    Recording comes first and happens for every tier, including the ones that
    clear by themselves -- every breaker records its event. A condition that
    blocked trading for ten minutes and then vanished is exactly the kind of
    thing nobody remembers and everybody needs later.
    """
    if connection is not None:
        record(connection, trips, run_id=run_id)
    engaged = None
    for trip in trips:
        if trip.tier == "kill":
            engaged = kill_switch.engage(f"breaker {trip.breaker}: {trip.reason}",
                                         source="automatic", client=client)
            break
    return engaged


def record(connection, trips, run_id=None, at=None):
    """Append one row per trip. The table refuses updates and deletes."""
    ids = []
    for trip in trips:
        row = trip.row(run_id=run_id, at=at)
        columns = ", ".join(row)
        placeholders = ", ".join(f":{column}" for column in row)
        ids.append(connection.execute(
            f"INSERT INTO breaker_events ({columns}) VALUES ({placeholders})", row).lastrowid)
    return ids


def gather(account=None, regime=None, outcomes_today=(), api_error_times=(),
           data_as_of=None, market_open=None, equity_history=None, at=None):
    """Assemble what the breakers read, from whatever the caller actually has.

    Deliberately permissive: a missing input means the breaker that needs it
    says nothing, rather than the whole check refusing to run. A breaker that
    cannot see is silent, never a guess.
    """
    evidence = {"at": at or now(), "outcomes_today": list(outcomes_today),
                "api_errors": list(api_error_times), "data_as_of": data_as_of,
                "market_open": market_open, "equity_history": equity_history or {}}
    if regime is not None:
        evidence["vix_percentile"] = regime.get("vix_percentile")
        evidence["vix_level"] = regime.get("vix")
    if account is not None and not evidence["equity_history"]:
        evidence["equity_history"] = account.get("equity_history") or {}
    return evidence


def outcomes_today(connection, session_date=None, at=None):
    """Today's labelled outcomes for trades that were actually taken, in order.

    Hypothetical predictions are excluded on purpose: a trade that was not
    taken cannot have lost money, and cannot lock the day.
    """
    day = session_date or utc(at or now())[:10]
    rows = connection.execute(
        "SELECT o.exit_reason FROM outcomes o "
        "JOIN predictions p ON p.id = o.prediction_id "
        "WHERE p.hypothetical = 0 AND substr(o.resolved_at, 1, 10) = ? "
        "ORDER BY o.resolved_at, o.id", (day,)).fetchall()
    return [row[0] for row in rows]


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="Check the circuit breakers.")
    parser.add_argument("--explain", action="store_true", help="list every breaker and its tier")
    parser.add_argument("--record", action="store_true",
                        help="write every trip to the trading database (and throw the "
                             "kill switch if one of them is a kill-tier breaker)")
    arguments = parser.parse_args()
    setup_logging()

    log.info("=" * 70)
    log.info("CIRCUIT BREAKERS")
    log.info("=" * 70)
    if arguments.explain:
        for breaker in ALL:
            setting = _setting(breaker.__name__)
            log.info(f"{breaker.__name__:22} {'on ' if setting['enabled'] else 'off'} "
                     f" {breaker.__doc__.splitlines()[0]}")
        return

    from analysis.market_regime import load_vix

    vix = load_vix()
    evidence = gather(regime=vix)
    trips = evaluate(evidence)
    log.info(f"VIX               : {vix.get('vix')} at its {vix.get('vix_percentile')}th percentile")
    log.info(f"Tripped           : {len(trips)}")
    for trip in trips:
        log.warning(f"  [{trip.tier}] {trip.breaker}: {trip.reason}")
    if not trips:
        log.info("Nothing is tripped. (Only the inputs given here were checked.)")
    if arguments.record:
        from db.database import open_database
        from db.journal import recording

        connection = open_database()
        with recording(connection, "scan", notes="breaker check") as run_id:
            enforce(trips, connection=connection, run_id=run_id)
        log.info(f"Recorded          : {len(trips)} event(s) in the trading database")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "breakers")
