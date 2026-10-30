"""Crypto: the market where the largest cost is not on the trade.

A stock or a futures contract costs what it costs at the moment you trade it.
A perpetual also charges you for HOLDING it: every settlement, the whole
notional is multiplied by the funding rate and paid to the other side. OKX
settles at 00:00, 08:00 and 16:00 UTC by default and charges only a position
open at the mark; Deribit accrues continuously and pays at 08:00 UTC. The
mechanism differs by venue, and the one thing true everywhere is that the
charge is on the notional, per settlement, for as long as the position is open
-- so unlike a fee it is not bounded by the trade.

That is why this model exists and it is the only claim it makes about
magnitude. Whether funding is usually bigger than the fees is an empirical
question we have not measured: the academic source we read (Fundamentals of
Perpetual Futures, arXiv 2212.06888, Bitcoin perpetuals on five venues
2020-2022) plots annualised funding but states no average, and nothing in it
compares funding against fees. So the sheet says the mechanism and not a
number nobody measured.

WHAT THIS MODEL PUBLISHES: nothing. There is no table of rates in this file,
and that is a decision rather than an omission.

  For CME futures we publish the exchange fee, because CME is one venue with
  one schedule anybody can check. In crypto the venue IS the broker: the fee
  is Binance's or Bybit's or OKX's, it varies by tier, by whether the fee was
  paid in the venue's own token, and by the month. There is no fee here that
  is independent of who the submitter traded with, so there is nothing for us
  to publish that would be true of their fills -- and a table would be stale
  within a quarter, at which point `covers()` would start refusing the dates
  people actually trade on.

  Every figure in a crypto cost therefore comes from the submitter's own
  export, which carries it: a futures trade history has a fee column per fill,
  and funding is a separate record in the transaction ledger (on Binance,
  income type FUNDING_FEE). The second file is the one people forget, and the
  refusal below names it.

WHAT IT REFUSES. Inverse, coin-margined contracts -- the ones quoted in USD
and settled in the coin. Their position value is size DIVIDED by price, which
inverts the sign of the relationship between a price move and the money, and
the stop-to-R arithmetic the whole sheet rests on is no longer what it says it
is. One source documents the formula. That is not enough to price somebody's
record by, so the model names the instrument and declines.

THE SPREAD IS REQUIRED AND HAS NO DEFAULT. There is no exchange minimum to
fall back on the way there is in futures, and charging nothing is the
assumption that makes a record look best -- which is the one direction a cost
is not allowed to be wrong in. A record whose submitter cannot say what they
crossed comes back unpriced, with C1 saying so, which is what `p3e` decided
happens when we do not know something.
"""
import datetime as dt

from engine.costs import (COMMISSION_TOTAL, Cost, CostModel, MissingInput,
                          OutOfRange, RoundTrip, charged_commission)

#: The only dated claim in this file is the MECHANISM -- funding charged on
#: notional at a venue's settlements -- and the source that documents it
#: across venues covers 2020 onwards. Earlier records would be priced on a
#: mechanism nobody here has checked for their period.
COVERS_FROM = dt.date(2020, 1, 1)

AGGRESSIVE, PASSIVE = "aggressive", "passive"

#: Basis points, because a crypto tick is a different size on every pair and
#: a spread quoted in price units says nothing without the price beside it.
BPS = 10_000.0

#: `extras` keys this model reads.
FEES_PAID = "fees_paid"
#: The same word the submitted file's column is mapped to
#: (`engine.record.OPTIONAL`), so that one name is used from the header the
#: submitter picked all the way to the cost. A second name for one quantity is
#: a place for the two to drift apart.
FUNDING_PAID = "funding"
SPREAD_BPS = "spread_bps"
STYLE = "style"

#: Written the way the exports write them, so that a symbol can be recognised
#: as coin-margined before it is priced as though it were not.
INVERSE_MARKS = ("USD_PERP", "-USD-SWAP", "USDC_PERP_INVERSE")


def is_inverse(symbol: str) -> bool:
    """Coin-margined, in the spellings the three big venues use.

    Binance writes BTCUSD_PERP for the inverse and BTCUSDT for the linear;
    OKX writes BTC-USD-SWAP against BTC-USDT-SWAP. The linear ones all carry
    the stablecoin in the quote, so the test is for the inverse spelling and
    not against a list of the linear ones -- a pair this file has never heard
    of is linear if it is quoted in a stablecoin, which is the common case and
    the safe one to be right about.
    """
    text = str(symbol).strip().upper().replace("/", "-")
    return any(mark in text for mark in INVERSE_MARKS)


class _CryptoCost(CostModel):
    """What spot and perpetual share: fees from the file, spread declared."""

    currency = "USDT"
    charges_funding = False

    charged_how = "as your venue charged it, a share of what you traded"
    rebates_are_real = True
    adds_its_own_fees = False

    #: It never closes. The day the clustered error groups by is therefore a
    #: choice of ours, which is what `engine/sessions.py` and the
    #: pre-registration behind it exist for.
    supplies_its_own_day = False

    def covers(self, on: dt.date) -> bool:
        return COVERS_FROM <= on <= dt.date.today()

    def point_value(self, symbol: str) -> float:
        """One quote unit. A price move of 1.0 on one coin is one USDT.

        True for every linear, stablecoin-quoted pair, which is the only kind
        this model prices -- `_linear` has already refused the others, where
        the answer would be 1/price and would change every tick.
        """
        self._linear(symbol)
        return 1.0

    def _linear(self, symbol: str) -> None:
        if is_inverse(symbol):
            raise MissingInput(
                "{} is a coin-margined (inverse) contract. Its position value "
                "is the size divided by the price, so a stop measured in price "
                "units is not the multiple of risk the rest of this sheet "
                "treats it as. This model prices linear, stablecoin-quoted "
                "contracts and declines rather than approximating yours"
                .format(symbol))

    # --- what was taken on faith ----------------------------------------

    def assumptions(self, trip: RoundTrip) -> tuple:
        if SPREAD_BPS not in trip.extras:
            return ()
        spread = float(trip.extras[SPREAD_BPS])
        if not spread:
            return ("The book was taken as locked -- no spread to cross at all "
                    "-- which was supplied, not measured, and is the assumption "
                    "that makes a record look best.",)
        if str(trip.extras.get(STYLE, AGGRESSIVE)).lower() != AGGRESSIVE:
            return ("Your orders were taken as resting, so no spread was "
                    "charged. That was supplied, not measured, and it is the "
                    "assumption that makes a record look best.",)
        return (("The spread was taken as {:g} basis point{} of the traded "
                 "value on each round trip. IT WAS NOT MEASURED: no export "
                 "shows the book you traded against, and this market has no "
                 "exchange minimum to fall back on -- the figure is the one "
                 "you supplied.").format(spread, "" if spread == 1 else "s"),)

    # --- the cost ---------------------------------------------------------

    def round_trip(self, trip: RoundTrip) -> Cost:
        self._linear(trip.symbol)
        for leg in (trip.entry, trip.exit):
            if not self.covers(leg.at.date()):
                raise OutOfRange(
                    "{} is outside the window this model was checked for "
                    "({} to today)".format(leg.at.date(), COVERS_FROM))

        parts = {"fees": 0.0, "rebates": 0.0, "spread": 0.0}
        if self.charges_funding:
            parts["funding"] = 0.0
        if trip.entry.size == 0 and trip.exit.size == 0:
            return Cost(0.0, self.currency, parts)

        # One figure out of the file, in two parts. A venue that pays its
        # makers hands back a NEGATIVE fee, and on the first real records
        # inspected several addresses were 95-100% maker -- paid to trade.
        # Splitting it keeps "a fee is never negative" true as a guard while
        # letting a rebate be what it is, under its own name, on the sheet.
        net = self._fees(trip)
        parts["fees"] = max(net, 0.0)
        parts["rebates"] = min(net, 0.0)
        parts["spread"] = self._spread(trip)
        if self.charges_funding:
            parts["funding"] = self._funding(trip)
        return Cost(sum(parts.values()), self.currency, parts)

    def _fees(self, trip: RoundTrip) -> float:
        """What the venue charged, out of the file. Never a rate of ours.

        `charged_commission` reads the figure a broker export carried for the
        whole round trip; `fees_paid` is the same number under the name the
        crypto exports use. Either will do and neither is invented.
        """
        from_file = charged_commission(trip.extras)
        if from_file:
            return from_file
        if FEES_PAID not in trip.extras:
            raise MissingInput(
                "no fee figure for {}. In this market the venue is the broker: "
                "the rate depends on which one, on the tier the account is in, "
                "and on whether the fee was paid in the venue's own token, so "
                "there is no published number that would be true of your "
                "fills. Your trade export carries the fee on every fill -- that "
                "column is the figure, for both legs together".format(trip.symbol))
        # NOT forced positive. `engine.record` takes the absolute value of a
        # commission column, because a broker writing costs as negatives is a
        # sign convention; here a negative really is money received, and the
        # two cannot be told apart from the column alone. So the crypto path
        # takes its figure through `fees_paid`, which is never absolute-valued,
        # and a file's `commission` column still goes the old way.
        return float(trip.extras[FEES_PAID])

    def _spread(self, trip: RoundTrip) -> float:
        if SPREAD_BPS not in trip.extras:
            raise MissingInput(
                "no spread for {}: this market has no exchange minimum to fall "
                "back on, and charging nothing is the assumption that makes a "
                "record look best. Pass spread_bps and the sheet will say the "
                "figure was supplied rather than measured".format(trip.symbol))
        spread = float(trip.extras[SPREAD_BPS])
        if spread < 0:
            raise ValueError("a negative spread is not a spread: {!r}".format(spread))
        if str(trip.extras.get(STYLE, AGGRESSIVE)).lower() != AGGRESSIVE:
            return 0.0
        # Half the spread on each leg, measured from the mid, so a round trip
        # that crosses both ways pays the whole of it once -- the same
        # arithmetic the equity and futures models use.
        return sum(leg.price * leg.size * spread / BPS / 2
                   for leg in (trip.entry, trip.exit))

    def _funding(self, trip: RoundTrip) -> float:
        raise NotImplementedError


class CryptoSpotCost(_CryptoCost):
    """Spot: a fee and a spread, and nothing for holding it."""

    market = "crypto_spot"


class CryptoPerpetualCost(_CryptoCost):
    """A perpetual: the fee, the spread, and the bill for holding it open."""

    market = "crypto_perpetual"
    charges_funding = True

    #: The funding this position paid comes out of the submitted file, so the
    #: reader has to carry the column through rather than drop it.
    carries = (FUNDING_PAID,)

    def _funding(self, trip: RoundTrip) -> float:
        """What this position actually paid in funding, out of the ledger.

        Signed: positive is funding the position PAID, negative is funding it
        received -- a short in a market where longs are paying really is paid
        to hold the position, and `engine.costs.Cost` allows a negative part
        for exactly that.

        It is required and it is not reconstructed. Rebuilding it would need
        the venue's settlement times, its rate at each of them, the mark price
        at each of them and the exact minute the position was open; three of
        those are not in any export we have seen, and the settlement
        convention itself differs between venues.
        """
        if FUNDING_PAID not in trip.extras:
            raise MissingInput(
                "no funding figure for {}. A perpetual charges the whole "
                "notional at every settlement for as long as the position is "
                "open, so unlike the fee it is not bounded by the trade -- a "
                "record priced without it is a record priced without the part "
                "that grows while you hold. It is not in the trade export: it "
                "is a separate record in the transaction ledger (on Binance, "
                "income type FUNDING_FEE), and what this model needs is the "
                "total for THIS position. An account-wide total cannot be "
                "attributed to one trade by us".format(trip.symbol))
        return float(trip.extras[FUNDING_PAID])


__all__ = ["CryptoSpotCost", "CryptoPerpetualCost", "COVERS_FROM", "BPS",
           "FEES_PAID", "FUNDING_PAID", "SPREAD_BPS", "STYLE", "AGGRESSIVE",
           "PASSIVE", "is_inverse", "INVERSE_MARKS", "COMMISSION_TOTAL"]
