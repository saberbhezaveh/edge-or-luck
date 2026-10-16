"""US sports betting: the market where the cost is announced before the bet.

Every other market in this engine has a cost that has to be modelled. A stock's
spread is measured per name per minute; 78% of a futures round trip is a
one-tick spread that no statement shows. **Here the cost is printed in the
price before the bettor commits, and it can be computed to the cent.** That is
the one place this product gets an easier job, and the sheet says so.

HOW A BET BECOMES A TRADE. A bet is a position bought at 1.00 that settles at
the odds or at nothing:

    entry price  1.00          (a dollar per dollar staked)
    exit price   the decimal odds if it won, 0.00 if it lost
    size         the stake
    no stop      a bet has no stop; what is risked is the whole stake

Nothing is invented by that mapping -- `(exit - entry) x size` is the money the
bet made or lost, and basis points of the 1.00 notional are the return on
stake, which is the unit this market already thinks in. It also means R never
appears on a betting sheet, which is correct: R is a multiple of the distance to
a stop and there is no stop. `engine/checks` falls back to basis points on its
own and A1 says it did.

WHAT THE COST IS. The sportsbook's margin is the gap between the price offered
and a fair price. Getting the fair price out needs BOTH sides of the market, so
`extras["other_side"]` is required and its absence raises -- the same rule every
other model in this engine follows. From the two prices:

    q_taken, q_other     the implied probabilities, which sum to more than one
    p_fair               the taken side, with the margin removed
    cost = stake x (1 - decimal_taken x p_fair)

At the standard -110 against -110, that is 4.55% of the stake, which is the
figure this industry calls the vig. The arithmetic is exact; the only judgement
in it is HOW the margin is removed, and that judgement is pre-registered in
`docs/preregistration-devig.md` and declared on the sheet.

THE WINDOW STARTS 14 MAY 2018, the day the Supreme Court struck down PASPA in
Murphy v. NCAA and a legal US sportsbook became possible. Before that there is
no US record for this model to be right about.
"""
import datetime as dt

from engine.costs import Cost, CostModel, MissingInput, OutOfRange, RoundTrip

COVERS_FROM = dt.date(2018, 5, 14)      # Murphy v. NCAA

SMALLEST_AMERICAN = 100                 # definitional: there is no +50 or -50
TWO_SIDED = 2

# How the margin is removed. Both are standard and both are trivial; they
# disagree most on longshots, which is exactly where it matters. The choice is
# PROPORTIONAL and it is pre-registered; ADDITIVE exists to be disagreed with,
# the way LIFO exists beside FIFO in engine/pairing.py.
PROPORTIONAL, ADDITIVE = "proportional", "additive"
METHODS = (PROPORTIONAL, ADDITIVE)

# How far the prices in the file may differ from the odds supplied beside them
# before we call it a contradiction rather than rounding.
PRICE_TOLERANCE = 1e-3


def decimal_of(american) -> float:
    """What one dollar staked returns in total, the stake included.

    -110 returns 1.909, +150 returns 2.50. American odds are never between
    -100 and +100, so anything in that gap is a data error rather than a price.
    """
    odds = float(american)
    if abs(odds) < SMALLEST_AMERICAN:
        raise ValueError(
            "{!r} is not American odds: they are +100 or more, or -100 or less"
            .format(american))
    if odds > 0:
        return 1.0 + odds / SMALLEST_AMERICAN
    return 1.0 + SMALLEST_AMERICAN / -odds


def implied(american) -> float:
    """The probability the price is quoting, margin included."""
    return 1.0 / decimal_of(american)


def fair_probability(taken, other, method=PROPORTIONAL) -> float:
    """The taken side's probability with the book's margin taken out.

    Two methods, both standard:

      proportional  p = q / (q_taken + q_other) -- every side loses the same
                    SHARE of its probability. The transparent one, and the
                    choice on record.
      additive      p = q - (total - 1) / 2 -- every side loses the same NUMBER
                    of probability points, which moves more of the margin onto
                    the longshot and can push a long price below zero. When it
                    does, that is refused rather than clamped.

    When the two prices carry no margin at all -- they sum to one or less, which
    happens across two books and is what an arbitrage is -- nothing is removed
    and the price is treated as already fair. Inventing a margin there would be
    charging a cost that was never paid.
    """
    if method not in METHODS:
        raise ValueError("the de-vig method is {!r}, expected one of {}"
                         .format(method, METHODS))
    here, there = implied(taken), implied(other)
    total = here + there
    if total <= 1.0:
        return here
    if method == PROPORTIONAL:
        return here / total
    fair = here - (total - 1.0) / TWO_SIDED
    if fair <= 0:
        raise ValueError(
            "the additive method puts this price at {:.4f}, which is not a "
            "probability. The margin on these two prices is too large for it"
            .format(fair))
    return fair


class BettingCost(CostModel):
    """The sportsbook's margin on one bet, from the two prices it offered."""

    market = "us_sports_betting"
    currency = "USD"

    def __init__(self, method=PROPORTIONAL):
        if method not in METHODS:
            raise ValueError("the de-vig method is {!r}, expected one of {}"
                             .format(method, METHODS))
        self.method = method

    def covers(self, on: dt.date) -> bool:
        return COVERS_FROM <= on <= dt.date.today()

    def point_value(self, symbol: str) -> float:
        """A bet is bought at 1.00 a dollar, so a point IS a dollar."""
        return 1.0

    def assumptions(self, trip: RoundTrip) -> tuple:
        """Which way the margin was removed -- a choice, and it is declared.

        Not a small one: the two standard methods disagree most on long prices,
        so a record built on underdogs is scored differently by each. The sheet
        names the method and the sensitivity reading runs the other one.
        """
        if "odds" not in trip.extras or "other_side" not in trip.extras:
            return ()
        try:
            here = implied(trip.extras["odds"])
            there = implied(trip.extras["other_side"])
        except (TypeError, ValueError):
            return ()
        if here + there <= 1.0:
            return ("The two prices on this market carried no margin between "
                    "them, so nothing was taken out of them. That happens when "
                    "the two sides come from different sportsbooks.",)
        return (("The sportsbook's cut was worked out by the {} method, from both "
                 "sides of the price. The cut itself is exact -- it was printed "
                 "before you bet -- but splitting it between the two sides is a "
                 "choice of ours, and the two standard ways of doing it disagree "
                 "most on long prices.").format(self.method),)

    def round_trip(self, trip: RoundTrip) -> Cost:
        for leg in (trip.entry, trip.exit):
            if not self.covers(leg.at.date()):
                raise OutOfRange(
                    "{} is outside the window this model covers (from {}, when a "
                    "legal US sportsbook first became possible)"
                    .format(leg.at.date(), COVERS_FROM))

        if trip.entry.size == 0 and trip.exit.size == 0:
            return Cost(0.0, self.currency, {"vig": 0.0})

        for needed in ("odds", "other_side"):
            if needed not in trip.extras:
                raise MissingInput(
                    "no {} for this bet. The cut is the gap between the price you "
                    "took and a fair one, and a fair price cannot be worked out "
                    "from one side of a market".format(needed.replace("_", " ")))

        taken = decimal_of(trip.extras["odds"])
        # The file says what the bet paid and what price it was struck at. They
        # have to agree: a winning bet whose payout does not match its odds is a
        # contradiction in the submitter's own file, and guessing which half is
        # right is not ours to do.
        if trip.exit.price > 0:
            paid = trip.exit.price / trip.entry.price
            if abs(paid - taken) > PRICE_TOLERANCE * max(1.0, taken):
                raise ValueError(
                    "this bet paid {:.4f} times the stake but the odds given "
                    "({}) pay {:.4f}. The file disagrees with itself"
                    .format(paid, trip.extras["odds"], taken))

        fair = fair_probability(trip.extras["odds"], trip.extras["other_side"],
                                self.method)
        share = 1.0 - taken * fair
        if share < 0:
            share = 0.0          # a price better than fair: the cut is not ours to find
        cost = trip.entry.price * trip.entry.size * share
        return Cost(cost, self.currency, {"vig": cost})


def trade_row(symbol, placed_at, settled_at, stake, odds, won, other_side):
    """One bet in the shape `engine.record.read` reads.

    `won` is the only outcome this takes: a push or a void is not a bet that
    happened and is left out before it gets here, by whatever read the file.
    """
    return {
        "symbol": symbol,
        "entry_at": placed_at,
        "exit_at": settled_at,
        "direction": "long",            # you back a side; you do not sell it
        "entry_price": 1.0,
        "exit_price": decimal_of(odds) if won else 0.0,
        "size": stake,
        "stop_price": "",               # a bet has no stop: the stake is the risk
        "odds": odds,
        "other_side": other_side,
    }


BET_EXTRAS = ("odds", "other_side")


def other_method(method) -> str:
    """The method the sensitivity reading uses: the one that was not chosen."""
    return ADDITIVE if method == PROPORTIONAL else PROPORTIONAL


__all__ = ["BettingCost", "COVERS_FROM", "PROPORTIONAL", "ADDITIVE", "METHODS",
           "PRICE_TOLERANCE", "BET_EXTRAS", "decimal_of", "implied",
           "fair_probability", "trade_row", "other_method"]
