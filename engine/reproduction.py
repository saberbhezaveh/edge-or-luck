"""The bridge that lets the product's engine be checked against the research.

Phase 8 measured seven forms and recorded their numbers in
`docs/candidate-1-intraday-momentum.md` and `docs/candidate-2-gap-fade.md`. The
engine in `engine/` is a rewrite of that measurement for a stranger's trade
file. A rewrite that cannot reproduce the thing it was rewritten from is not a
rewrite; it is a second opinion of unknown quality.

So this module turns a phase-8 panel row into what the engine eats -- a round
trip at prices -- and nothing else. It does no statistics. The comparison is
run by `analysis/reproduce_phase_8.py` and its output is committed.

TWO THINGS HAVE TO BE SAID PLAINLY, because both would otherwise look like the
engine disagreeing with the research.

  * THE RESEARCH'S HEADLINE WAS A CORRELATION. `|r|` and its two-way t come
    from a signal column paired with an outcome column. A submitted trade file
    has no signal column -- it has trades -- so the engine has no counterpart
    for that number and does not pretend to one. What both paths do share is
    the TRADED result: the sign rule's basis points, its clustered t, its
    mirror, and its cost. Those are what reproduce.

  * A MARKET-NEUTRAL FORM IS NOT A ROUND TRIP. Demeaning subtracts the day's
    cross-sectional mean from the outcome, and the result is not a price any
    exchange printed. The prices for those forms are reconstructed from the
    demeaned return, so the arithmetic reproduces while the trade is fictional.
    `reconstructed` says so on every row, and the product will never accept
    such a record from a customer, because a customer submits fills.
"""
import datetime as dt

from analysis.power import LAST_HALF_HOUR_STARTS, LAST_HOUR_STARTS
from core.config import CONFIG
from engine.costs import Cost, CostModel, OutOfRange, RoundTrip
from engine.record import LIVE, read

BASIS_POINTS = 10_000
LONG, SHORT = "LONG", "SHORT"


def _minutes(clock):
    hour, minute = (int(part) for part in clock.split(":"))
    return hour * 60 + minute


SESSION_OPENS = _minutes(CONFIG["session"]["rth_start"])
SESSION_CLOSES = _minutes(CONFIG["session"]["rth_end"])

# When each outcome column's trade starts and ends, taken from the same constants
# `analysis/power.session_rows` built the column with, so the two cannot drift.
HELD = {
    "last_half_hour": (LAST_HALF_HOUR_STARTS, SESSION_CLOSES),
    "last_hour": (LAST_HOUR_STARTS, SESSION_CLOSES),
    "session": (SESSION_OPENS, SESSION_CLOSES),
}


class MeasuredBpsCost(CostModel):
    """A flat round-trip cost in basis points of notional.

    This is how the research charged cost: one number per candidate, from
    `power.leg_cost_bps` on that candidate's own entry and exit buckets. It is
    NOT a market model and is not in `engine/markets/` -- a market model prices
    a fill from published rates, and this prices nothing. It exists so that the
    engine can charge the research's own figure while the comparison is run.

    Dated like any other model, and the dates are not decoration: the rate was
    measured on one window of one panel, so the window is passed in and a trade
    outside it is refused.
    """
    market = "reproduction"
    currency = "USD"

    def __init__(self, bps, covers_from, covers_to):
        if bps < 0:
            raise ValueError("a negative cost is not a cost: {!r}".format(bps))
        self.bps = float(bps)
        self.covers_from = covers_from
        self.covers_to = covers_to

    def covers(self, on: dt.date) -> bool:
        return self.covers_from <= on <= self.covers_to

    def point_value(self, symbol: str) -> float:
        """The research's panel was US equities, where one point is one dollar."""
        return 1.0

    def round_trip(self, trip: RoundTrip) -> Cost:
        for leg in (trip.entry, trip.exit):
            if not self.covers(leg.at.date()):
                raise OutOfRange(
                    "{} is outside the window this rate was measured on ({} to {})"
                    .format(leg.at.date(), self.covers_from, self.covers_to))
        notional = trip.entry.price * trip.entry.size
        total = notional * self.bps / BASIS_POINTS
        return Cost(total, self.currency, {"measured_round_trip": total})


def _at(day, minute):
    return dt.datetime.combine(day, dt.time(minute // 60, minute % 60))


def trade_rows(frame, signal, outcome, direction, size=1.0):
    """One round trip per panel row, in the shape `engine.record.read` reads.

    The entry price is the exit price divided by one plus the outcome return,
    which is the inverse of how `power.session_rows` built that column -- so for
    a real outcome it IS the price the panel measured from, and for a demeaned
    one it is a reconstruction. Rows the sign rule would drop are dropped here:
    a zero signal names no side, and a missing outcome has nothing to measure.
    """
    rows = frame[(frame[signal] != 0) & frame[signal].notna()
                 & frame[outcome].notna() & frame["close"].notna()]
    entry_minute, exit_minute = HELD[outcome] if outcome in HELD else (
        SESSION_OPENS, SESSION_CLOSES)
    out = []
    for record in rows.itertuples(index=False):
        signal_value = getattr(record, signal)
        moved = getattr(record, outcome)
        side = direction * (1 if signal_value > 0 else -1)
        exit_price = float(record.close)
        entry_price = exit_price / (1.0 + moved)
        out.append({
            "symbol": record.symbol,
            "entry_at": _at(record.date, entry_minute),
            "exit_at": _at(record.date, exit_minute),
            "direction": LONG if side > 0 else SHORT,
            "entry_price": entry_price,
            "exit_price": exit_price,
            "size": size,
            "stop_price": "",      # a horizon trade has no stop; the sheet says so
        })
    return out


def as_record(frame, signal, outcome, direction, variants_tried, size=1.0):
    """The same rows, read by the engine's own reader rather than handed to it."""
    return read(trade_rows(frame, signal, outcome, direction, size),
                provenance=LIVE, variants_tried=variants_tried)


__all__ = ["MeasuredBpsCost", "trade_rows", "as_record", "HELD",
           "SESSION_OPENS", "SESSION_CLOSES"]
