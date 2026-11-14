"""Retail foreign exchange: the market with no price to check against.

Task `p8b`. It was on the plan as "waiting for demand" and Saber overruled
that on 14 November 2026 -- he decides what the demand is, and the demand is to
be made rather than waited for.

WHAT THIS MODEL PUBLISHES: nothing, for the reason `engine/markets/crypto.py`
gives and more so. Retail forex is traded off-exchange: "there is no exchange
or central clearinghouse" and "there is no central marketplace in the retail
off-exchange forex market" (SEC/investor.gov, Investor Bulletin on forex), and
"you are trading only against your dealer" (CFTC, Eight Things You Should Know
Before Trading Forex). There is therefore no venue whose schedule anybody can
look up: the dealer IS the market. "Some dealers charge a per-trade commission,
while others charge a mark-up by widening the spread", and "some dealers may
charge both" (SEC). So every figure in a forex cost comes out of the
submitter's own account, and the sheet says which.

WHAT IT DOES PUBLISH, and it is not a number: the structure above. That is a
dated claim -- read from bulletins, the oldest dated 20 July 2011 -- so a
record from before them is refused rather than priced on a market nobody here
looked at.

THE SPREAD IS REQUIRED, IN THE UNITS OF THE PRICE. Not in pips. A pip is the
last decimal place a platform shows for a pair, which is a convention of the
submitter's platform and not a fact this engine is entitled to assert -- the
regulator pages above do not define one, and a model that assumed 0.0001 would
be out by a factor of a hundred on a yen pair. So the number asked for is in
the same units as the price, and the page says what that means in the
submitter's own terms.

WHAT IT CHARGES FOR HOLDING. Whatever the submitted file says it was charged,
and nothing else. A position held overnight is financed, and NONE of the four
regulator pages read for this task documents a rollover, swap or carry
convention -- the nearest sentence is the CFTC's generic "all credits,
financing charges, fees, and other expenses". A rate of ours would therefore be
a number nobody checked, so a trade held past a day boundary has to carry its
financing out of the file (the same `funding` column a perpetual uses) or it is
not priced at all. An intraday trade is financed by nothing and needs none.

WHAT IT DOES NOT CLAIM. That the price in the file is wrong, or unverifiable.
The CFTC tells a trader to "Compare prices with third-party sources", so
verification is possible -- by them, not by us. What the sheet says is narrower
and sourced: the price came from the dealer who was the counterparty, and it
"may not provide the best price available in the market" (SEC). Nothing here
checks it against anything.

THE SIZE COLUMN IS READ AS IT STANDS. A forex export may write 0.10 meaning a
tenth of a standard lot, or 10,000 meaning units of the base currency, and
nothing in the file says which. It does not have to: every number this report
prints is a ratio -- the cost against the notional, the result against what was
risked -- and both sides of every one of those ratios scale with the size, so a
size written in lots rather than units cancels out. The assumption is printed
anyway, because an assumption that cannot change an answer is still an
assumption.
"""
import datetime as dt

from engine.costs import (Cost, CostModel, MissingInput, OutOfRange,
                          RoundTrip, charged_commission)

#: The financing a position paid while it was held, out of the submitted file.
#: The same column name a perpetual's funding uses: one column, two markets,
#: and `engine.record.NUMERIC_OPTIONAL` already reads it as money.
FINANCING = "funding"

SPREAD = "spread"
STYLE, AGGRESSIVE, PASSIVE = "style", "aggressive", "passive"

#: The oldest of the pages the sentences in `assumptions()` are quoted from:
#: the SEC's investor bulletin on forex, dated 20 July 2011. Nothing dated is
#: PUBLISHED by this model -- the spread, the commission and the financing are
#: all the submitter's own -- but the market's structure is a claim too, and
#: that claim was read from bulletins rather than from the market. What the
#: retail market looked like before they were written was not checked, so a
#: record from before them is refused rather than priced on a structure nobody
#: here read for it. `engine/cost_contract.py` refused the first version of
#: this model, which covered every date, and the contract was right: a model
#: that covers every date has no dated claims, and this one has one.
COVERS_FROM = dt.date(2011, 7, 20)


class ForexCost(CostModel):
    """A spread the submitter crossed, a commission their dealer charged, and
    the financing their statement says they paid."""

    market = "forex"

    #: The cost of a round trip in a pair is in the pair's QUOTE currency --
    #: dollars for EUR/USD, yen for USD/JPY -- so this model names the
    #: currency it charges in rather than claiming a code it cannot know from
    #: a symbol it was never given a convention for. Everything the sheet
    #: prints is a ratio, and a ratio has no currency.
    currency = "the pair's quote currency"

    carries = (FINANCING,)

    #: Neither of the two sentences `adds_its_own_fees` chooses between is true
    #: here, which is how this was found: the sheet said "retail forex has no
    #: exchange and no central clearing house" and then, eight lines down,
    #: "exchange and regulatory fees were added on top of it". Nothing of ours
    #: is added to the dealer's commission -- but the declared spread is
    #: charged, so "nothing was added" would be false too.
    about_the_commission = (
        "The commission is your dealer's own figure, out of your file, and no "
        "fee of ours was added on top of it: every figure in this cost is one "
        "you supplied -- the spread you gave, your dealer's commission, and "
        "the financing your file carried. If your dealer charged something "
        "your statement shows and none of those carry, the figure here is too "
        "low and the sheet is wrong in your favour.")

    def covers(self, on: dt.date) -> bool:
        """The window the market's STRUCTURE was read for, not a rate window.

        This model publishes no rate at all, and the first version of it
        therefore covered every date -- which the contract refused, and the
        contract was right. The structure the sheet asserts (no exchange, no
        clearing house, the dealer as counterparty) is a dated claim like any
        other: it was read from regulator bulletins, the oldest published on
        20 July 2011, and what the retail market looked like before them was
        not checked here.
        """
        return COVERS_FROM <= on <= dt.date.today()

    def point_value(self, symbol: str) -> float:
        """A price move of 1.0 on one unit of the base currency is one unit of
        the quote currency. The pair's own convention -- lots, contract sizes
        -- scales both the cost and the notional, and cancels in every ratio
        on the sheet."""
        return 1.0

    def held_overnight(self, trip: RoundTrip) -> bool:
        """Whether this position was open across a day boundary.

        The boundary is the one `engine/sessions.py` uses and for the reason
        it gives: a file's clock is read as the file's own. A position opened
        and closed inside one of the file's days paid no financing; one that
        was not, did.
        """
        return trip.entry.at.date() != trip.exit.at.date()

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
        said.append(
            "Retail forex has no exchange and no central clearing house, and "
            "your dealer was the counterparty to every one of these trades "
            "rather than your agent. The prices in this file are the ones that "
            "dealer showed you, and a dealer's price may not be the best price "
            "available in the market. Nothing in this report checks them "
            "against an independent source -- and you can: compare them with a "
            "third party's prices for the same minutes.")
        said.append(
            "The size column was read exactly as your file wrote it, whether "
            "that is lots or units of the base currency. Every number on this "
            "sheet is a ratio and the size is on both sides of it, so this "
            "cannot move the result -- but it is said rather than assumed.")
        if not self.held_overnight(trip):
            said.append(
                "This position was opened and closed inside one day of your "
                "file's own clock, so no overnight financing was charged.")
        return tuple(said)

    def round_trip(self, trip: RoundTrip) -> Cost:
        for leg in (trip.entry, trip.exit):
            if not self.covers(leg.at.date()):
                raise OutOfRange(
                    "{} is before the bulletins this model's description of the "
                    "retail forex market was read from ({} onwards), and what "
                    "that market was before them was not checked here"
                    .format(leg.at.date(), COVERS_FROM))

        if trip.entry.size == 0 and trip.exit.size == 0:
            return Cost(0.0, self.currency,
                        {SPREAD: 0.0, "commission": 0.0, "financing": 0.0})

        if SPREAD not in trip.extras:
            raise MissingInput(
                "no spread for {}: in retail forex the dealer is the market, so "
                "there is no published spread of ours to fall back on, and "
                "charging nothing is the assumption that makes a record look "
                "best. Give the spread you crossed, in the same units as the "
                "price".format(trip.symbol))
        spread = float(trip.extras[SPREAD])
        if spread < 0:
            raise ValueError("a negative spread is not a spread: {!r}".format(spread))

        parts = {SPREAD: 0.0, "commission": charged_commission(trip.extras),
                 "financing": self._financing(trip)}
        if str(trip.extras.get(STYLE, AGGRESSIVE)).lower() == AGGRESSIVE:
            for leg in (trip.entry, trip.exit):
                if leg.size:
                    parts[SPREAD] += spread / 2 * leg.size
        return Cost(sum(parts.values()), self.currency, parts)

    def _financing(self, trip: RoundTrip) -> float:
        """What this position was charged for being held, out of the file.

        Signed, like a perpetual's funding: a carry trade really is PAID to
        hold the position, and `engine.costs.Cost` allows a negative part for
        exactly that reason.
        """
        if not self.held_overnight(trip):
            return 0.0
        if FINANCING not in trip.extras:
            raise MissingInput(
                "this position in {} was held past the end of a day in your "
                "file's clock, so it was financed -- and no rate of ours can "
                "say by how much. None of the regulator pages this model was "
                "built from documents a rollover convention, and a dealer's "
                "swap is its own: per pair, per night, per direction. Map the "
                "financing or swap column from your statement, or a trade held "
                "overnight comes back unpriced rather than priced with a number "
                "we made up".format(trip.symbol))
        return float(trip.extras[FINANCING])


__all__ = ["ForexCost", "COVERS_FROM", "FINANCING", "SPREAD", "STYLE",
           "AGGRESSIVE", "PASSIVE"]
