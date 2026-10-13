"""US listed equities: the first implementation of the cost interface.

It is a thin shell over `analysis/costs.py`, which holds the measured and
published numbers. Nothing is re-derived here; the shell exists so the engine
can price a trade without knowing it is looking at a stock.

Three choices are made here and each is declared rather than buried:

  * THE SPREAD IS NOT INVENTED. It must be supplied in `extras["spread"]`, in
    dollars. Without it the model raises `MissingInput`. It is then checked
    against the legal tick floor for that date, and a spread below the floor is
    refused as a data error rather than used.

  * BOTH LEGS CROSS THE SPREAD unless `extras["style"]` says otherwise. A
    resting limit order that is taken does not pay it, so this overcharges a
    patient trader. That is deliberate: the error can only make a record look
    worse, never better, and a cost assumption that can only reduce the chance
    of a false pass needs no evidence behind it.

  * TODAY'S PUBLISHED RATES ARE USED BACK TO 2021 AND NO FURTHER. The Section
    31 rate has ranged about $5 to $28 per million over that window, which on a
    $200 share is under half a cent either way against a spread measured in
    whole cents -- the bound is written in `config.toml` beside the rates.
    Before 2021 the bound is not argued, so the model refuses the trade instead
    of pricing it with rates that were never checked for it.
"""
import datetime as dt

from analysis.costs import implausible, regulatory_fees, tick_floor
from engine.costs import (BUY, SELL, Cost, CostModel, MissingInput, OutOfRange,
                          RoundTrip, charged_commission)

COVERS_FROM = dt.date(2021, 1, 1)
AGGRESSIVE, PASSIVE = "aggressive", "passive"


class USEquityCost(CostModel):
    market = "us_equity"
    currency = "USD"

    def covers(self, on: dt.date) -> bool:
        return COVERS_FROM <= on <= dt.date.today()

    def point_value(self, symbol: str) -> float:
        """A dollar of price move on one share is a dollar. This is the market
        where the number is 1, which is why the interface went without it at
        first and why that was a mistake."""
        return 1.0

    def assumptions(self, trip: RoundTrip) -> tuple:
        """The spread itself is supplied as a measured quote; which side of it
        the order sat on is not."""
        if str(trip.extras.get("style", AGGRESSIVE)).lower() != AGGRESSIVE:
            return ("Your orders were taken as resting, so no spread was charged. "
                    "That was supplied, not measured, and it is the assumption "
                    "that makes a record look best.",)
        return ("Both legs were taken as crossing the spread. A resting order "
                "that was filled pays none of it, so this can overstate your "
                "cost and never understate it.",)

    def round_trip(self, trip: RoundTrip) -> Cost:
        for leg in (trip.entry, trip.exit):
            if not self.covers(leg.at.date()):
                raise OutOfRange(
                    "{} is outside the window these rates were checked for "
                    "({} to today)".format(leg.at.date(), COVERS_FROM)
                )

        if trip.entry.size == 0 and trip.exit.size == 0:
            return Cost(0.0, self.currency,
                        {"sec": 0.0, "taf": 0.0, "cat": 0.0, "spread": 0.0,
                         "commission": 0.0})

        if "spread" not in trip.extras:
            raise MissingInput(
                "no quoted spread for {}: this model will not invent one".format(trip.symbol)
            )
        spread = float(trip.extras["spread"])
        if spread < 0:
            raise ValueError("a negative spread is not a spread: {!r}".format(spread))

        # Most US equity brokers now charge nothing, so there is no rate to
        # require -- but if the file carried a commission it was charged, and
        # ignoring it would understate the cost.
        parts = {"sec": 0.0, "taf": 0.0, "cat": 0.0, "spread": 0.0,
                 "commission": charged_commission(trip.extras)}
        for leg in (trip.entry, trip.exit):
            if leg.size == 0:
                continue
            # A locked market -- bid equal to ask -- is rare but real, and
            # `implausible` names it rather than calling it an error.
            if spread > 0:
                why = implausible(spread, leg.price, on=leg.at.date())
                if why:
                    raise ValueError("the supplied spread cannot be right: {}".format(why))
            fees = regulatory_fees(leg.price, leg.size, leg.side)
            parts["sec"] += fees["sec"]
            parts["taf"] += fees["taf"]
            parts["cat"] += fees["cat"]
            if str(trip.extras.get("style", AGGRESSIVE)).lower() == AGGRESSIVE:
                parts["spread"] += spread / 2 * leg.size

        return Cost(sum(parts.values()), self.currency, parts)


__all__ = ["USEquityCost", "COVERS_FROM", "AGGRESSIVE", "PASSIVE", "BUY", "SELL"]
