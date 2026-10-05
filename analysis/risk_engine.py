"""Hard portfolio-risk gate for trade plans. It never submits an order.

    python analysis/risk_engine.py            against the real Alpaca paper account
    python analysis/risk_engine.py --demo     against the pretend account in [risk.demo]

Sized against a real book, three of these rules stop being decorative: portfolio
exposure, sector exposure and "you already hold this" can only bite when there
are real positions. A fourth is new here -- an open order in the symbol blocks a
second one, because an unfilled order is a position waiting to happen.
"""

import math
import logging
import sys
from pathlib import Path
from typing import NamedTuple


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.intraday_regime import analyze_intraday_regime
from core.decide import for_symbol
from brains.regime import analyze_regime
from core.config import CONFIG
from core.text import millions
from core.timestamps import minutes_between, moment, now
from data.account import equity_history, snapshot
from data.assets import asset_row
from data.multi_timeframe import MultiTimeframeDataEngine
from data.quotes import liquidity_reading
from data.sector_map import sector_of
from db.database import open_database
from db.reports import trading_history
from risk import breakers, kill_switch
from risk.event_blackout import blackout, calendar_state, estimate_next_earnings
from risk.session_rules import entry_refusal, session_window

log = logging.getLogger("analysis.risk_engine")


DEFAULT_RISK_LIMITS = {
    key: CONFIG["risk"][key]
    for key in (
        "risk_per_trade_pct",
        "max_daily_loss_pct",
        "max_position_pct",
        "max_portfolio_exposure_pct",
        "max_sector_exposure_pct",
        "max_correlated_risk_pct",
    )
}
_FROM_THE_MAP = object()
# A closed vocabulary, for the same reason setups have one: a report that groups
# by rule must not split on a typo, and "how often and why did Risk stop the
# AI" is
# unreadable if one rule appears under three spellings. The database enforces
# this list too (migration 0005), so adding a rule is a deliberate act.
RULES = ("kill_switch", "circuit_breaker", "session_rules", "event_blackout", "equity_non_positive",
         "no_qualified_plan", "max_daily_loss", "account_blocked", "duplicate_position",
         "open_order", "overtrading", "sector_unmapped", "short_borrow", "pdt_restriction",
         "liquidity", "correlated_risk", "size_limits")
LIQUIDITY = CONFIG["risk"]["liquidity"]
SHORTING = CONFIG["risk"]["shorting"]
MARGIN = CONFIG["risk"]["margin"]
PDT = CONFIG["risk"]["pdt"]
OVERTRADING = CONFIG["risk"]["overtrading"]
UNMEASURED = CONFIG["risk"]["unmeasured_correlation"]
PAIR_HIGH = CONFIG["correlation"]["pair_high"]
SIZE = CONFIG["risk"]["regime_size_multiplier"]


class Veto(NamedTuple):
    """One rule, refusing, with the numbers it refused on.

    `text` is for a person and may be reworded freely; `rule` is for the report
    and may not. Keeping them apart is why the veto report can be grouped at all.
    """

    rule: str
    text: str
    limit: float = None
    actual: float = None
    detail: dict = {}

    def row(self, decision_id, at=None):
        from db.journal import to_json, utc

        if self.rule not in RULES:
            raise ValueError(f"unknown veto rule {self.rule!r}; the vocabulary is {RULES}")
        return {"decision_id": decision_id, "created_at": utc(at or now()), "rule": self.rule,
                "limit_value": None if self.limit is None else float(self.limit),
                "actual_value": None if self.actual is None else float(self.actual),
                "detail": to_json({**self.detail, "text": self.text})}


def _refused(veto, risk_limits, day):
    """The one shape a refusal takes, so no branch can forget the rule code."""
    return {"approved": False, "shares": 0, "reasons": [veto.text], "vetoes": [veto],
            "limits": risk_limits, "day": day}


def _position_value(position):
    return abs(float(position.get("market_value", 0.0)))


def daily_pnl_view(account):
    """How much the day has cost so far, and what a daily limit is a share of.

    Two readings of the same day, and the rule uses the WORSE of them:

    * ``realized``  -- only what has been closed. This is what the rule used to
      see, and on a real account it is blind: three losing positions still open
      read as a flat day, so the fourth trade is waved through.
    * ``total``     -- equity now against equity at the previous close, so open
      losses count. But open *profit* counts too, and profit that has not been
      taken must never unlock more trading: it can evaporate in a minute.

    Taking the worse of the two makes open losses bite without letting open
    gains buy anything. The rule can therefore only reject more often than
    before, never less -- which is why it needs no backtest to be safe.

    The base is equity at the START of the day. A limit measured against equity
    that is itself falling is a limit nobody can state in advance.
    """
    equity = float(account["equity"])
    start_equity = float(account.get("last_equity") or 0.0) or equity
    if "equity_change" in account or "realized_pnl" in account:
        total = float(account.get("equity_change", equity - start_equity))
        realized = float(account.get("realized_pnl", total))
    else:                       # an account that only knows what it closed
        realized = float(account.get("daily_realized_pnl", 0.0))
        total = realized
    return {"start_equity": start_equity, "total": total, "realized": realized,
            "open": round(total - realized, 2), "worst": min(total, realized)}


def short_refusal(symbol, action, account, asset):
    """Whether this short can be borrowed today. Only the broker knows.

    `shortable` is a property of the listing; `easy_to_borrow` is a property of
    this morning, and it is the one that decides whether the order is accepted.
    An asset we could not read refuses the short: "I could not ask" must never
    be treated as "yes".
    """
    if action != "SHORT":
        return None
    if not account.get("shorting_enabled", True):
        return "shorting is not enabled on this account."
    if asset is None:
        return (f"the broker's view of {symbol.upper()} could not be read, so whether it can be "
                f"borrowed is unknown -- and an unknown borrow is not a permitted one.")
    if not asset.get("shortable"):
        return f"{symbol.upper()} is not shortable at this broker."
    if SHORTING["require_easy_to_borrow"] and not asset.get("easy_to_borrow"):
        return (f"{symbol.upper()} is shortable but not easy to borrow today: a hard-to-borrow "
                f"short can be called away at the worst moment and carries a borrow fee nobody "
                f"quoted.")
    return None


def maintenance_margin(positions, added_notional=0.0, action="LONG", limits=None):
    """Equity the broker requires against these positions, intraday.

    This is the rule that REPLACED the pattern day trader test. FINRA Rule 4210
    as amended (Regulatory Notice 26-10, effective 2026-06-04) dropped the
    day-trade count and the $25,000 minimum, and requires instead that equity
    cover the maintenance requirement on open positions throughout the day: 25%
    of long market value, 30% for shorts.
    """
    limits = {**MARGIN, **(limits or {})}
    required = 0.0
    for position in positions:
        rate = limits["short_maintenance"] if _direction(position.get("side")) < 0 \
            else limits["long_maintenance"]
        required += rate * _position_value(position)
    if added_notional:
        rate = limits["short_maintenance"] if action == "SHORT" else limits["long_maintenance"]
        required += rate * abs(added_notional)
    return required


def margin_shares(equity, entry, positions, action, limits=None):
    """How many shares still leave equity above the intraday requirement."""
    if entry <= 0:
        return math.inf
    limits = {**MARGIN, **(limits or {})}
    held = maintenance_margin(positions, limits=limits)
    room = equity - held
    if room <= 0:
        return 0
    rate = limits["short_maintenance"] if action == "SHORT" else limits["long_maintenance"]
    return math.floor(room / (rate * entry))


def pdt_refusal(account):
    """The old pattern day trader rule, honoured only where a broker still is.

    The regulation is gone as of 2026-06-04. Firms have until 2027-10-20 to
    phase the new standards in and may keep applying the old provisions in the
    meantime, and what rejects an order is the broker rather than the rule book.
    So this fires on the BROKER'S OWN FLAG, never on a count we computed
    ourselves -- asserting a repealed rule would be as wrong as ignoring a
    broker that still enforces it.
    """
    if not PDT["respect_broker_flag"] or not account.get("pattern_day_trader"):
        return None
    equity = float(account.get("equity", 0.0))
    minimum = float(PDT["broker_minimum_equity"])
    if equity >= minimum:
        return None
    return (f"the broker has flagged this account as a pattern day trader and its equity "
            f"(${equity:,.2f}) is under the ${minimum:,.0f} that a firm still on the pre-2026 "
            f"day-trading provisions applies. The rule was repealed on 2026-06-04, but the "
            f"broker is what rejects the order.")


def liquidity_refusal(symbol, liquidity, risk_per_share, limits=None):
    """Whether the name itself, or the quote right now, forbids the trade.

    None of these can bind on today's 32-symbol universe -- the thinnest name
    trades $212M a day and the cheapest is $39 -- so they are written from
    principle and start to matter when phase 16 widens the universe.

    The spread is judged against the RISK the trade is taking rather than in
    cents: a plan risking $2.00 a share can absorb a wider quote than one
    risking $0.20, because the spread is a toll paid out of the same budget.
    """
    if not liquidity:
        return None
    limits = {**LIQUIDITY, **(limits or {})}

    price = liquidity.get("price")
    floor = float(limits["min_price"])
    if price is not None and price < floor:
        return (f"{symbol.upper()} trades at ${price:,.2f}, below the ${floor:,.2f} floor "
                f"where borrow, increments and spreads all change character.")

    volume = liquidity.get("dollar_volume")
    minimum = float(limits["min_dollar_volume"])
    if volume is not None and volume < minimum:
        return (f"{symbol.upper()} turns over {millions(volume)} on a normal day, "
                f"under the {millions(minimum, 0)} floor.")

    spread = liquidity.get("spread")
    share = float(limits["max_spread_r_fraction"])
    if spread is not None and risk_per_share and spread > share * risk_per_share:
        return (f"the quote is ${spread:,.3f} wide against ${risk_per_share:,.3f} of risk per "
                f"share -- {spread / risk_per_share:.0%} of the trade's budget paid as a toll "
                f"before it starts (limit {share:.0%}).")
    return None


def participation_shares(liquidity, entry, limits=None):
    """How many shares stay a small enough slice of a normal day's volume.

    A cap on SIZE, not a refusal: being 2% of the tape is a reason to trade
    less, not a reason the name is untradable.
    """
    limits = {**LIQUIDITY, **(limits or {})}
    volume = (liquidity or {}).get("dollar_volume")
    if volume is None or entry <= 0:
        return math.inf
    return math.floor(volume * float(limits["max_participation_pct"]) / entry)


def overtrading_refusal(symbol, history, at=None, limits=None):
    """Too many trades, too soon after a loss, or too soon in the same name.

    These exist because the signal is PERSISTENT, not because it is noisy: over
    85 five-minute closes the entry engine never once changed its mind. A
    position closed at a loss is therefore followed immediately by the same
    signal that just failed, and without a pause the system re-opens the trade
    it was just stopped out of. That is revenge trading arrived at by
    discipline rather than emotion, which makes it no less expensive.

    `history` is whatever the caller knows; anything missing simply does not
    refuse. Returns a sentence, or None.
    """
    if not history:
        return None
    limits = {**OVERTRADING, **(limits or {})}
    at = moment(at or now())

    taken = history.get("entries_today")
    ceiling = int(limits["max_trades_per_day"])
    if taken is not None and int(taken) >= ceiling:
        return (f"{taken} trades already today (limit {ceiling}): "
                f"past this the count, not the outcome, is deciding.")

    since_loss = _minutes_since(history.get("last_loss_at"), at)
    cooling = float(limits["cooldown_minutes_after_loss"])
    if since_loss is not None and since_loss < cooling:
        return (f"a trade closed at a loss {since_loss:.0f} minutes ago "
                f"(cooldown {cooling:.0f}): the signal has not changed, which is the point.")

    last = (history.get("last_entry_at") or {}).get(symbol.upper())
    spacing = float(limits["min_minutes_between_entries"])
    since_entry = _minutes_since(last, at)
    if since_entry is not None and since_entry < spacing:
        return (f"{symbol.upper()} was entered {since_entry:.0f} minutes ago "
                f"(minimum {spacing:.0f}): one trade, not a queue of them.")
    return None


def _minutes_since(when, at):
    return minutes_between(when, at)


def _direction(side, default=1.0):
    """+1 long, -1 short. An unknown side is assumed to ADD, never to hedge."""
    text = str(side or "").strip().lower()
    if text in ("long", "buy", "b"):
        return 1.0
    if text in ("short", "sell", "s"):
        return -1.0
    return default


def pair_correlation(correlations, left, right, unmeasured=UNMEASURED):
    """One pair's correlation from a matrix or a dict of pairs.

    A pair that was measured and came back empty is UNMEASURED, not zero: a
    correlation nobody could compute is not evidence of independence.
    """
    if left == right:
        return 1.0
    getter = getattr(correlations, "at", None)
    if getter is not None:                      # a pandas DataFrame
        try:
            value = correlations.at[left, right]
        except (KeyError, TypeError):
            return unmeasured
    elif isinstance(correlations.get(left), dict):      # {symbol: {other: value}}
        value = correlations[left].get(right)
        if value is None:
            value = (correlations.get(right) or {}).get(left)
        if value is None:
            return unmeasured
    else:
        value = None
        for key in ((left, right), (right, left)):
            if key in correlations:
                value = correlations[key]
                break
        else:
            return unmeasured
    try:
        value = float(value)
    except (TypeError, ValueError):
        return unmeasured
    return unmeasured if value != value else value        # NaN


def correlated_room(symbol, action, positions, correlations, equity, limits,
                    unmeasured=UNMEASURED, threshold=None):
    """How much notional this trade may add, given what it already moves with.

    The group is not a transitive cluster. Chaining A-B-C put CAT and XLK in
    one seven-name group over the cached universe, and their own correlation is
    -0.07 -- linked by a chain but demonstrably not the same trade. So a held
    position joins only when it is DIRECTLY correlated with the candidate.

    Within the group the real matrix is used, with two deliberate clampings.
    A negative effective correlation is read as zero: an estimated hedge must
    never buy extra size, the same reason open profit does not unlock trading.
    And a pair nobody could measure counts as 1.0.

    Returns (notional_allowed, detail) -- None when no correlations were given.
    """
    if correlations is None:
        return None, {}
    threshold = PAIR_HIGH if threshold is None else threshold
    own = _direction(action)
    group = []
    for position in positions:
        held = position.get("symbol", "").upper()
        if not held or held == symbol.upper():
            continue
        side = _direction(position.get("side"), default=own)
        effective = pair_correlation(correlations, symbol.upper(), held, unmeasured) * own * side
        if effective >= threshold:
            group.append({"symbol": held, "direction": side,
                          "weight": _position_value(position) / equity,
                          "with_candidate": effective})
    cap = float(limits["max_correlated_risk_pct"])
    if not group:
        return cap * equity, {"group": [], "cap_pct": cap}

    # risk^2 = w^2 + 2w*B + C, with every correlation clamped at zero.
    linear = sum(member["with_candidate"] * member["weight"] for member in group)
    held_variance = 0.0
    for first in group:
        for second in group:
            rho = 1.0 if first["symbol"] == second["symbol"] else pair_correlation(
                correlations, first["symbol"], second["symbol"], unmeasured)
            effective = max(rho * first["direction"] * second["direction"], 0.0)
            held_variance += effective * first["weight"] * second["weight"]
    inside = linear * linear - held_variance + cap * cap
    room = 0.0 if inside <= 0 else max(0.0, math.sqrt(inside) - linear)
    return room * equity, {"group": [member["symbol"] for member in group],
                           "cap_pct": cap, "held_risk_pct": round(math.sqrt(held_variance), 4),
                           "room_pct": round(room, 4)}


def _market_multiplier(action, market_context, sector, regime_signal=None, day_type=None):
    """Return a conservative position-size multiplier from market context.

    When the regime brain abstains, the market state is unknown and the size is
    cut. That rule needs no backtest to justify: sizing down on "I don't know"
    can only lower risk, never raise it.
    """
    # Two independent doubts take the SMALLER cut, not the product. Every
    # multiplier here already means "half size because of X"; multiplying them
    # would quietly redefine each number as a factor rather than a size.
    unknown_day = (SIZE["unknown_day"], f"The day has not shown itself yet (day type "
                   f"{day_type or 'UNKNOWN'}): size reduced to {SIZE['unknown_day']:.0%}.") \
        if day_type in (None, "UNKNOWN") else None
    if regime_signal is not None and regime_signal.abstain:
        return _tighter((SIZE["unknown_regime"], (
            f"The regime brain does not know what this market is "
            f"(confidence {regime_signal.confidence:.2f}): size reduced to "
            f"{SIZE['unknown_regime']:.0%}.")), unknown_day)
    if not market_context:
        return _tighter((1.0, "No market context supplied; no regime adjustment."), unknown_day)
    regime = market_context["market_regime"]
    technology_bias = market_context.get("technology_sector_bias", "UNKNOWN")
    if regime == "HIGH_VOLATILITY":
        chosen = SIZE["high_volatility"], f"High market volatility: position size reduced to {SIZE['high_volatility']:.0%}."
    elif action == "LONG" and regime == "BEAR":
        if sector == "Technology" and technology_bias == "BEARISH":
            chosen = SIZE["bear_long_bearish_tech"], f"Bear market and bearish technology sector: LONG size reduced to {SIZE['bear_long_bearish_tech']:.0%}."
        else:
            chosen = SIZE["bear_long"], f"Bear market: LONG size reduced to {SIZE['bear_long']:.0%}."
    elif action == "SHORT" and regime == "BULL":
        chosen = SIZE["bull_short"], f"Bull market: SHORT size reduced to {SIZE['bull_short']:.0%}."
    elif regime == "SIDEWAYS":
        chosen = SIZE["sideways"], f"Sideways market: position size reduced to {SIZE['sideways']:.0%}."
    else:
        chosen = 1.0, "Market regime supports normal position sizing."
    return _tighter(chosen, unknown_day)


def _tighter(chosen, other):
    """The more cautious of two size cuts, never their product."""
    return chosen if other is None or chosen[0] <= other[0] else other


def evaluate_trade(plan, symbol, account, positions=(), sector=_FROM_THE_MAP, limits=None,
                   market_context=None, regime_signal=None, open_orders=(), breaker_trips=(),
                   correlations=None, trade_history=None, at=None,
                   session_state=None, day_type=None, liquidity=None, event_calendar=None,
                   earnings=None, asset=None):
    """Approve/reject a plan and return an allowed share quantity.

    ``account`` requires ``equity``; the day's loss is read from ``equity_change``
    and ``realized_pnl`` when present, and from ``daily_realized_pnl`` when an
    account only knows what it closed. Positions use
    ``symbol``, ``market_value`` and optionally ``sector``. All limits can be
    overridden by passing a partial ``limits`` dictionary.
    """
    risk_limits = {**DEFAULT_RISK_LIMITS, **(limits or {})}
    sector = sector_of(symbol) if sector is _FROM_THE_MAP else sector
    equity = float(account["equity"])
    day = daily_pnl_view(account)
    reasons = []                # why a trade was refused, or that it was allowed
    notes = []                  # advisories that must never displace a reason

    # First, before anything else can qualify or excuse it. Read from disk on
    # every call so a switch thrown in another terminal stops this one too.
    engaged = kill_switch.state()
    if engaged:
        return _refused(Veto("kill_switch", kill_switch.describe(engaged),
                             detail={"source": engaged.get("source")}), risk_limits, day)
    # A tripped breaker is a refusal whatever the plan says. The `kill` tier has
    # already thrown the switch above; these are the ones that clear by
    # themselves, and they still stop this trade.
    if breaker_trips:
        return {"approved": False, "shares": 0, "limits": risk_limits, "day": day,
                "reasons": [f"Circuit breaker [{trip.tier}] {trip.breaker}: {trip.reason}"
                            for trip in breaker_trips],
                "vetoes": [Veto("circuit_breaker",
                                f"Circuit breaker [{trip.tier}] {trip.breaker}: {trip.reason}",
                                limit=trip.limit, actual=trip.actual,
                                detail={"breaker": trip.breaker, "tier": trip.tier})
                           for trip in breaker_trips]}
    shut = entry_refusal(session_state)
    if shut:
        return _refused(Veto("session_rules", f"The session refuses this: {shut}",
                             detail={"phase": (session_state or {}).get("phase")}),
                        risk_limits, day)
    if session_state is None:
        notes.append("Session rules were NOT applied: no session state was supplied.")
    blacked_out = blackout(symbol, at=at, earnings=earnings, calendar=event_calendar)
    if blacked_out:
        return _refused(Veto("event_blackout", f"Event blackout: {blacked_out}",
                             detail={"calendar": (event_calendar or {}).get("state")}),
                        risk_limits, day)
    if equity <= 0:
        return _refused(Veto("equity_non_positive", "Account equity must be positive.",
                             limit=0.0, actual=equity), risk_limits, day)
    if plan["action"] not in {"LONG", "SHORT"} or plan["risk_plan"] is None:
        return _refused(Veto("no_qualified_plan", "No qualified LONG or SHORT trade plan.",
                             detail={"action": plan.get("action")}), risk_limits, day)
    loss_limit = day["start_equity"] * risk_limits["max_daily_loss_pct"]
    if day["worst"] <= -loss_limit:
        closed_or_open = ("closed" if day["realized"] <= day["total"] else "open and closed together")
        return _refused(Veto("max_daily_loss",
                             f"Maximum daily loss has been reached: ${-day['worst']:,.2f} lost "
                             f"({closed_or_open}) against a ${loss_limit:,.2f} limit.",
                             limit=loss_limit, actual=-day["worst"],
                             detail={"closed": day["realized"], "open": day["open"]}),
                        risk_limits, day)
    if account.get("trading_blocked") or account.get("account_blocked"):
        return _refused(Veto("account_blocked", "Trading is blocked on this account."),
                        risk_limits, day)
    if any(position.get("symbol", "").upper() == symbol.upper() for position in positions):
        return _refused(Veto("duplicate_position",
                             f"An open position already exists in {symbol.upper()}.",
                             detail={"symbol": symbol.upper()}), risk_limits, day)
    # An unfilled order is a position waiting to happen; two of them is a double position.
    if any(order.get("symbol", "").upper() == symbol.upper() for order in open_orders):
        return _refused(Veto("open_order", f"An order is already open in {symbol.upper()}.",
                             detail={"symbol": symbol.upper()}), risk_limits, day)
    too_much = overtrading_refusal(symbol, trade_history, at=at)
    if too_much:
        return _refused(Veto("overtrading", f"Overtrading: {too_much}"), risk_limits, day)

    risk_plan = plan["risk_plan"]
    entry = float(risk_plan["entry"])
    risk_per_share = float(risk_plan["risk_per_share"])
    if not sector:
        return _refused(Veto("sector_unmapped",
                             f"{symbol.upper()} is not in data/sectors.csv, so its sector cap "
                             f"cannot be applied. An unmapped symbol means the file is out of "
                             f"date, not that the trade is safe.",
                             detail={"symbol": symbol.upper()}), risk_limits, day)
    borrow = short_refusal(symbol, plan["action"], account, asset)
    if borrow:
        return _refused(Veto("short_borrow", f"Short rules: {borrow}",
                             detail={"asset": asset}), risk_limits, day)
    if plan["action"] == "SHORT" and asset is None and account.get("shorting_enabled", True):
        notes.append("Short rules were NOT applied: the broker's view of the symbol was missing.")
    restricted = pdt_refusal(account)
    if restricted:
        return _refused(Veto("pdt_restriction", f"Day-trading restriction: {restricted}",
                             limit=float(PDT["broker_minimum_equity"]), actual=equity),
                        risk_limits, day)
    thin = liquidity_refusal(symbol, liquidity, risk_per_share)
    if thin:
        return _refused(Veto("liquidity", f"Liquidity: {thin}",
                             detail={k: v for k, v in (liquidity or {}).items()
                                     if k != "quote_as_of"}), risk_limits, day)
    if liquidity is None:
        notes.append("Liquidity rules were NOT applied: no price, volume or quote was supplied.")
    if entry <= 0 or risk_per_share <= 0:
        return _refused(Veto("no_qualified_plan", "Entry and risk per share must be positive.",
                             detail={"entry": entry, "risk_per_share": risk_per_share}),
                        risk_limits, day)

    total_exposure = sum(_position_value(position) for position in positions)
    # A held position whose sector is unknown counts against whichever sector
    # is being tested. It cannot be refused -- it is already owned -- so the
    # only safe reading is the one that constrains the most.
    sector_exposure = sum(
        _position_value(position) for position in positions
        if (position.get("sector") or sector_of(position.get("symbol", ""))) in (sector, None)
    )
    max_risk_dollars = equity * risk_limits["risk_per_trade_pct"]
    shares_by_risk = math.floor(max_risk_dollars / risk_per_share)
    shares_by_position = math.floor(equity * risk_limits["max_position_pct"] / entry)
    shares_by_exposure = math.floor(max(0.0, equity * risk_limits["max_portfolio_exposure_pct"] - total_exposure) / entry)
    shares_by_sector = math.floor(max(0.0, equity * risk_limits["max_sector_exposure_pct"] - sector_exposure) / entry)
    room, concentration = correlated_room(symbol, plan["action"], positions, correlations,
                                          equity, risk_limits)
    if room is None:
        notes.append("Correlation control was NOT applied: no correlation measurements were supplied.")
        shares_by_correlation = math.inf
    else:
        shares_by_correlation = math.floor(room / entry)
    base_shares = min(shares_by_risk, shares_by_position, shares_by_exposure, shares_by_sector,
                      shares_by_correlation, participation_shares(liquidity, entry),
                      margin_shares(equity, entry, positions, plan["action"]))
    market_multiplier, market_reason = _market_multiplier(
        plan["action"], market_context, sector, regime_signal, day_type
    )
    shares = math.floor(base_shares * market_multiplier)

    # Which cap actually bound, named rather than hidden behind "limits allow
    # no shares": a report that cannot tell the sector cap from the margin one
    # cannot answer which rules earn their keep.
    caps = {"risk_per_trade": shares_by_risk, "max_position": shares_by_position,
            "portfolio_exposure": shares_by_exposure, "sector_exposure": shares_by_sector,
            "correlated_risk": shares_by_correlation,
            "participation": participation_shares(liquidity, entry),
            "intraday_margin": margin_shares(equity, entry, positions, plan["action"])}
    binding = min(caps, key=lambda name: caps[name])
    vetoes = []
    if shares <= 0:
        if room is not None and shares_by_correlation <= 0:
            text = (f"{symbol.upper()} moves with {', '.join(concentration['group'])}, which "
                    f"already carry {concentration['held_risk_pct']:.1%} of correlated risk "
                    f"against a {concentration['cap_pct']:.0%} cap: this would be the same trade "
                    f"again.")
            vetoes.append(Veto("correlated_risk", text, limit=concentration["cap_pct"],
                               actual=concentration["held_risk_pct"],
                               detail={"group": concentration["group"]}))
        else:
            text = (f"Risk, position, portfolio, sector, correlation, participation or intraday "
                    f"margin limits allow no shares; {binding} is the binding one.")
            vetoes.append(Veto("size_limits", text, actual=0,
                               detail={"binding": binding,
                                       "shares_allowed_by": {name: (None if count == math.inf
                                                                    else count)
                                                             for name, count in caps.items()}}))
        reasons.append(text)
    return {
        "vetoes": vetoes,
        "binding_limit": binding,
        "approved": shares > 0,
        "shares": max(0, shares),
        "notional": round(max(0, shares) * entry, 2),
        "max_risk_dollars": round(max_risk_dollars, 2),
        "risk_dollars": round(max(0, shares) * risk_per_share, 2),
        "portfolio_exposure_before": round(total_exposure, 2),
        "sector_exposure_before": round(sector_exposure, 2),
        "concentration": concentration,
        "market_size_multiplier": market_multiplier,
        "day": day,
        # A note is added to the reasons, never instead of them: an advisory that
        # silently replaced "why" would hide the answer to the actual question.
        "reasons": (reasons or ["Approved within all configured risk limits.", market_reason]) + notes,
        "limits": risk_limits,
    }


def demo_account():
    """The pretend account, kept only for `--demo` and for offline demonstration."""
    demo = CONFIG["risk"]["demo"]
    return ({"equity": demo["equity"], "last_equity": demo["equity"],
             "daily_realized_pnl": 0, "positions": [], "open_orders": []},
            demo["sector"], f"DEMO ${demo['equity']:,.0f}")


def refused_plan(plan, decision):
    """The same plan, recorded as what it actually was: a trade NOT taken.

    A plan the gate refused must not be written down as a trade. It was, once:
    the gate ran after the decision was recorded, so the record held a real
    LONG on AAPL and, three rows later, a veto saying the market was shut. Both
    cannot be true, and the consequences reached further than the report -- the
    labeller would judge it as a filled trade, `trading_history` would count it
    as today's entry and refuse the next one on a 60-minute spacing rule, and
    the veto report would never see its outcome, because that report joins on
    hypothetical predictions and this one was marked taken.

    Phase 3 built the machinery for exactly this. A refused plan becomes a
    NO_TRADE whose candidate direction and levels are kept, so the labeller
    still answers "what would it have done" -- which is the whole point of
    recording a refusal.
    """
    if decision.get("approved") or not decision.get("vetoes"):
        return plan
    return {**plan, "action": "NO_TRADE",
            "candidate_direction": plan["action"],
            "hypothetical_risk_plan": plan.get("risk_plan"),
            "risk_plan": None,
            "blockers": list(plan.get("blockers", []))
                        + [f"risk:{veto.rule}" for veto in decision["vetoes"]]}


def gather_inputs(symbol, demo=False, connection=None):
    """Everything the gate reads, fetched once, in one place.

    The gate itself takes inputs and never goes looking for them (a test pins
    that). Somebody still has to do the looking, and it has to be ONE somebody:
    two callers assembling their own inputs is how the live path and the
    recorded path drift apart until a rule fires in one and not the other.
    """
    inputs = {"symbol": symbol}
    if demo:
        account, _, inputs["label"] = demo_account()
    else:
        # No fallback on purpose: sizing against an imaginary balance is worse
        # than stopping, so a broker that cannot be reached raises here.
        account = snapshot()
        inputs["label"] = f"PAPER ${account['equity']:,.2f}"
    inputs["account"] = account
    # Both paths read the same file. [risk.demo].sector used to decide this,
    # which is how every position ended up labelled "Technology".
    inputs["sector"] = sector_of(symbol)
    inputs["engaged"] = kill_switch.state()
    inputs["events"] = calendar_state()
    try:
        inputs["earnings"] = estimate_next_earnings(symbol)
    except Exception as error:                          # noqa: BLE001
        log.warning(f"could not estimate {symbol}'s next report ({error}); "
                    "the earnings blackout has nothing to go on")
        inputs["earnings"] = None
    own_connection = connection is None
    connection = connection or open_database()
    try:
        inputs["history"] = trading_history(connection)
    finally:
        if own_connection:
            connection.close()
    if inputs["engaged"]:
        return inputs                       # stopped means stopped, not "in thirty seconds"
    inputs["regime_signal"], inputs["market_context"] = analyze_regime()
    inputs["intraday"] = analyze_intraday_regime()
    engine = MultiTimeframeDataEngine()
    inputs["liquidity"] = liquidity_reading(
        symbol, engine.fetch_bars(symbol, "1D", days=LIQUIDITY["lookback_days"],
                                  mode="historical"))
    inputs["session_state"] = session_window(day_type=inputs["intraday"].get("day_type"))
    inputs["asset"] = asset_row(symbol)
    inputs["equity_history"] = {} if demo else equity_history()
    inputs["trips"] = breakers.evaluate(breakers.gather(
        regime=inputs["market_context"], equity_history=inputs["equity_history"]))
    breakers.enforce(inputs["trips"])
    return inputs


def decide(plan, inputs):
    """The gate, fed from `gather_inputs`. No fetching happens here."""
    return evaluate_trade(
        plan, inputs["symbol"], inputs["account"],
        positions=inputs["account"].get("positions", ()), sector=inputs["sector"],
        market_context=inputs.get("market_context"), regime_signal=inputs.get("regime_signal"),
        open_orders=inputs["account"].get("open_orders", ()), breaker_trips=inputs.get("trips", ()),
        correlations=(inputs.get("market_context") or {}).get("correlation_matrix") or None,
        trade_history=inputs["history"], session_state=inputs.get("session_state"),
        day_type=(inputs.get("intraday") or {}).get("day_type"), liquidity=inputs.get("liquidity"),
        event_calendar=inputs["events"], earnings=inputs["earnings"], asset=inputs.get("asset"),
    )


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Run the risk gate on today's plan.")
    parser.add_argument("--demo", action="store_true",
                        help="use the pretend account in [risk.demo] instead of the real one")
    arguments = parser.parse_args()

    symbol = CONFIG["general"]["default_symbol"]
    inputs = gather_inputs(symbol, demo=arguments.demo)
    account, label = inputs["account"], inputs["label"]
    if inputs["engaged"]:
        log.info("=" * 70)
        log.info(f"RISK ENGINE | {symbol} | {label}")
        log.info("=" * 70)
        log.warning(kill_switch.describe(inputs["engaged"]))
        return
    regime_signal = inputs["regime_signal"]
    intraday, state, liquidity = inputs["intraday"], inputs["session_state"], inputs["liquidity"]
    events, earnings, trips = inputs["events"], inputs["earnings"], inputs["trips"]
    history = inputs["history"]
    plan = for_symbol(symbol)
    if plan is None:
        log.error(f"{symbol.upper()}: refusing to judge a plan that could not be built; "
                  f"a timeframe had no complete bar (see the warning above).")
        return
    decision = decide(plan, inputs)
    log.info("=" * 70)
    log.info(f"RISK ENGINE | {symbol} | {label}")
    log.info("=" * 70)
    if not arguments.demo:
        log.info(f"Open positions    : {len(account['positions'])}"
                 + (f" ({', '.join(p['symbol'] for p in account['positions'])})"
                    if account["positions"] else ""))
        log.info(f"Open orders       : {len(account['open_orders'])}")
    day = decision["day"]
    limit_pct = decision["limits"]["max_daily_loss_pct"]
    log.info(f"Day so far        : ${day['total']:+,.2f} since the previous close "
             f"(closed ${day['realized']:+,.2f}, still open ${day['open']:+,.2f})")
    log.info(f"Daily loss limit  : ${day['start_equity'] * limit_pct:,.2f} "
             f"({limit_pct:.1%} of ${day['start_equity']:,.2f} at the open)")
    log.info(f"Approved          : {decision['approved']}")
    log.info(f"Allowed Shares    : {decision['shares']}")
    log.info(f"Market Adjustment : {decision.get('market_size_multiplier', 1.0):.0%}")
    log.info(f"Regime Brain      : {regime_signal.summary()}")
    # Two different facts, and the first report ran them together: whether the
    # matrix arrived at all, and what it said about this trade. A WAIT returns
    # before the correlation is ever looked at, so "no measurements" was printed
    # on a run that had them. Say each one separately, or say nothing.
    supplied = (inputs.get("market_context") or {}).get("correlation_matrix") or {}
    log.info(f"Correlations      : {len(supplied)} symbols measured" if supplied
             else "Correlations      : NONE supplied -- the correlated-risk cap cannot apply")
    concentration = decision.get("concentration")
    if concentration is None:
        log.info("Moves with        : not evaluated (there was no trade to size)")
    elif not concentration:
        log.info("Moves with        : not applied (no correlation measurements reached the engine)")
    else:
        log.info(f"Moves with        : {', '.join(concentration.get('group') or []) or 'nothing held'}"
                 + f"  (cap {concentration['cap_pct']:.0%} of equity in correlated risk)")
    log.info(f"Event calendar    : {events['state']}"
             + (f", valid until {events['valid_until']}" if events["valid_until"] else "")
             + f", {len(events['events'])} events on file")
    log.info(f"Next report       : "
             + (f"~{earnings['date']} +/-{earnings['uncertainty_days']}d (estimated)"
                if earnings else "not estimated"))
    broker = asset_row(symbol)
    log.info("Broker allows     : "
             + ("unknown -- the broker's view could not be read" if broker is None else
                f"tradable {broker['tradable']}, shortable {broker['shortable']}, "
                f"borrowable today {broker['easy_to_borrow']}"))
    log.info(f"Intraday margin   : ${maintenance_margin(account.get('positions', ())):,.2f} "
             f"required against ${account['equity']:,.2f} of equity "
             f"({MARGIN['long_maintenance']:.0%} long / {MARGIN['short_maintenance']:.0%} short, "
             f"FINRA 4210 as amended)")
    log.info(f"Sector            : {sector_of(symbol) or 'NOT IN THE MAP'}")
    log.info(f"Liquidity         : "
             + (f"{millions(liquidity['dollar_volume'], 0)}/day at ${liquidity['price']:,.2f}"
                if liquidity.get("dollar_volume") else "volume unknown")
             + (f", quote ${liquidity['spread']:,.3f} wide" if liquidity.get("spread") is not None
                else ", no quote"))
    log.info(f"Session           : {state['phase']}"
             + (f", {state['minutes_to_close']:.0f} min to the close" if state["is_open"] else "")
             + ("  (early close today)" if state["early_close"] else ""))
    log.info(f"Day type          : {intraday.get('day_type')}")
    log.info(f"Traded today      : {history['entries_today']} of "
             f"{OVERTRADING['max_trades_per_day']}"
             + (f"; last loss {history['last_loss_at']}" if history["last_loss_at"]
                else "; no losing trade on record"))
    log.info(f"Breakers tripped  : {len(trips)}"
             + ("" if trips else "  (only the inputs available here were checked)"))
    for reason in decision["reasons"]:
        log.info(f"Reason            : {reason}")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "risk_engine")
