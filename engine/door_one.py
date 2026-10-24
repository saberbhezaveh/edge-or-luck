"""Door one: six questions, an answer, and no file.

Somebody with an idea and no record yet cannot be inspected, and the useful
thing to tell them is not "come back later". It is **how long they would have
to trade before anybody could tell their idea from luck** -- which is a number,
and which they can have before spending three years finding out.

The arithmetic is the research's. `sidak_threshold` is the bar for the number
of versions they tried, and the trade count follows from it exactly as
`a1_sample` derives it from a real record: a result of size `mean` against a
per-trade spread of `spread` clears a bar of `b` once

    n >= (b * spread / mean) ** 2

What is new here, and is not a measurement, is the step before it: turning
"I win 55 out of 100, I make 2R when I win and lose 1R when I lose" into that
mean and spread. That is a two-outcome sketch of a book, not a book, and
`Answer.says` states so. The real number needs the file, which is door two.

The answer is a FLOOR, and deliberately so. It assumes every trade is
independent, and they are not -- trades in the same name and on the same day
move together, which is the whole reason this project clusters its errors. The
research measured symbol-only clustering understating the true error by a
third, so the honest reading of this number is "at least this many, probably
more".
"""
from dataclasses import dataclass
from math import ceil, sqrt
from typing import Optional

from analysis.robustness import sidak_threshold

#: What it is worth saying in years rather than in trades.
A_LOT_OF_YEARS = 1000


@dataclass(frozen=True)
class Answer:
    """What six questions buy. `trades_needed` is None when nothing buys it."""
    trades_needed: Optional[int]
    years_needed: Optional[float]
    mean_per_trade: float
    spread_per_trade: float
    bar: float
    says: str

    @property
    def settles(self) -> bool:
        return self.trades_needed is not None


def _sketch(win_rate: float, win: float, loss: float):
    """Mean and spread of a two-outcome book, per trade, in R."""
    wins = win_rate / 100.0
    mean = wins * win - (1 - wins) * loss
    squares = wins * win ** 2 + (1 - wins) * loss ** 2
    return mean, sqrt(max(squares - mean ** 2, 0.0))


def how_long(after_costs: bool, trades_a_year: float, win_rate: float,
             win: float, loss: float, variants_tried: int) -> Answer:
    """The six answers in, one answer out.

    `win` and `loss` are both positive numbers in R -- multiples of what the
    trade risked. A loss of 1R is written as 1, not -1, because that is how
    somebody says it out loud.
    """
    if not 0 <= win_rate <= 100:
        raise ValueError("a win rate is out of 100: {!r}".format(win_rate))
    if win < 0 or loss < 0:
        raise ValueError("win and loss are both sizes, so both are positive")
    if trades_a_year <= 0:
        raise ValueError("a book with no trades in it has nothing to settle")

    bar = sidak_threshold(max(int(variants_tried), 1))
    mean, spread = _sketch(win_rate, win, loss)

    if not after_costs:
        return Answer(None, None, mean, spread, bar, (
            "These numbers have not had costs taken out of them, so there is "
            "nothing here to measure yet. Costs are not a detail at this size: "
            "on a futures contract the spread alone is most of the cost of a "
            "round trip, and it is charged whether the trade wins or loses. "
            "Subtract what you actually pay -- commission, the spread you cross, "
            "and any exchange fee -- and ask again."))

    if mean <= 0:
        return Answer(None, None, mean, spread, bar, (
            "As described, the average trade loses {:.3f}R. No amount of "
            "further trading settles that: more trades make a losing average "
            "clearer, not better.").format(abs(mean)))

    if spread <= 0:
        return Answer(None, None, mean, spread, bar, (
            "As described, every trade wins the same amount and none loses. "
            "With one outcome there is nothing for a measurement to compare, "
            "so no number of trades settles it either way. If the losers do "
            "lose something, put in what they lose and ask again."))

    needed = int(ceil((bar * spread / mean) ** 2))
    years = needed / float(trades_a_year)
    says = ("About {:,} trades, before anybody could tell this from luck -- "
            "{} at {:,.0f} trades a year. That is a floor and not an estimate: "
            "it assumes your trades are independent of each other, and trades "
            "in the same name on the same day are not, which pushes the real "
            "number higher.").format(needed, _years(years), trades_a_year)
    if variants_tried > 1:
        says += (" The bar is {:.3f} rather than 1.96 because you tried {:,} "
                 "versions, and the best of several looks better than it is."
                 ).format(bar, int(variants_tried))
    return Answer(needed, years, mean, spread, bar, says)


def _years(years: float) -> str:
    if years >= A_LOT_OF_YEARS:
        return ("about {:,.0f} years, which is longer than anybody trades, so "
                "trading it is not the way to find out".format(years))
    if years >= 1.5:
        return "about {:,.1f} years".format(years)
    if years >= 1:
        return "about a year"
    months = max(int(round(years * 12)), 1)
    return "about {} month{}".format(months, "" if months == 1 else "s")


__all__ = ["how_long", "Answer"]
