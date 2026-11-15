"""Listed shares outside the United States. Task `p8c`.

It stood on the plan as "waiting for demand" until 14 November 2026, when
Saber overruled that: he decides what the demand is, and it is to be made
rather than waited for.

The plan said these markets are the US model with a different fee table,
and that is right about the structure and wrong about how easy the table is.
A share is a share: a price move of one on one share is one unit of the quote
currency, both legs cross a spread, and the broker's commission is in the
file. What differs is the STATUTORY charge -- the tax or duty the state takes
on the transaction itself -- and that is the only market-specific thing here.

WHICH MARKETS EXIST HERE, AND WHY SO FEW. A market is in `config.toml`'s
`[listed_equity.*]` table only if its rate was read from the authority that
sets it, verbatim, with the quote and the URL beside it. Today that is the
United Kingdom and nothing else.

  * Today that is the United Kingdom, France, Italy and India. Each one's rate
    was read off the page of the authority that sets it, in that authority's
    own words, and the quote and the URL sit beside the number in
    `config.toml`.
  * Japan, Canada, Australia and Brazil are NOT here. For three of them the
    expected answer is "no transaction tax at all", and that is exactly the
    answer that must not be guessed: zero is the most flattering number on
    offer, and "that country probably has none" is not a source. An authority
    publishes the tax it levies; it does not publish the taxes it does not
    levy, so this is harder to source than a rate, not easier.
  * India nearly did not make it, twice, for the same reason. The first
    attempt read its rates out of a summary a model wrote of the page rather
    than out of the page, and was excluded for it. The second attempt read the
    page -- and the rate it states carries NO date, so the window this model
    prices India in starts on the day the page itself says it was last
    reviewed. That is nearly useless and it is honest; `config.toml` says what
    would widen it.

A SAME-DAY ROUND TRIP IS A DIFFERENT TRADE IN THIS TAX, in three of the four
markets, and in each case the authority says so rather than us. France taxes
the net buying position at the end of the settlement day and its own worked
example shows a day of matched buys and sells leaving nothing to tax; Italy
taxes "il saldo netto di giornata per singolo strumento finanziario"; India
puts a sale settled "otherwise than by the actual delivery or transfer" in a
row of its own, at a quarter of the delivery rate, with no purchase-side rate
at all. So a market's table may carry `intraday_buy_rate` and
`intraday_sell_rate`, and a round trip whose two legs fall on one day of the
FILE'S OWN CLOCK is charged at those instead. The UK table carries neither,
which is a statement and not an omission: no page we read says a share bought
and sold the same day escapes SDRT.

A market not in the table is REFUSED BY NAME. The refusal says which market,
that nobody has read its statutory charges, and that charging nothing would be
the assumption that makes a record look best -- which is the one direction a
cost is never allowed to be wrong in (`p3e`).

THE SPREAD IS IN THE UNITS OF THE PRICE. Not in cents: the US door asks for
cents because a cent is the unit a US trader observes, and there is no such
unit here that is true of pence, yen, rupees and reais at once. A number in
the units of the price means the same thing in every market, which is why the
forex door asks for it the same way.
"""
import datetime as dt

from core.config import CONFIG
from engine.costs import (BUY, Cost, CostModel, MissingInput, OutOfRange,
                          RoundTrip, charged_commission)

#: The statutory tables, read from the authorities that set them. A key here is
#: a market this model can price; anything else is refused by name.
STATUTORY = CONFIG["listed_equity"]

SPREAD = "spread"
STYLE, AGGRESSIVE, PASSIVE = "style", "aggressive", "passive"

#: The keys of a market's sourced table. `INTRADAY + BUY_RATE` is the rate for
#: a round trip that opened and closed inside one day; a table without it says,
#: by its silence, that this market does not care how long the share was held.
BUY_RATE, SELL_RATE, INTRADAY = "buy_rate", "sell_rate", "intraday_"
ALSO_SAYS, INTRADAY_SAYS = "also_says", "intraday_says"


def markets() -> tuple:
    """The markets whose statutory charges have been read from a source."""
    return tuple(sorted(STATUTORY))


class NoSourceForThisMarket(MissingInput):
    """A market whose statutory charges nobody has read. Not priced."""


class ListedEquityCost(CostModel):
    """Shares on one named market, with that market's statutory charge."""

    currency = "the market's own currency"

    def __init__(self, where: str):
        if where not in STATUTORY:
            raise NoSourceForThisMarket(
                "no statutory charges have been read for {!r}. This model "
                "prices a market only when the tax or duty the state takes on "
                "the transaction has been read from the authority that sets it, "
                "with the quote and the URL in config.toml -- and charging "
                "nothing instead would be the assumption that makes a record "
                "look best, which is the one direction a cost may not be wrong "
                "in. The markets that have been read: {}".format(
                    where, ", ".join(markets())))
        self.where = where
        self.rates = STATUTORY[where]

    @property
    def market(self) -> str:
        """The door the submitter chose, not the bare country.

        The sheet prints this beside the word "Market", and `uk` alone there
        does not say what was priced -- the same label would fit a futures
        contract or a spot pair on the same exchange.
        """
        return "listed_equity.{}".format(self.where)

    @property
    def about_the_commission(self) -> str:
        """The statutory charge is named, because "exchange and regulatory
        fees" is not what a stamp duty is, and the sheet has already said what
        was added and at what rate."""
        return (
            "The commission is your broker's own figure, out of your file. The "
            "statutory charge above ({}) was added on top of it, so if your "
            "broker's figure already included it, it is counted twice -- which "
            "overstates the cost and never understates it. No exchange or "
            "regulatory fee of ours went on top: none was read for this "
            "market.".format(self.rates["name"]))

    def covers(self, on: dt.date) -> bool:
        """The window this market's statutory rate was read for."""
        return self.rates["covers_from"] <= on <= dt.date.today()

    def point_value(self, symbol: str) -> float:
        """One unit of price on one share is one unit of the quote currency --
        the market where the number is 1, like the United States."""
        return 1.0

    def taxes_a_same_day_round_trip_differently(self) -> bool:
        """Whether this market's own table says a same-day round trip differs.

        An absent pair of intraday rates means the market taxes a share held
        for a minute exactly as it taxes one held for a year -- which is what
        the UK pages say, by saying nothing else.
        """
        return INTRADAY + BUY_RATE in self.rates

    def squared_off_same_day(self, trip: RoundTrip) -> bool:
        """Both legs inside one day of the FILE'S own clock.

        The same boundary `engine/sessions.py` uses and the same one the forex
        model asks about financing with, for the same reason: a file's clock is
        read as the file's own. What the three taxes that care about this
        actually measure is the settlement day, which no fill export carries --
        but a purchase and a sale of one instrument on one market on one day
        settle together, so a round trip inside a day nets to nothing wherever
        the net is what is taxed. That is the reading; it is disclosed.
        """
        return trip.entry.at.date() == trip.exit.at.date()

    def _rate(self, which: str, same_day: bool) -> float:
        """The rate for one side, which depends on how long it was held."""
        if same_day and self.taxes_a_same_day_round_trip_differently():
            return self.rates[INTRADAY + which]
        return self.rates[which]

    def assumptions(self, trip: RoundTrip) -> tuple:
        said = []
        if str(trip.extras.get(STYLE, AGGRESSIVE)).lower() == AGGRESSIVE:
            said.append(
                "Both legs were taken as crossing the spread you gave. An order "
                "that rested and was filled pays none of it, so this can "
                "overstate your cost and never understate it.")
        else:
            said.append(
                "Your orders were taken as resting, so no spread was charged. "
                "That was supplied, not measured, and it is the assumption that "
                "makes a record look best.")
        same_day = self.squared_off_same_day(trip)
        said.append(
            "The statutory charge for this market was read as {} on a purchase "
            "and {} on a sale, from the authority that sets it ({}). Your "
            "broker's own commission is whatever your file says it was. If this "
            "market charges something else that your statement shows and this "
            "does not, the figure here is too low and the sheet is wrong in "
            "your favour.".format(
                _as_percent(self._rate(BUY_RATE, same_day)),
                _as_percent(self._rate(SELL_RATE, same_day)),
                self.rates["source"]))
        # Which side of the day boundary a trade fell on changed the rate
        # above, so the sheet says which side it was -- both ways round. A
        # reader told only about the cheap case would not know the expensive
        # one existed, and a reader told only about the expensive one would
        # not know their own next trade could be cheaper.
        if self.taxes_a_same_day_round_trip_differently():
            if same_day:
                said.append(self.rates[INTRADAY_SAYS])
            else:
                said.append(
                    "This position was held past a day boundary of your file's "
                    "own clock, so the full rate applied. A round trip that "
                    "opened and closed inside one day is taxed differently in "
                    "this market, and more cheaply.")
        # Whatever else the market's own table has to say about its scope, in
        # the words written beside the rate rather than in a rule here.
        said.extend(self.rates.get(ALSO_SAYS, ()))
        return tuple(said)

    def round_trip(self, trip: RoundTrip) -> Cost:
        for leg in (trip.entry, trip.exit):
            if not self.covers(leg.at.date()):
                raise OutOfRange(
                    "{} is outside the window this market's statutory rate was "
                    "read for ({} to today)".format(
                        leg.at.date(), self.rates["covers_from"]))

        if trip.entry.size == 0 and trip.exit.size == 0:
            return Cost(0.0, self.currency,
                        {SPREAD: 0.0, "commission": 0.0, "statutory": 0.0})

        if SPREAD not in trip.extras:
            raise MissingInput(
                "no quoted spread for {}: this model will not invent one"
                .format(trip.symbol))
        spread = float(trip.extras[SPREAD])
        if spread < 0:
            raise ValueError("a negative spread is not a spread: {!r}".format(spread))

        parts = {SPREAD: 0.0, "commission": charged_commission(trip.extras),
                 "statutory": 0.0}
        for leg in (trip.entry, trip.exit):
            if leg.size == 0:
                continue
            rate = self._rate(BUY_RATE if leg.side == BUY else SELL_RATE,
                              self.squared_off_same_day(trip))
            parts["statutory"] += rate * leg.price * leg.size
            if str(trip.extras.get(STYLE, AGGRESSIVE)).lower() == AGGRESSIVE:
                parts[SPREAD] += spread / 2 * leg.size
        return Cost(sum(parts.values()), self.currency, parts)


def _as_percent(rate: float) -> str:
    return "nothing" if not rate else "{:g}%".format(rate * 100)


__all__ = ["ListedEquityCost", "NoSourceForThisMarket", "STATUTORY", "markets",
           "SPREAD", "STYLE", "AGGRESSIVE", "PASSIVE",
           "BUY_RATE", "SELL_RATE", "INTRADAY", "ALSO_SAYS", "INTRADAY_SAYS"]
