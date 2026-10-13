"""CME futures: the second implementation of the cost interface, and the easiest.

Futures were chosen as the product's first market after equities because almost
nothing about their cost has to be estimated. The tick is a fixed size with a
fixed dollar value, the exchange fee is published per contract, the regulatory
fee is a flat cent, and the spread on the liquid contracts is the one-tick
minimum the exchange itself enforces. Compared with a stock -- where the spread
has to be measured per name per minute -- there is very little room to be wrong.

WHAT THIS MODEL REFUSES TO INVENT, and there are two things:

  * THE COMMISSION. It is the broker's, not the exchange's, and it ranges from
    about $0.25 to $2.25 a side across retail brokers -- on a Micro contract
    that range is larger than everything else in the cost put together. There
    is no median worth substituting, so `extras["commission"]` is required and
    its absence raises.

  * THE SPREAD. One tick is the minimum increment the exchange allows, and on
    the four contracts in the table below it is what the book shows nearly all
    of the time. It is still not a measurement, so it is not defaulted:
    `extras["spread_ticks"]` is required, and a caller that wants the exchange
    minimum passes `ONE_TICK` and says on the sheet that it did. The model
    refusing is the point -- an assumption made here would be invisible, and
    the same assumption made by the caller is on the record.

HOW THE SPREAD IS CHARGED. Half a tick on each leg, measured from the mid, so a
round trip crossing both ways pays one whole tick. That is the "one tick round
turn" every futures trader prices slippage at, and it matches what
`engine/markets/us_equity.py` does with a stock's spread. A resting limit order
that is taken pays none of it, which `extras["style"] == "passive"` says; as in
equities, assuming aggressive when the trader was patient overcharges, and an
error that can only make a record look worse needs no evidence behind it.

THE TABLE IS SHORT ON PURPOSE. Four contracts, each one whose tick value AND
exchange fee two independent sources agree on (CME's own schedule by way of
TradeStation, and Interactive Brokers' published fee recovery; tick values from
two further sources). Crude, gold, the Treasury notes and the FX contracts are
NOT here: they clear on NYMEX, COMEX and CBOT, whose fee schedules carry their
own effective dates, and for several of them only one source was found. A
contract not in the table raises rather than being priced by analogy with one
that is.

THE WINDOW STARTS 1 FEBRUARY 2024, the date the CME equity-index non-member fee
went from $1.33 to $1.38 a side. Before that the figures in this file were not
in force, and the model refuses the trade instead of pricing it with rates that
were never checked for it. The difference is small -- $0.05 a side, $0.10 the
round trip, 0.8% of one ES tick -- which is an argument for extending the window
with a dated table in a later task, and not an argument for pretending the
current rates reach back.
"""
import datetime as dt
import re

from engine.costs import (COMMISSION_TOTAL, Cost, CostModel, MissingInput, OutOfRange,
                          RoundTrip, charged_commission)

COVERS_FROM = dt.date(2024, 2, 1)
AGGRESSIVE, PASSIVE = "aggressive", "passive"
ONE_TICK = 1.0

# The National Futures Association's assessment, per contract per side. Two
# sources, $0.01 and $0.011; the larger is used, because where two published
# figures disagree the one that cannot flatter a record is the safe one.
NFA_PER_SIDE = 0.011

# root -> (tick size in price units, the dollar value of one tick,
#          the exchange + clearing fee per side per contract)
CONTRACTS = {
    "ES":  (0.25, 12.50, 1.386),     # E-mini S&P 500,        $50 a point
    "MES": (0.25, 1.25, 0.353),      # Micro E-mini S&P 500,   $5 a point
    "NQ":  (0.25, 5.00, 1.386),      # E-mini Nasdaq-100,     $20 a point
    "MNQ": (0.25, 0.50, 0.353),      # Micro E-mini Nasdaq-100, $2 a point
}

# ESZ5, MESH26, /ES, ES.Z25, ESZ2025: a root followed by a month letter and a
# year, in any of the spellings the brokers use. The month letters are the
# exchange's own and are not a choice made here.
MONTHS = "FGHJKMNQUVXZ"
_EXPIRY = re.compile(r"[.\-_ ]?([" + MONTHS + r"])(\d{1,4})$")


def doubled_spread(extras_for):
    """The same extras with twice the spread, for the sensitivity reading.

    Kept here rather than in the engine because `spread_ticks` is this market's
    word. `engine.checks.inspected_two_ways` does not know what it means.
    """
    def wrapped(trade):
        extras = dict(extras_for(trade)) if extras_for else {}
        if "spread_ticks" in extras:
            extras["spread_ticks"] = float(extras["spread_ticks"]) * 2
        return extras
    return wrapped


def root_of(symbol: str) -> str:
    """The contract root, with any month-and-year code taken off the end.

    MESZ5 is a Micro E-mini and not an ES with noise after it, so the code is
    stripped first and the lookup happens afterwards -- stripping the other way
    round would read the M of MES as a month.
    """
    text = str(symbol).strip().upper().lstrip("/")
    return _EXPIRY.sub("", text)


class CMEFuturesCost(CostModel):
    market = "cme_futures"
    currency = "USD"

    def covers(self, on: dt.date) -> bool:
        return COVERS_FROM <= on <= dt.date.today()

    def _contract(self, symbol):
        root = root_of(symbol)
        if root not in CONTRACTS:
            raise MissingInput(
                "{} is not a contract this model has rates for. It knows {}, and "
                "it will not price one contract at another's tick value"
                .format(symbol, ", ".join(sorted(CONTRACTS))))
        return CONTRACTS[root]

    def point_value(self, symbol: str) -> float:
        """What a price move of 1.0 on one contract is worth: the tick value
        divided by the tick size. $50 for an ES, $2 for an MNQ."""
        tick_size, tick_value, _ = self._contract(symbol)
        return tick_value / tick_size

    def assumptions(self, trip: RoundTrip) -> tuple:
        """The spread, which is 78% of an ES round trip and is not measured.

        Nothing on a broker statement shows the spread a trader crossed, and we
        have no tick-by-tick book for their fills, so the number came from the
        caller. One tick is the smallest increment the exchange allows and is
        what the book shows on these contracts nearly all of the time -- but
        "nearly all of the time" is a fact about liquidity, not a measurement of
        these fills, and the sheet says so rather than letting the figure pass
        for one we checked.
        """
        if "spread_ticks" not in trip.extras:
            return ()
        ticks = float(trip.extras["spread_ticks"])
        if not ticks:
            return ("The book was taken as locked -- no spread to cross -- which "
                    "was supplied, not measured.",)
        passive = str(trip.extras.get("style", AGGRESSIVE)).lower() != AGGRESSIVE
        if passive:
            return ("Your orders were taken as resting, so no spread was charged "
                    "at all. That was supplied, not measured, and it is the "
                    "assumption that makes a record look best.",)
        return (("The spread was taken as {:g} tick{} on each round trip, which is "
                 "the smallest increment the exchange allows. IT WAS NOT MEASURED: "
                 "no statement shows the spread you crossed, and on an E-mini S&P "
                 "round trip this one assumption is about three quarters of the "
                 "whole cost.").format(ticks, "" if ticks == 1 else "s"),)

    def round_trip(self, trip: RoundTrip) -> Cost:
        for leg in (trip.entry, trip.exit):
            if not self.covers(leg.at.date()):
                raise OutOfRange(
                    "{} is outside the window these rates were checked for "
                    "({} to today)".format(leg.at.date(), COVERS_FROM))

        tick_size, tick_value, exchange = self._contract(trip.symbol)
        parts = {"exchange": 0.0, "regulatory": 0.0, "commission": 0.0, "spread": 0.0}
        if trip.entry.size == 0 and trip.exit.size == 0:
            return Cost(0.0, self.currency, parts)

        # The file's own figure, when the export carried one, beats a rate we
        # were told: it is what the broker actually charged. The exchange and
        # NFA fees are still added on top, because a platform's commission
        # column may or may not already include them and no file says which. If
        # it did include them they are counted twice -- an overcharge, which is
        # the direction a cost may be wrong in, and the sheet says so.
        from_file = charged_commission(trip.extras)
        commission = 0.0
        if not from_file:
            if "commission" not in trip.extras:
                raise MissingInput(
                    "no broker commission for {}: it ranges from about $0.25 to "
                    "$2.25 a side, and unless the file carries the figure itself "
                    "this model will not pick one".format(trip.symbol))
            commission = float(trip.extras["commission"])
            if commission < 0:
                raise ValueError("a negative commission is not a commission: "
                                 "{!r}".format(commission))

        if "spread_ticks" not in trip.extras:
            raise MissingInput(
                "no spread for {}: pass spread_ticks=ONE_TICK to charge the "
                "exchange minimum, and say on the sheet that you did"
                .format(trip.symbol))
        spread_ticks = float(trip.extras["spread_ticks"])
        if spread_ticks < 0:
            raise ValueError("a negative spread is not a spread: {!r}".format(spread_ticks))
        if spread_ticks and spread_ticks < ONE_TICK:
            raise ValueError(
                "a spread of {} ticks is tighter than the tick, which is the "
                "smallest increment the exchange allows".format(spread_ticks))

        aggressive = str(trip.extras.get("style", AGGRESSIVE)).lower() == AGGRESSIVE
        parts["commission"] = from_file
        for leg in (trip.entry, trip.exit):
            if leg.size == 0:
                continue
            parts["exchange"] += exchange * leg.size
            parts["regulatory"] += NFA_PER_SIDE * leg.size
            parts["commission"] += commission * leg.size
            if aggressive:
                parts["spread"] += spread_ticks * tick_value / 2 * leg.size

        return Cost(sum(parts.values()), self.currency, parts)


__all__ = ["CMEFuturesCost", "CONTRACTS", "COVERS_FROM", "NFA_PER_SIDE", "COMMISSION_TOTAL",
           "doubled_spread",
           "ONE_TICK", "AGGRESSIVE", "PASSIVE", "root_of", "MONTHS"]
