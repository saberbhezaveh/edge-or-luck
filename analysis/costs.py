"""What a round trip actually costs, per share.

Until now this was one line of config -- `slippage_bps = 1.0`, charged
symmetrically on both legs -- plus a commission of half a cent a share. Both
were assumptions and the second was simply wrong: Alpaca charges no commission
on US listed equities traded through its API by a self-directed account.
Between them they came to $0.052 a share against a median stop of $0.62, which
is 0.101 R. That is the whole of the margin the entry rules were measured
against, so half of what we concluded about them stood on this file not
existing.

Three things are kept separate here, on purpose, because they behave
differently and are known with very different confidence.

  * THE PUBLISHED FEES are not choices. Section 31 and the FINRA Trading
    Activity Fee are charged on the SELL leg only -- which for a short is the
    ENTRY, not the exit -- and the CAT fee on both. Every rate is in config
    with its source and the date it was read, because they change by
    regulation and a stale one silently rewrites every backtest downstream.

  * THE SPREAD is the real cost, and it is the one a flat basis-point figure
    gets wrong in shape as well as in size. A spread is a number of TICKS,
    roughly constant in cents, so as a fraction of price it FALLS as price
    rises: one flat rate overcharges a $200 name and undercharges a $30 one.
    What is charged also depends on how the order asks. A limit order that
    rests and is taken does not cross the spread; a stop becomes a market order
    and does. This module will not invent a spread -- it raises UnknownSpread
    instead -- because an invented spread is an assumption wearing a
    measurement's clothes, which is the exact mistake it exists to undo.

  * OUR OWN SIZE is here so that it can be SHOWN to be nothing rather than
    omitted and assumed to be nothing.

Nothing in this module reaches the network and nothing in it is fitted. It is
the arithmetic; the numbers it is given come from measurement.
"""
import datetime as _dt
import logging

# pandas is imported where it is used, not here. `tick_floor` and
# `implausible` are on the inspection engine's path, the engine has to run in
# a browser, and a module-level import put pandas there for one date
# conversion. See docs/browser-port-decision.md.

from core.config import CONFIG, project_path

log = logging.getLogger("analysis.costs")

COSTS = CONFIG["backtest"]["costs"]
REGULATORY = COSTS["regulatory"]
TICK = COSTS["tick"]
IMPACT = COSTS["impact"]

# Prices are quoted in whole increments of a hundredth of a cent at the
# finest, so a difference of two quoted prices is compared at that precision
# and not at the precision binary floating point happens to give it.
QUOTED_PLACES = 6

_TABLE = None      # the measured table, read from disk at most once

PASSIVE, AGGRESSIVE = "passive", "aggressive"
BUY, SELL = "buy", "sell"
STYLES = (PASSIVE, AGGRESSIVE)

# Which style each way out of a trade is submitted as. The entry is separate
# because it is the one that is argued about; see config.
STYLE_BY_OUTCOME = {
    "TARGET_2": COSTS["target_style"],
    "STOP": COSTS["stop_style"],
    "TIME_EXIT": COSTS["time_exit_style"],
}


class UnknownSpread(Exception):
    """The spread for this leg is missing or impossible, so there is no cost.

    Raised rather than falling back to a default. A caller that cannot say what
    the spread was must find out, or say it does not know -- it must not be
    handed a plausible number by this module.
    """


def sell_leg(direction):
    """Which leg of the trade is the sale: the one the fees are charged on.

    For a long it is the exit. For a short it is the ENTRY -- you sell first.
    Charging the fees against the wrong leg prices them at the wrong price,
    which for any trade that moved is a different number.
    """
    return "exit" if str(direction).upper() == "LONG" else "entry"


def side_of(leg, direction):
    """`buy` or `sell` for one leg of a trade in one direction."""
    return SELL if leg == sell_leg(direction) else BUY


def regulatory_fees(price, shares, side, rates=None):
    """The published fees on ONE leg, in dollars for the whole order.

    The per-trade TAF cap is applied here rather than per share because that is
    how it is charged; at our size it never binds (it takes 50,205 shares) but
    a model that only happens to be right is not right.

    Brokers round the Section 31 fee up to the nearest cent per trade. That is
    not modelled: it moves the answer only for orders of a few shares, where
    the rounding is larger than the fee, and our orders are hundreds.
    """
    rates = rates or REGULATORY
    if side not in (BUY, SELL):
        raise ValueError(f"side is {BUY!r} or {SELL!r}, not {side!r}")
    cat = rates["cat_per_share"] * shares
    if side == BUY:
        return {"sec": 0.0, "taf": 0.0, "cat": cat, "total": cat}
    sec = rates["sec_rate"] * price * shares
    taf = min(rates["taf_per_share"] * shares, rates["taf_max_per_trade"])
    return {"sec": sec, "taf": taf, "cat": cat, "total": sec + taf + cat}


def _as_date(when):
    """A date out of whatever was handed in.

    The ordinary cases -- a date, a datetime, an ISO string -- are stdlib, so
    that pricing a leg does not import pandas. Anything else falls through to
    pandas, which parses more than this does, so nothing that used to work
    stops working."""
    if when is None:
        return None
    if isinstance(when, _dt.datetime):
        return when.date()
    if isinstance(when, _dt.date):
        return when
    if isinstance(when, str):
        try:
            return _dt.date.fromisoformat(when[:10])
        except ValueError:
            pass
    import pandas as pd
    return pd.Timestamp(when).date()


def tick_floor(price, on=None):
    """The tightest increment this price could legally have been quoted in.

    Rule 612 as amended: half-pennies for the tightest names, whole pennies
    before that and for everything else. The DATE that switch happens on is a
    fact about the outside world and lives in `[tick].half_penny_from`, which
    was wrong until 2026-10-08 -- it held November 2025, the date as adopted,
    and missed that the SEC then exempted the market from it until the first
    business day of November 2026. Which bucket a name is in is set by its
    listing exchange from a quarterly measurement we do not hold, so this
    returns the FLOOR of what was possible. It is a check on a measured spread,
    never a source of one: a spread below the floor is a data error, a spread
    above it tells us nothing.

    `on=None` is answered with the penny, and the comment here used to call that
    "the looser of the two, so an unknown date cannot make a spread look
    impossible". THAT IS BACKWARDS: `implausible` flags a spread BELOW the
    floor, so the penny -- the larger increment -- is the STRICTER answer, and
    an unknown date is the one case where a real half-penny quote could be
    called nonsense. It is left strict rather than quietly loosened, because
    nothing in this project relies on it: every caller that has a date passes
    it. Revisit when the half-penny is actually in force.
    """
    if price < 1:
        return TICK["sub_dollar"]
    when = _as_date(on)
    if when is None or when < _as_date(TICK["half_penny_from"]):
        return TICK["penny"]
    return TICK["half_penny"]


def implausible(spread, price, on=None):
    """Why this spread cannot be right, in words, or None if it can be.

    The rounding is not cosmetic. An ask of 164.31 minus a bid of 164.30 is
    0.009999999999990905 in binary floating point, which is less than 0.01, so
    a naive comparison called every PENNY-WIDE quote impossible -- the single
    most common spread in the market, and the tightest quotes in any sample.
    The first version of this did exactly that and threw away 488 of 2,000
    measured quotes, all of them a penny, which biased the measured spread
    upwards by removing only the tight ones. Prices are quoted in whole
    increments, so the comparison is made at the precision they are quoted in.

    A locked market -- bid equal to ask -- is not an error. It is rare, real,
    and has no spread to cross, so it is named rather than called nonsense.
    """
    if spread is None:
        return "no spread was measured"
    if spread < 0:
        return f"a crossed quote: {spread:.4f}"
    spread = round(spread, QUOTED_PLACES)
    if spread == 0:
        return "a locked market, with no spread to cross"
    if spread < round(tick_floor(price, on), QUOTED_PLACES):
        floor = tick_floor(price, on)
        return f"{spread:.4f} is tighter than the {floor:.4f} tick in force"
    return None


# The opening is wider, and where it stops being wider was read off the
# measurement rather than assumed. MEASURED over 1,993 quotes: the first bar of
# the session runs at 2.79 times the median of the rest of the day, the bars up
# to 09:55 at 1.78, and 10:00 is already back to 0.81. The last bar is 1.02 --
# there is no closing effect to match the opening one.
FIRST_BAR, EARLY_UNTIL, REST = "09:30", "10:00", "rest"
FIRST, EARLY = "first", "early"          # the bucket names, so they exist once
BUCKETS = (FIRST, EARLY, REST)
EXCHANGE_TIME = "America/New_York"
SESSION_OPEN = CONFIG["session"]["rth_start"]
SESSION_CLOSE = CONFIG["session"]["rth_end"]


def opening_bucket(bar_open):
    """Which part of the session a bar belongs to, as far as the book's width goes.

    A stamp OUTSIDE the session is not a moment in one, and the first version of
    this answered anyway: a daily bar is stamped at midnight Eastern, and
    "00:00" < "10:00", so every daily-horizon leg would have been priced as an
    early-session trade at 1.78 times the plain spread. Silently, and in the
    direction that looks like diligence. That is the stamp-versus-date family
    again, which has now cost this project four bugs.

    So a stamp that is not inside regular hours falls back to REST and SAYS SO,
    and the caller that knows where its legs really land passes `bucket=` to
    `measured_spread` instead of hoping a timestamp can tell. A daily bar cannot
    tell: it spans the whole session.
    """
    if bar_open is None:
        return REST
    import pandas as pd

    when = pd.Timestamp(bar_open)
    when = when.tz_localize("UTC") if when.tzinfo is None else when
    clock = when.tz_convert(EXCHANGE_TIME).strftime("%H:%M")
    if not SESSION_OPEN <= clock <= SESSION_CLOSE:
        log.warning(f"{when} is outside {SESSION_OPEN}-{SESSION_CLOSE} Eastern, so it has no "
                    f"place in the session; pricing it at the plain spread. Pass bucket= "
                    f"if this leg lands somewhere known.")
        return REST
    if clock == FIRST_BAR:
        return FIRST
    return EARLY if clock < EARLY_UNTIL else REST


def measured_table(path=None):
    """The measurement, reduced and loaded once. See data/spread_sample.py."""
    global _TABLE
    if _TABLE is None or path is not None:
        import json

        where = project_path(path or CONFIG["backtest"]["spread_sample"]["table"])
        if not where.exists():
            raise UnknownSpread(f"nothing has been measured yet: {where} does not exist")
        table = json.loads(where.read_text())
        if path is not None:
            return table
        _TABLE = table
    return _TABLE


def measured_spread(symbol, price, on=None, table=None, bucket=None):
    """What this name was measured to quote at this price and time, in dollars.

    The rate is per symbol and in basis points, with the TICK FLOOR under it,
    because neither unit is constant on its own: a name pinned at one tick has
    a constant spread in cents and a rate that falls with price, and a name
    wide enough to be unconstrained is the other way round. The floor picks
    whichever binds.

    A symbol that was never measured raises. A universe that has grown past the
    measurement has to be measured again, not guessed at from its neighbours --
    the measured spreads run from 0.22 bps for SPY to 6.35 for LIN, so a
    neighbour is worth nothing.

    `bucket` overrides where in the session this leg lands, for a caller whose
    bars cannot say: a daily bar spans the whole session, so its stamp names no
    moment in it. An unknown bucket raises rather than quietly costing nothing.
    """
    table = table or measured_table()
    entry = table["by_symbol"].get(str(symbol).upper())
    if entry is None:
        raise UnknownSpread(f"{symbol} was not in the measured sample")
    if bucket is not None and bucket not in BUCKETS:
        raise ValueError(f"unknown session bucket {bucket!r}; known: {BUCKETS}")
    multiple = table["opening"].get(bucket or opening_bucket(on), {}).get("multiple", 1)
    rate = entry["bps"] * multiple / 10_000
    return max(tick_floor(price, on), rate * price)


def entry_style_for(entry, market, direction):
    """Whether the entry order rests or crosses -- read off the data, not configured.

    A buy ABOVE the market has to wait for price to rise to it, and when it
    arrives the order crosses the ask: aggressive, whatever the order type is
    called. A buy BELOW the market rests as a bid and is taken: passive. Mirror
    both for a sell.

    So this was never one choice for the whole system, and treating it as one
    was the mistake. MEASURED over all 30,893 filled swept trades against the
    open of the bar after the signal: **60.7% aggressive, 39.3% passive** -- and
    it splits by setup exactly as the geometry says it must. A breakout is 69.5%
    aggressive because its entry is the level being broken, which sits above the
    close for a long. A pullback is 52.7%, nearly a coin flip, because its entry
    IS the signal bar's close and the next bar's open lands either side of it.

    `market=None` means we do not know where the market was when the order went
    live, and then the configured fallback stands rather than a guess.
    """
    if market is None or entry is None:
        return None
    crosses = entry >= market if str(direction).upper() == "LONG" else entry <= market
    return AGGRESSIVE if crosses else PASSIVE


def half_spread(spread):
    """What crossing costs, per share, against the midpoint."""
    return spread / 2                       # the mid is half a spread from each side


def impact_fraction(shares, average_daily_shares, daily_volatility,
                    displayed_size=None, coefficient=None):
    """What our own size does to the price, as a fraction of it.

    The square-root law: a metaorder of Q shares in a name that trades V a day
    with daily volatility sigma moves the price by about c * sigma * sqrt(Q/V).

    It is guarded by `displayed_size` because the law describes a metaorder
    worked over hours, not one order that fits inside the quote. An order
    smaller than what is already displayed at the touch trades against resting
    size and moves nothing.

    The guard is not a formality. MEASURED: at 1,000 shares of a name trading
    50 million a day with 2% daily volatility, the unguarded law returns about
    0.9 basis points -- more than the half-spread it would be added to, and
    nearly four times the round-trip fees. That is not a fact about our size;
    it is the law read at a participation rate of 0.002%, three orders of
    magnitude below the 0.1%-10% range it is fitted on, where it is known to
    overstate. Unguarded it is an UPPER BOUND and should be reported as one;
    `displayed_size` is what makes it an estimate.
    """
    if not shares or not average_daily_shares or daily_volatility is None:
        return 0.0
    if displayed_size is not None and shares <= displayed_size:
        return 0.0
    coefficient = IMPACT["coefficient"] if coefficient is None else coefficient
    return coefficient * daily_volatility * (shares / average_daily_shares) ** 0.5


def leg_cost(price, shares, side, style, spread=None, on=None, impact=0.0,
             commission_per_share=None):
    """Every cost of ONE leg, in dollars for the whole order.

    A passive leg is not asked for a spread at all: it does not cross one, so
    not knowing it is not a gap in the answer.
    """
    if style not in STYLES:
        raise ValueError(f"style is one of {STYLES}, not {style!r}")
    if style == AGGRESSIVE:
        why = implausible(spread, price, on)
        if why:
            raise UnknownSpread(f"cannot price an aggressive leg: {why}")
        crossing = half_spread(spread) * shares
    else:
        crossing = 0.0
    commission = (COSTS["commission_per_share"] if commission_per_share is None
                  else commission_per_share) * shares
    fees = regulatory_fees(price, shares, side)
    return {"spread": crossing, "impact": impact * price * shares,
            "commission": commission, "fees": fees["total"], "fee_detail": fees,
            "total": crossing + impact * price * shares + commission + fees["total"]}


def round_trip(entry, exit_price, direction, outcome, shares=1,
               entry_spread=None, exit_spread=None, on=None,
               entry_style=None, exit_style=None, impact=0.0, market=None):
    """Every cost of one trade, in dollars for the order and per share.

    `outcome` is the backtester's word for how the trade ended, which is what
    decides whether the exit crossed the spread: a target rests and is taken, a
    stop and a time exit go to the market.

    `market` is where the market was when the entry order went live -- the open
    of the first bar that could have filled it. Given it, the entry's style is
    DERIVED rather than configured; see `entry_style_for`. Without it the
    configured fallback stands, and that fallback is wrong for about two trades
    in five whichever way it is set.
    """
    if entry_style is None:
        entry_style = entry_style_for(entry, market, direction) or COSTS["entry_style"]
    if exit_style is None:
        if outcome not in STYLE_BY_OUTCOME:
            raise ValueError(f"no style for outcome {outcome!r}; "
                             f"known: {sorted(STYLE_BY_OUTCOME)}")
        exit_style = STYLE_BY_OUTCOME[outcome]
    legs = {
        "entry": leg_cost(entry, shares, side_of("entry", direction), entry_style,
                          entry_spread, on, impact),
        "exit": leg_cost(exit_price, shares, side_of("exit", direction), exit_style,
                         exit_spread if exit_spread is not None else entry_spread,
                         on, impact),
    }
    total = legs["entry"]["total"] + legs["exit"]["total"]
    return {"entry": legs["entry"], "exit": legs["exit"], "total": total,
            "per_share": total / shares,
            "styles": {"entry": entry_style, "exit": exit_style}}


def in_r(cost_per_share, stop_distance):
    """A cost expressed in the unit every result is reported in.

    R is measured against the stop, so the same cents are a different cost
    behind a wide stop than behind a narrow one. This is why a cost that is
    flat per share cannot be netted off an R figure as a constant, and why
    anything correlated with stop width can fake a prediction of net R.
    """
    if not stop_distance:
        return None
    return cost_per_share / abs(stop_distance)


def bps(dollars, price):
    """A per-share cost as basis points of price, for comparison with the old flat rate."""
    if not price:
        return None
    return 10_000 * dollars / price
