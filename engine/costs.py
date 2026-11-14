"""One cost interface; every market is an implementation of it.

The research code had a single cost model and it was US equities all the way
down -- Section 31 on the sell leg, a tick floor in cents, a spread table keyed
by symbol. None of that is wrong, but none of it is general: a futures contract
has a tick VALUE, a crypto perpetual pays funding, a forex position pays a swap
overnight, a bet pays the vig. The arithmetic around them -- how a cost turns
into R, how it is charged against a round trip -- is the same everywhere.

So the market-specific part is pushed behind one small interface and the rest
of the engine never learns which market it is looking at.

Two rules are built into the interface rather than left to each implementation,
because both were paid for in bugs:

  * A MODEL THAT LACKS AN INPUT RAISES. It does not substitute a default, a
    median, or a "typical" value. `MissingInput` exists so that an absent fact
    stays absent instead of becoming a plausible number -- the single most
    expensive mistake in the research that preceded this.

  * A MODEL IS DATED. Fee schedules, tick rules and exchange fees change by
    regulation, and a stale rate silently rewrites every result computed with
    it. `covers()` is not advisory: the contract test refuses an implementation
    that answers for a date outside the range its own rates were read for.
"""
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Mapping

BUY, SELL = "buy", "sell"
SIDES = (BUY, SELL)


class MissingInput(Exception):
    """A fact the model needs was not supplied, and it will not be invented."""


class OutOfRange(Exception):
    """The trade is dated outside the window this model's rates were read for."""


@dataclass(frozen=True)
class Leg:
    """One fill. `size` is in whatever unit the market counts in."""
    price: float
    size: float
    side: str
    at: datetime

    def __post_init__(self):
        if self.side not in SIDES:
            raise ValueError("side is {!r}, expected one of {}".format(self.side, SIDES))
        if self.price < 0:
            raise ValueError("a negative price is not a price: {!r}".format(self.price))
        if self.size < 0:
            raise ValueError("a negative size is not a size: {!r}".format(self.size))


@dataclass(frozen=True)
class RoundTrip:
    """A closed position: how it was opened and how it was closed.

    `extras` carries what one market needs and another has never heard of --
    the contract code for futures, the funding payments for a perpetual, the
    swap for forex, the quoted spread when the caller measured it. A model
    reads only its own keys and raises `MissingInput` for one it needs and did
    not get.
    """
    symbol: str
    entry: Leg
    exit: Leg
    extras: Mapping[str, object] = field(default_factory=dict)

    @property
    def on(self) -> date:
        return self.entry.at.date()


@dataclass(frozen=True)
class Cost:
    """What the round trip cost, and what it was made of.

    `parts` must sum to `total`; the contract test checks it. A part may be
    negative only where the market really pays the holder -- a positive carry
    on a forex swap, a funding payment received. Fees and spread never can be.
    """
    total: float
    currency: str
    parts: Mapping[str, float]


class CostModel:
    """What every market implementation must provide.

    Subclass it, set `market` and `currency`, and implement `round_trip` and
    `covers`. Then point the contract test at it.
    """

    market = ""
    currency = ""

    #: Does this market hand us a day? A stock market opens and closes, and a
    #: futures contract has a daily settlement; crypto has neither, so the day
    #: the clustered error groups by has to be chosen, and a chosen day needs
    #: the falsification clause in `engine/sessions.py`. Default True, because
    #: every market that came before crypto supplied its own.
    supplies_its_own_day = True

    #: How this market charges, as C1 says it on the sheet. It was a
    #: hard-coded sentence until crypto arrived, where it was simply false:
    #: a venue's fee IS a share of what was traded. A line on the sheet that
    #: is true of one market and not another belongs to the market.
    charged_how = "per unit, not as a share of notional"

    #: Does the model add fees of its own on top of whatever the file's
    #: commission column said? CME's exchange and NFA fees are added, so a
    #: broker figure that already included them is counted twice and C1 says
    #: so. A crypto venue's fee is the whole charge and nothing goes on top,
    #: so that warning would be a warning about nothing.
    adds_its_own_fees = True

    #: What C1 says about the file's own commission column, when the market
    #: wants to say it itself. The two sentences `adds_its_own_fees` chooses
    #: between were both FALSE in forex -- nothing of ours goes on top of the
    #: dealer's commission, so the "added on top" sentence contradicted the
    #: sheet's own sourced line two sentences earlier ("retail forex has no
    #: exchange and no central clearing house"), and the other sentence calls
    #: the dealer a venue and claims nothing was added when the declared
    #: spread was. A line on the sheet that is true of one market and not
    #: another belongs to the market, so a market may write its own. Empty
    #: means `adds_its_own_fees` picks, as it did before forex arrived.
    about_the_commission = ""

    #: Can a fee in this market really be NEGATIVE? A broker that writes its
    #: costs as negative numbers is using a sign convention, and `read_fills`
    #: takes the absolute value so that convention cannot make a cost look
    #: like income. A crypto venue that pays its makers is not using a
    #: convention: on the first real records inspected, several addresses were
    #: 95-100% maker and WERE paid to trade. The column alone cannot tell the
    #: two apart. The market can, so the market says.
    rebates_are_real = False

    #: Columns of the submitted file this market needs carried through to the
    #: trade untouched, beyond the ones every record has. A perpetual needs
    #: the funding its position paid, which is a number no rate of ours can
    #: reconstruct; `engine.record.read` is handed this as `extras_columns`.
    carries = ()

    def round_trip(self, trip: RoundTrip) -> Cost:
        raise NotImplementedError

    def covers(self, on: date) -> bool:
        """True when this model's rates were read for a window containing `on`."""
        raise NotImplementedError

    def assumptions(self, trip: RoundTrip) -> tuple:
        """What this model took on faith for this trip, in the submitter's words.

        A cost model is allowed to assume -- a futures spread of one tick, a
        stock trade that crossed the spread on both legs -- and both of those
        assumptions can only make a record look worse, which is why they are
        permitted at all. What is not permitted is assuming quietly. Whatever
        comes back here is printed on the sheet, so the person reading it knows
        which part of their cost was measured and which was taken as given.

        Returns an empty tuple when the model measured everything it charged.
        """
        return ()

    def point_value(self, symbol: str) -> float:
        """What a price move of 1.0 on ONE unit of this instrument is worth.

        One for a share: a dollar of price move on one share is a dollar. Fifty
        for an E-mini S&P contract, two for a Micro Nasdaq, 125,000 for a euro
        future. It belongs to the market and not to the arithmetic, which is why
        it is asked of the model and never assumed.

        This was missing from the first version of this interface and the
        omission was invisible while the only market was equities, where the
        number is 1. It surfaced on the first futures contract: a cost in
        dollars divided by a stop measured in index points is not a multiple of
        what was risked, it is nothing at all.
        """
        raise NotImplementedError


COMMISSION_TOTAL = "commission_total"


def charged_commission(extras) -> float:
    """What the broker says it charged for this whole round trip, or zero.

    `extras[COMMISSION_TOTAL]` is the figure out of the submitted file, for the
    round trip and not per side -- a broker's own number beats any rate we could
    be told about, because it is what was actually taken. Zero when the file
    carried none, which is not the same as a broker that charges nothing: the
    caller distinguishes those, and `engine.record.Record.commissions` says
    which happened.
    """
    if COMMISSION_TOTAL not in extras:
        return 0.0
    value = float(extras[COMMISSION_TOTAL])
    if value < 0:
        raise ValueError("a negative commission is not a commission: {!r}".format(value))
    return value


def in_r(cost: float, stop_distance: float, size: float, point_value: float) -> float:
    """Cost as a fraction of what was risked.

    The research measured results in R -- multiples of the distance to the stop
    -- and charged cost per share. Mixing the two is how a cost gets quietly
    divided by notional and comes out ten times too small, so the conversion
    lives in one place.

    `point_value` is required rather than defaulted to one. Defaulting it would
    be right for equities and silently wrong for every other market. Measured,
    not imagined: one ES contract, a 5-point stop, the model's own round trip of
    $15.99 is 0.064R -- and without the $50 a point it reads as 3.20R, a cost
    larger than the whole of what was risked, in the direction that fails an
    honest record.
    """
    if stop_distance is None:
        raise MissingInput("no stop distance: the result cannot be expressed in R")
    if stop_distance <= 0:
        raise ValueError("a stop distance of {!r} is not a distance".format(stop_distance))
    if size <= 0:
        raise ValueError("a size of {!r} risks nothing".format(size))
    if point_value is None or point_value <= 0:
        raise MissingInput(
            "no point value for this instrument, so a price move cannot be turned "
            "into money and R cannot be formed")
    return cost / (stop_distance * size * point_value)


def in_bps(cost: float, price: float, size: float) -> float:
    """Cost as basis points of notional. Reported, never used as the bar."""
    notional = price * size
    if notional <= 0:
        raise ValueError("no notional to take basis points of")
    return cost / notional * 10_000
