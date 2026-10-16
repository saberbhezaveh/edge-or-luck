"""Prediction markets: Polymarket and Kalshi, where the fee is a published formula.

A prediction-market contract is already the shape this engine reads. It is
bought at a price between 0 and 1, it is sold at another, or it settles at 0 or
1 -- so `entry_price`, `exit_price` and `size` need no translation and the
money is `(exit - entry) x contracts` in dollars. That is unlike a sports bet,
which had to be mapped onto a position bought at 1.00
(`engine/markets/betting.py`), and unlike futures, which needed a point value.

BOTH VENUES CHARGE THE SAME SHAPE OF FEE, which is why one module holds both:

    fee = multiplier x rate x contracts x price x (1 - price)

It peaks at a price of 50c and falls to almost nothing at either extreme, which
is the opposite of how a stock's spread behaves and is worth knowing before
reading a record full of longshots: **the fee on a 5c contract is tiny, and the
cost of being wrong about it is not.**

WHAT EACH VENUE PUBLISHES, read 2026-10-16 and confirmed by two sources each:

  Polymarket  rate by category -- crypto 0.07, sports 0.05, politics, finance,
              tech and mentions 0.04, economics, culture, weather and the rest
              0.05, geopolitics 0. Makers are never charged. No settlement fee,
              no withdrawal fee. Fees rounded to five decimals.
  Kalshi      taker  roundup(M x 0.07 x C x P x (1-P))
              maker  roundup(M x 0.0175 x C x P x (1-P)), and the maker
              multiplier is 0 unless a series says otherwise, so a resting
              order usually pays nothing. No settlement fee. Rounded UP to the
              cent, which is the venue's own rule and not ours.

AN EXIT AT EXACTLY 0 OR 1 IS A SETTLEMENT, NOT A TRADE. Neither venue quotes a
price outside 1c to 99c, so a position that ended at 0.00 or 1.00 was resolved
rather than sold -- and neither venue charges a fee to settle. The engine
therefore charges one fee, not two, on a position held to the end, and it does
not need to be told which happened. An ENTRY at exactly 0 or 1 is impossible
and is refused.

WHERE POLYMARKET'S WINDOW HAS A HOLE, and it is a real limitation rather than a
rounding of one. Polymarket was fee-free for years: taker fees arrived on
crypto on 5 January 2026, on sports on 18 February 2026 and on nearly every
remaining category on 30 March 2026. Before a category's own start date the fee
was zero -- a fact, not an estimate. The table above is the one published today
and two sources date a change to it in July 2026 and another in October 2026,
which we have from one source only. So trades BETWEEN a category's fee start
and 1 October 2026 are refused: we would be pricing them with rates we cannot
date. Extending the window needs Polymarket's own changelog and is a task about
sources rather than code.
"""
import datetime as dt
import math

from engine.costs import Cost, CostModel, MissingInput, OutOfRange, RoundTrip

TAKER, MAKER = "taker", "maker"
STYLES = (TAKER, MAKER)

# A price of exactly 0 or 1 is not a quote on either venue: the books run from
# one cent to ninety-nine. So a position that ends there was settled.
TRADEABLE_LOW, TRADEABLE_HIGH = 0.0, 1.0


def fee(price, contracts, rate, multiplier=1.0) -> float:
    """The shape both venues charge, before either one's rounding.

    Peaks at a price of 50c: `p x (1-p)` is a quarter there and a twentieth at
    5c or 95c.
    """
    if contracts < 0:
        raise ValueError("a negative number of contracts is not a size")
    if not TRADEABLE_LOW <= price <= TRADEABLE_HIGH:
        raise ValueError(
            "{!r} is not a prediction-market price: they run from 0 to 1".format(price))
    return multiplier * rate * contracts * price * (1.0 - price)


class PredictionMarketCost(CostModel):
    """What both venues share. Neither of these is instantiated directly."""

    currency = "USD"

    def point_value(self, symbol: str) -> float:
        """A contract is priced in dollars, so a point move is a dollar."""
        return 1.0

    def _rate(self, trip: RoundTrip, style: str) -> float:
        raise NotImplementedError

    def _multiplier(self, trip: RoundTrip) -> float:
        return 1.0

    def _round(self, amount: float) -> float:
        raise NotImplementedError

    def _style(self, trip: RoundTrip) -> str:
        said = str(trip.extras.get("style", TAKER)).lower()
        if said not in STYLES:
            raise ValueError("the style is {!r}, expected one of {}".format(said, STYLES))
        return said

    def assumptions(self, trip: RoundTrip) -> tuple:
        said = []
        if "style" not in trip.extras:
            said.append(
                "Your orders were taken as the ones that crossed the book, which is "
                "what a market order does. An order that rested and was taken by "
                "somebody else is charged less, or nothing at all, so this can "
                "overstate your cost and never understate it.")
        if trip.exit.price in (TRADEABLE_LOW, TRADEABLE_HIGH):
            said.append(
                "This position ended at {:.0f}, so it was held to the result rather "
                "than sold, and neither venue charges a fee to settle. One fee was "
                "charged, not two.".format(trip.exit.price))
        return tuple(said)

    def round_trip(self, trip: RoundTrip) -> Cost:
        for leg in (trip.entry, trip.exit):
            if not self.covers(leg.at.date()):
                raise OutOfRange(self.why_not(leg.at.date()))

        if trip.entry.size == 0 and trip.exit.size == 0:
            return Cost(0.0, self.currency, {"fee": 0.0})

        if not TRADEABLE_LOW < trip.entry.price < TRADEABLE_HIGH:
            raise ValueError(
                "an entry at {} is not a price anyone could have paid: these books "
                "run from one cent to ninety-nine".format(trip.entry.price))

        style = self._style(trip)
        rate = self._rate(trip, style)
        multiplier = self._multiplier(trip)

        charged = self._round(fee(trip.entry.price, trip.entry.size, rate, multiplier))
        # An exit at 0 or 1 is a settlement, and neither venue charges for one.
        if TRADEABLE_LOW < trip.exit.price < TRADEABLE_HIGH:
            charged += self._round(fee(trip.exit.price, trip.exit.size, rate, multiplier))
        return Cost(charged, self.currency, {"fee": charged})

    def why_not(self, on: dt.date) -> str:
        return "{} is outside the window this fee schedule covers".format(on)


# --- Polymarket ----------------------------------------------------------

# Nothing on Polymarket is older than this. It is a floor rather than the
# launch date: the point is only that a 1970 trade is not a Polymarket trade.
NOTHING_BEFORE = dt.date(2020, 1, 1)

# The published table is the one in force today; two sources date changes to it
# in July and October 2026, and we have those from one source only.
TABLE_IN_FORCE_FROM = dt.date(2026, 10, 1)

POLYMARKET_RATES = {
    "crypto": 0.07,
    "sports": 0.05,
    "economics": 0.05,
    "culture": 0.05,
    "weather": 0.05,
    "other": 0.05,
    "politics": 0.04,
    "finance": 0.04,
    "tech": 0.04,
    "mentions": 0.04,
    "geopolitics": 0.0,
}

# When a taker fee first existed for that category. Before its own date the fee
# was zero and that is a fact about the venue, not an estimate of ours.
POLYMARKET_FEES_FROM = {
    "crypto": dt.date(2026, 1, 5),
    "sports": dt.date(2026, 2, 18),
}
POLYMARKET_REST_FROM = dt.date(2026, 3, 30)

POLYMARKET_DECIMALS = 5          # the venue's own rounding


class PolymarketCost(PredictionMarketCost):
    """Polymarket, whose rate depends on what the market is about."""

    market = "polymarket"

    def _category(self, trip: RoundTrip) -> str:
        if "category" not in trip.extras:
            raise MissingInput(
                "no category for this market. The rate runs from nothing on world "
                "events to 0.07 on crypto, so it is the whole of the cost and this "
                "model will not pick one")
        said = str(trip.extras["category"]).strip().lower()
        if said not in POLYMARKET_RATES:
            raise MissingInput(
                "{!r} is not a category this model has a published rate for. It "
                "knows {}".format(trip.extras["category"],
                                  ", ".join(sorted(POLYMARKET_RATES))))
        return said

    def fees_from(self, category: str):
        """The day a taker fee first existed for that category, or None if never."""
        if POLYMARKET_RATES[category] == 0:
            return None
        return POLYMARKET_FEES_FROM.get(category, POLYMARKET_REST_FROM)

    def covers(self, on: dt.date) -> bool:
        """Either before any fee existed at all, or inside today's table.

        The gap between is refused rather than priced: it is where the rates
        changed and where we have one source.
        """
        if not NOTHING_BEFORE <= on <= dt.date.today():
            return False
        return on < min(POLYMARKET_FEES_FROM.values()) or on >= TABLE_IN_FORCE_FROM

    def why_not(self, on: dt.date) -> str:
        if on < NOTHING_BEFORE or on > dt.date.today():
            return "{} is not a date this venue traded on".format(on)
        return (
            "{} falls between the day Polymarket started charging taker fees and {}, "
            "the day the published table we hold took effect. The rates changed twice "
            "in that stretch and we have those changes from one source, so a trade "
            "there is refused rather than priced with a schedule we cannot date"
            .format(on, TABLE_IN_FORCE_FROM))

    def before_its_own_fee(self, category: str, on: dt.date) -> bool:
        """Whether `on` is before the day THIS category started charging.

        `covers()` is a question about a date alone, so it has to answer for
        every category at once and refuses everything after the first fee of
        any kind (crypto, 5 January 2026). But a politics trade on 1 February
        2026 was not charged, because politics had no fee until 30 March, and
        that is the venue's history rather than an estimate. A category whose
        fee is zero in today's table (geopolitics) is NOT let through here: that
        it is free today says nothing about what it was charged in the stretch
        where the rates moved.
        """
        started = self.fees_from(category)
        return started is not None and NOTHING_BEFORE <= on < started

    def round_trip(self, trip: RoundTrip) -> Cost:
        """As every venue, except that a date `covers()` refuses on the whole
        table is priced when it is before the trade's own category charged."""
        dates = [leg.at.date() for leg in (trip.entry, trip.exit)]
        if all(self.covers(on) for on in dates):
            return super().round_trip(trip)
        refused = next(on for on in dates if not self.covers(on))
        if not NOTHING_BEFORE <= refused <= dt.date.today():
            raise OutOfRange(self.why_not(refused))
        category = self._category(trip)
        if not all(self.covers(on) or self.before_its_own_fee(category, on)
                   for on in dates):
            raise OutOfRange(self.why_not(refused))
        if trip.entry.size == 0 and trip.exit.size == 0:
            return Cost(0.0, self.currency, {"fee": 0.0})
        if not TRADEABLE_LOW < trip.entry.price < TRADEABLE_HIGH:
            raise ValueError(
                "an entry at {} is not a price anyone could have paid: these books "
                "run from one cent to ninety-nine".format(trip.entry.price))
        self._style(trip)               # still refuses a style it does not know
        # Every leg is before this category's first fee, so nothing was charged.
        return Cost(0.0, self.currency, {"fee": 0.0})

    def _rate(self, trip: RoundTrip, style: str) -> float:
        category = self._category(trip)
        if style == MAKER:
            return 0.0                     # makers are never charged
        started = self.fees_from(category)
        # Judged on the EXIT, the later leg: a position opened before its
        # category charged and closed after it paid at least on the way out,
        # and charging both legs is the only direction this may be wrong in.
        if started is None or trip.exit.at.date() < started:
            return 0.0                     # the fee did not exist yet
        return POLYMARKET_RATES[category]

    def _round(self, amount: float) -> float:
        return round(amount, POLYMARKET_DECIMALS)

    def assumptions(self, trip: RoundTrip) -> tuple:
        said = list(super().assumptions(trip))
        try:
            category = self._category(trip)
        except MissingInput:
            return tuple(said)
        started = self.fees_from(category)
        if started is None:
            said.append("World-event markets carry no fee on this venue, so nothing "
                        "was charged.")
        elif trip.exit.at.date() < started:
            said.append(
                "This venue charged no fee on {} markets until {}, so nothing was "
                "charged on this one. That is the venue's history, not an estimate "
                "of ours.".format(category, started))
        return tuple(said)


# --- Kalshi --------------------------------------------------------------

KALSHI_TAKER, KALSHI_MAKER = 0.07, 0.0175
KALSHI_SCHEDULE_FROM = dt.date(2026, 7, 7)       # printed on the fee schedule
CENT = 0.01


class KalshiCost(PredictionMarketCost):
    """Kalshi, whose rate is one number and whose multiplier is per series.

    The multiplier defaults to 1 for a taker and 0 for a maker, which is the
    schedule's own default and not a choice of ours. A series with a zero taker
    multiplier is therefore overcharged unless `extras["multiplier"]` says so --
    wrong in the only direction a cost may be wrong in, and declared.
    """

    market = "kalshi"

    def covers(self, on: dt.date) -> bool:
        return KALSHI_SCHEDULE_FROM <= on <= dt.date.today()

    def why_not(self, on: dt.date) -> str:
        return ("{} is outside the window this schedule covers (from {}, the "
                "effective date printed on it)".format(on, KALSHI_SCHEDULE_FROM))

    def _rate(self, trip: RoundTrip, style: str) -> float:
        return KALSHI_MAKER if style == MAKER else KALSHI_TAKER

    def _multiplier(self, trip: RoundTrip) -> float:
        if "multiplier" in trip.extras:
            return float(trip.extras["multiplier"])
        return 0.0 if self._style(trip) == MAKER else 1.0

    # Floating point makes 1.75 / 0.01 come out as 175.00000000000003, and
    # rounding that up charges an extra cent on a fee that was already whole.
    # The quotient is rounded to nine places before the ceiling, which is far
    # finer than any fee and far coarser than the error.
    EXACT_ENOUGH = 9

    def _round(self, amount: float) -> float:
        """Up to the cent. The venue rounds up and so do we."""
        if amount <= 0:
            return 0.0
        return math.ceil(round(amount / CENT, self.EXACT_ENOUGH)) * CENT

    def assumptions(self, trip: RoundTrip) -> tuple:
        said = list(super().assumptions(trip))
        if "multiplier" not in trip.extras:
            said.append(
                "The series multiplier was taken as the schedule's default. A few "
                "series are set to zero and pay no fee at all, so this can overstate "
                "your cost and never understate it.")
        return tuple(said)


__all__ = ["PredictionMarketCost", "PolymarketCost", "KalshiCost", "fee",
           "TAKER", "MAKER", "STYLES", "POLYMARKET_RATES", "POLYMARKET_FEES_FROM",
           "POLYMARKET_REST_FROM", "TABLE_IN_FORCE_FROM", "NOTHING_BEFORE",
           "KALSHI_TAKER", "KALSHI_MAKER", "KALSHI_SCHEDULE_FROM"]
