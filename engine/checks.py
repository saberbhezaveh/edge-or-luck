"""The nine lines below gate 1, each one a call into the measured machinery.

NOTHING HERE DOES NEW ARITHMETIC. Every number comes from the modules the
research was measured with -- `sweep_report.cluster_test` for the two-way
standard error, `sweep_report.mirror` for the two sides, `robustness` for the
bar and the luck floor, `stopping.needed_net_bps` for what beats doing
nothing. This module turns a submitted record into the frame those functions
expect, calls them, and dresses each answer as a Finding.

That restraint is the whole point. The next task reproduces the research's own
results through this path; if the checks reimplemented the statistics, the
comparison would prove only that two pieces of code agree with each other.

ONE THING IS DELIBERATELY DIFFERENT FROM THE RESEARCH. The bar is computed
from THE SUBMITTER'S OWN variant count, never from this project's ledger of
353 trials. That ledger is ours: it is the price of our looking, and charging
a stranger for it would be a statistical error as well as an unfairness. The
Sidak floor is for one researcher who looked a hundred times, not for a
hundred strangers who each looked once.
"""
from dataclasses import replace
from typing import Mapping, Optional

from math import ceil, isnan

from analysis.clustering import (FEWEST_FOR_A_SHAPE, SIDES, cluster_stats,
                                 reads_as_beta)
from analysis.robustness import expected_best_t, required_effect, sidak_threshold
from analysis.stopping import needed_net_bps
from engine.table import NAN, Table, missing
from engine.costs import (COMMISSION_TOTAL, MissingInput, OutOfRange, RoundTrip,
                          in_bps, in_r)
from engine.costs import BUY, SELL, Leg
from engine.record import (ABSENT, BACKTEST, LONG, NOT_A_RECORD, Problem,
                           Record, Unusable)
from engine.gates import g1_provenance, voided
from engine.sessions import (BOUNDARIES, CHOSEN, NAMED, SAYS, SENSITIVE_SAYS,
                             session_of)
from engine.sheet import FAIL, NOT_RUN, NOTE, PASS, Finding, Sheet

BASIS_POINTS = 10_000


def _trades(count: int) -> str:
    return "1 trade" if count == 1 else "{:,} trades".format(count)


# The two-way clustered standard error can come out undefined. It is estimated
# as the symbol variance plus the day variance minus their intersection, and on
# a record where each name appears on its own day that difference is negative,
# so its square root does not exist. That is not a shortage of data and must not
# be reported as one -- and the one-way figure is NOT substituted for it: the
# research measured the symbol-only error understating the two-way one by a
# third, which is how three of four findings were manufactured.
UNDEFINED_ERROR = (
    "The error that lets trades in the same name and on the same day move "
    "together came out undefined on this record. That happens when each name "
    "appears at most once on a day: the two groupings then say the same thing, "
    "and the subtraction the estimate is made of leaves nothing behind. We "
    "will not put the single-grouping figure in its place: it is the one that "
    "understates, and this check exists because of what that understating did "
    "to four results in the research this engine came from."
)


def measure(frame: Table, value: str, by: str = "symbol", and_by: str = "date"):
    """The research's clustered test, read off the sheet's own table.

    The arithmetic is `analysis.clustering.cluster_stats` -- the same function
    `sweep_report.cluster_test` calls with a DataFrame. This is an adapter, not
    a second implementation, and principle two still holds: no arithmetic is
    written here.
    """
    kept = [row for row in frame if not missing(row.get(value))]
    if not kept:
        return None
    return cluster_stats(
        [row[value] for row in kept],
        [row.get(by) for row in kept] if by in frame else None,
        [row.get(and_by) for row in kept] if and_by in frame else None,
    )


def both_sides(frame: Table, value: str):
    """`sweep_report.mirror`, on the sheet's table: the same claim read on each
    half of the book, because the first thing that looks like an edge is market
    direction wearing a label.

    Row-splitting, not arithmetic -- the rule that reads the pair is still the
    research's `reads_as_beta`, and `analysis/reproduce_phase_8.py` compares the
    two sides this produces against the research's published LONG and SHORT
    means, which is what says the split agrees with the one it came from.
    """
    out = {}
    for side in SIDES:
        rows = frame.where("direction", side)
        out[side] = measure(rows, value) if len(rows) >= FEWEST_FOR_A_SHAPE else None
    return out


def _unreadable(code, test):
    """Which NOT_RUN this is -- no data, or an error that does not exist."""
    if test is None:
        return Finding(code, NOT_RUN, "There were no priced trades to measure.")
    return Finding(code, NOT_RUN, UNDEFINED_ERROR,
                   {"trades": float(test["n"]),
                    "one_grouping_error": test.get("se_by", NAN)})


def to_frame(record: Record, model, extras_for=None,
             boundary: int = CHOSEN) -> Table:
    """The submitted trades, priced, in the shape the measured functions expect.

    `extras_for(trade)` supplies what the market's cost model needs and the
    file does not carry -- the quoted spread, the funding payments. When it
    cannot, the cost model raises and the row is marked rather than guessed.
    """
    rows = []
    unknown = {}
    for number, trade in enumerate(record.trades, start=1):
        try:
            point = model.point_value(trade.symbol)
        except MissingInput as why:
            # No point value means no gross either: the move is in points and
            # the result is in money. Nothing about this trade can be measured,
            # so the whole record is refused rather than measured without it --
            # a result over the trades we happened to understand is a result
            # over a subset the submitter did not choose.
            unknown.setdefault(trade.symbol, (number, str(why)))
            continue
        entry_side = BUY if trade.direction == LONG else SELL
        exit_side = SELL if trade.direction == LONG else BUY
        # What the file said the broker charged goes to the model as well as
        # what the caller supplies. `setdefault`, so a caller who passes the
        # figure explicitly is not overridden by the column.
        # The file's own facts go in first and the caller's fill the gaps, so a
        # column out of the submitter's export always beats a value we supplied.
        extras = dict(trade.extras)
        if trade.commission is not None:
            extras.setdefault(COMMISSION_TOTAL, trade.commission)
        for name, value in (extras_for(trade) if extras_for else {}).items():
            extras.setdefault(name, value)
        trip = RoundTrip(
            symbol=trade.symbol,
            entry=Leg(trade.entry_price, trade.size, entry_side, trade.entry_at),
            exit=Leg(trade.exit_price, trade.size, exit_side, trade.exit_at),
            extras=extras,
        )
        moved = (trade.exit_price - trade.entry_price)
        if trade.direction != LONG:
            moved = -moved
        # Money, not points. For a share the point value is one and this line
        # reads as it always did; for one ES contract with a 5-point stop it is
        # the difference between 0.064R and 3.20R.
        gross = moved * trade.size * point
        try:
            cost = model.round_trip(trip).total
            priced = True
        except (MissingInput, OutOfRange):
            # Two different ignorances, one answer. Either the model was not
            # given something it needs -- a commission it refuses to invent --
            # or the trade is outside the window its rates were checked for.
            # In both the gross is known and the cost is not, which is exactly
            # what `priced` is for, and C1 reports how many.
            cost, priced = NAN, False
        taken_on_faith = model.assumptions(trip) if priced else ()
        rows.append({
            "symbol": trade.symbol,
            "date": session_of(trade.entry_at, boundary),
            "direction": "LONG" if trade.direction == LONG else "SHORT",
            "gross": gross,
            "cost": cost,
            "net": gross - cost,
            "priced": priced,
            # Basis points of notional, and the point value cancels: it is in
            # the money on top and in the notional underneath.
            "gross_bps": in_bps(gross, trade.entry_price, trade.size * point),
            "net_bps": (in_bps(gross - cost, trade.entry_price, trade.size * point)
                        if priced else NAN),
            "net_r": (in_r(gross - cost, trade.stop_distance, trade.size, point)
                      if priced and trade.stop_distance else NAN),
            "stop_distance": trade.stop_distance,
            "entry_price": trade.entry_price,
            "point_value": point,
            "commission_in_file": trade.commission is not None,
            "assumed": " ".join(taken_on_faith),
            "stop_bps": (abs(trade.stop_distance) / trade.entry_price * BASIS_POINTS
                         if trade.stop_distance else NAN),
        })
    if unknown:
        raise Unusable([Problem(row, says) for _, (row, says) in sorted(unknown.items())])
    return Table(rows)


# --- the value the tests are run on --------------------------------------

NOTIONAL = "net_bps"   # the unit C3 is always asked in


def _value_column(record: Record) -> str:
    """R where there were stops, basis points where there were not.

    The research measured in R because cost is charged per share while the
    result is against the stop; mixing them divides the cost by notional and
    makes it ten times too small. Without stops that conversion is impossible,
    so the sheet falls back to basis points and A1 says it did.
    """
    return NOTIONAL if record.stops == ABSENT else "net_r"


# --- the gates below G1 ----------------------------------------------------

def _versions(count) -> str:
    """"1 version" and "200 versions".

    Three sentences on the sheet counted versions and all three said "1
    versions tried". A plural bug is not a rounding error: it tells the reader
    that nobody read the sentence they are being judged by.
    """
    count = int(count)
    return "{:,} version{}".format(count, "" if count == 1 else "s")


def g2_luck_floor(frame, record: Record, value: str) -> Finding:
    """Below the score the luckiest of k empty searches reaches, there is
    nothing to discuss -- not weak evidence, no evidence."""
    test = measure(frame, value)
    if test is None or isnan(test["cluster_t"]):
        return _unreadable("G2", test)
    luck = expected_best_t(record.variants_tried)
    got = abs(test["cluster_t"])
    says = ("With {} tried, the best of them reaches {:.2f} by chance alone. "
            "This record reaches {:.2f}.").format(
                _versions(record.variants_tried), luck, got)
    return Finding("G2", PASS if got >= luck else FAIL, says,
                   {"clustered_t": test["cluster_t"], "luck_floor": luck})


def g3_mirror(frame, value: str) -> Finding:
    """The same claim read on each half of the book.

    A real effect improves LONG and SHORT alike; market direction wearing a
    label improves one side and damages the other. In the research this killed
    four separate findings, which is why it is a gate and not a note.
    """
    sides = both_sides(frame, value)
    beta = reads_as_beta(sides)
    if beta is None:
        return Finding("G3", NOT_RUN,
                       "One half of the book has fewer than {} trades, so the mirror "
                       "could not be held up.".format(FEWEST_FOR_A_SHAPE))
    left, right = sides["LONG"]["mean"], sides["SHORT"]["mean"]
    both = {"long": left, "short": right}
    if beta:
        return Finding("G3", FAIL,
                       ("The two halves disagree in sign -- long {:+.4f} against short "
                        "{:+.4f} -- which is what market direction looks like.")
                       .format(left, right), both)
    return Finding("G3", PASS,
                   ("Both halves point the same way -- long {:+.4f} and short {:+.4f} -- "
                    "so the result is not one side carried by the market.")
                   .format(left, right), both)


# --- the five checks -------------------------------------------------------

def c1_costs(frame, model) -> Finding:
    """What was charged, and -- since it changes how much to trust the figure --
    whether the broker's own commission came out of the file or a rate did."""
    unpriced = int((~frame["priced"]).sum())
    if unpriced:
        return Finding("C1", NOT_RUN,
                       "{} of {} trades could not be priced, because the cost model was "
                       "missing an input it will not invent.".format(unpriced, len(frame)))
    charged = float(frame["cost"].sum())
    gross = float(frame["gross"].sum())
    share = (charged / gross * 100) if gross > 0 else float("nan")
    says = ("Cost was charged {}: {:.2f} in total."
            .format(getattr(model, "charged_how",
                            "per unit, not as a share of notional"), charged))
    # Every assumption the model made, once each, in the order they appeared.
    # This is not decoration and it is not optional: a cost that was assumed and
    # a cost that was measured are different kinds of number, and the person
    # reading the sheet is the one entitled to know which they were given.
    said = []
    for line in frame["assumed"]:
        if line and line not in said:
            said.append(line)
    for line in said:
        says += " " + line
    from_file = bool(frame["commission_in_file"].all()) if len(frame) else False
    own = str(getattr(model, "about_the_commission", "") or "")
    if from_file and own:
        # The market wrote this line itself, because neither of the two below
        # was true of it. See `CostModel.about_the_commission`.
        says += " " + own
    elif from_file and getattr(model, "adds_its_own_fees", True):
        says += (" The commission is your broker's own figure, out of your file. "
                 "Exchange and regulatory fees were added on top of it, so if your "
                 "broker's figure already included them they are counted twice -- "
                 "which overstates the cost and never understates it.")
    elif from_file:
        says += (" The fee is your venue's own figure, out of your file, and "
                 "nothing of ours was added on top of it.")
    return Finding("C1", PASS, says,
                   {"cost_total": charged, "gross_total": gross, "cost_share_pct": share,
                    "commission_from_file": 1.0 if from_file else 0.0,
                    "assumptions": float(len(said))})


def c2_survives_cost(frame, value: str) -> Finding:
    if not frame["priced"].all():
        return Finding("C2", NOT_RUN, "Not every trade could be priced, so there is no net to read.")
    net = float(frame[value].mean())
    gross_mean = float(frame["gross_bps"].mean())
    eaten = ((gross_mean - float(frame["net_bps"].mean())) / gross_mean * 100
             if gross_mean > 0 else float("nan"))
    says = "After cost the average trade is {:+.4f}.".format(net)
    if not isnan(eaten):
        says = says[:-1] + ", and cost took {:.0f}% of the gross.".format(eaten)
    return Finding("C2", PASS if net > 0 else FAIL, says,
                   {"net_mean": net, "cost_share_of_gross_pct": eaten})


def c3_beats_doing_nothing(frame, record: Record, value: str) -> Finding:
    """The economic bar, which is a different question from the statistical one:
    an effect can be real, significant, and still worth less than the index.

    The caps inside the bar -- position size, trades per day, the benchmark --
    are this project's own risk policy and not the submitter's, so the line
    says under whose caps it was measured.

    **This line is in basis points of notional whatever unit the rest of the
    sheet is in, and `value` is deliberately not used.** Until 1 November 2026
    it refused to run without stops, on the grounds that the bar was expressed
    in R. It was not: the bar is derived entirely in bps and the division by the
    average stop width was a unit conversion for a research figure. Worse, in R
    it is not the same quantity -- dividing each trade by its own stop weights
    tight-stopped trades up, which means something for the statistical lines and
    nothing for "did this beat holding the market", a question about money
    against capital. And the old comparison put a net measurement against a bar
    that already carried the cost, charging it twice. All three are set out in
    docs/economic-bar-without-r.md, which was written before this code.
    """
    if not frame["priced"].all():
        return Finding("C3", NOT_RUN, "Not every trade could be priced.")
    test = measure(frame, NOTIONAL)
    if test is None:
        return Finding("C3", NOT_RUN, "There were no priced trades to read.")
    days = int(frame["date"].nunique())
    needed = needed_net_bps(test["n"], days)
    got = float(test["mean"])
    if isnan(needed):
        return Finding("C3", NOT_RUN, "This record does not trade often enough to "
                                      "compare against holding the market.")
    # Both sides are NET of cost: the bar is what a trade has to keep, and the
    # measurement is what it kept. Neither carries a cost term.
    says = ("To earn the benchmark under our own position caps, trading as often as this "
            "record trades, every trade would have to keep {:.1f} basis points of the "
            "money it put on the table. This one keeps {:+.1f}.").format(needed, got)
    return Finding("C3", PASS if got >= needed else FAIL, says,
                   {"economic_bar": needed, "measured": got, "under_our_caps": 1.0})


def c4_clustering(frame, record: Record, value: str) -> Finding:
    """Trades in one name, and trades on one day, move together. Counting them
    as independent is how a result gets manufactured."""
    test = measure(frame, value)
    if test is None or isnan(test["cluster_t"]):
        return _unreadable("C4", test)
    bar = sidak_threshold(record.variants_tried)
    naive, clustered = abs(test["naive_t"]), abs(test["cluster_t"])
    says = ("Counted as independent, this record scores {:.2f}. Once trades in the same "
            "name and on the same day are allowed to move together it scores {:.2f}, "
            "against a bar of {:.2f} for {} tried."
            ).format(naive, clustered, bar, _versions(record.variants_tried))
    return Finding("C4", PASS if clustered >= bar else FAIL, says,
                   {"naive_t": test["naive_t"], "clustered_t": test["cluster_t"], "bar": bar})


def c5_one_name(frame, value: str) -> Finding:
    """One lucky symbol carrying the result is not a strategy."""
    rows = [row for row in frame if not missing(row.get(value))]
    values = [row[value] for row in rows]
    total = float(sum(values))
    names = {row.get("symbol") for row in rows if not missing(row.get("symbol"))}
    if not values or total == 0 or len(names) < 2:
        return Finding("C5", NOT_RUN, "There is not more than one symbol with a readable "
                                      "result here, so there is nothing to spread it "
                                      "across.")
    by_symbol = {}
    for row in rows:
        name = row.get("symbol")
        if not missing(name):
            by_symbol[name] = by_symbol.get(name, 0.0) + row[value]
    # The largest absolute contribution, ties going to the first name in order,
    # which is what idxmax over a sorted group index did.
    top = max(sorted(by_symbol), key=lambda name: abs(by_symbol[name]))
    share = float(by_symbol[top] / total * 100)
    on_top = [row for row in rows if row.get("symbol") == top]
    trades_share = float(len(on_top) / len(rows) * 100)
    others = [row[value] for row in rows if row.get("symbol") != top]
    without = float(sum(others) / len(others)) if others else NAN
    says = ("{} supplied {:.0f}% of the result from {:.0f}% of the trades. Without it "
            "the average trade is {:+.4f}.").format(top, share, trades_share, without)
    carried = share > 50 and trades_share < 50
    return Finding("C5", FAIL if carried else PASS, says,
                   {"top_symbol_share_pct": share, "top_symbol_trades_pct": trades_share,
                    "mean_without_it": without})


# --- the two advisories ----------------------------------------------------

def a1_sample(frame, record: Record, value: str) -> Finding:
    """How many trades it would take to settle an effect of this size.

    A shortage of data is a property of the sample, never evidence about the
    edge, so this is an advisory and not a failure -- unless there is so little
    that the bar was never reachable, which the sheet says plainly.
    """
    test = measure(frame, value)
    if test is None or isnan(test["cluster_t"]) or not test["se"] > 0:
        return _unreadable("A1", test)
    needed_effect = required_effect(test["se"], record.variants_tried)
    measured = abs(float(test["mean"]))
    if measured <= 0:
        return Finding("A1", NOTE, "The average trade is not positive, so no amount of "
                                   "further trading settles this one.")
    have = int(test["n"])
    needed = int(ceil(have * (needed_effect / measured) ** 2))
    says = ("To settle a result of this size, about {} {} needed. This record has {:,}."
            ).format(_trades(needed), "is" if needed == 1 else "are", have)
    if value == "net_bps":
        says += " The file carried no stops, so this was measured in basis points of " \
                "notional and not in R."
    outcome = FAIL if needed > have * 4 else NOTE
    if outcome == FAIL:
        says += (" With this many, nobody can tell skill from luck -- not us, and not "
                 "the submitter.")
    return Finding("A1", outcome, says, {"trades_needed": needed, "trades_have": have})


def a2_self_reported(record: Record) -> Finding:
    higher = sidak_threshold(record.variants_tried * 5)
    return Finding("A2", NOTE,
                   "The bar above was set by the version count on the record: {}. "
                   "We cannot check that number from the file. Had it been {}, the "
                   "bar would be {:.2f}.".format(_versions(record.variants_tried),
                                                 record.variants_tried * 5, higher),
                   {"claimed": record.variants_tried, "bar_at_five_times": higher})


# --- the whole sheet -------------------------------------------------------

def inspect(record: Record, model, extras_for=None,
            boundary: int = CHOSEN) -> Sheet:
    """Every line, in order, for one submitted record.

    A backtest -- or the invented example this page offers somebody who has no
    record of their own -- never reaches the measurements: G1 stops the sheet,
    because a figure printed beside the word "void" gets quoted without the
    word.

    `measured_t` and `bar` are both put on the sheet in the same unit -- a
    clustered t against the Sidak floor for the submitter's own variant count
    -- so that `share_of_bar` divides like with like. The economic bar is in R
    and stays inside C3 where its unit is stated.
    """
    if record.provenance in NOT_A_RECORD:
        return voided(record, model.market)

    frame = to_frame(record, model, extras_for, boundary)
    value = _value_column(record)

    g1 = g1_provenance(record)
    a1 = a1_sample(frame, record, value)
    findings = [
        g1,
        g2_luck_floor(frame, record, value),
        g3_mirror(frame, value),
        c1_costs(frame, model),
        c2_survives_cost(frame, value),
        c3_beats_doing_nothing(frame, record, value),
        c4_clustering(frame, record, value),
        c5_one_name(frame, value),
        a1,
        a2_self_reported(record),
    ]

    test = measure(frame, value)
    measured_t = (abs(float(test["cluster_t"]))
                  if test is not None and not isnan(test["cluster_t"]) else None)
    wanted = a1.measured.get("trades_needed")
    return Sheet(
        market=model.market,
        symbol_count=int(frame["symbol"].nunique()) if len(frame) else 0,
        trade_count=len(record.trades),
        first_trade=min(t.entry_at for t in record.trades).date() if record.trades else None,
        last_trade=max(t.exit_at for t in record.trades).date() if record.trades else None,
        variants_tried=record.variants_tried,
        provenance=record.provenance,
        findings=findings,
        measured_t=measured_t,
        bar=sidak_threshold(record.variants_tried),
        trades_needed=int(wanted) if wanted else None,
        notes=tuple(str(note) for note in record.notes),
    )


def inspected_every_boundary(record: Record, model, extras_for=None):
    """The sheet, and the two sheets that exist in order to disagree with it.

    `docs/preregistration-day-boundary.md` in code. For a market with no
    session of its own, the day used to group the clustered error is a choice
    of ours; the sheet is issued under the chosen boundary, the same record is
    measured under the other two, and if the verdict is not the same under all
    three the record is `session boundary`-sensitive and gets no grade.

    Returns the sheet and a mapping of every boundary to its own, because the
    interesting thing is usually not the flag but how far the record moved.
    """
    made = {hour: inspect(record, model, extras_for, hour) for hour in BOUNDARIES}
    sheet = made[CHOSEN]
    if sheet.provenance in NOT_A_RECORD:
        return sheet, made
    agreed = len({one.verdict for one in made.values()}) == 1
    sheet = replace(sheet,
                    notes=tuple(sheet.notes) + (SAYS if agreed else SENSITIVE_SAYS,))
    if not agreed:
        sheet = replace(sheet, sensitive=sheet.sensitive + (NAMED,))
    return sheet, made


def inspected_two_ways(record: Record, model, extras_for, otherwise, named: str):
    """The sheet, and the sheet under a different assumption of ours.

    `otherwise` is the same kind of callable as `extras_for`, with one of the
    model's inputs changed -- twice the spread, say. If the verdict is not the
    same under both, the record is reported sensitive to `named` and the sheet
    is not gradeable: a verdict that moves when we change our own assumption is
    our artefact, not a property of the record.

    The second sheet is returned as well, because the interesting number is
    usually not the flag but how far the record moved.
    """
    first = inspect(record, model, extras_for)
    other = inspect(record, model, otherwise)
    if first.verdict != other.verdict:
        first = replace(first, sensitive=first.sensitive + (named,))
    return first, other


def how_far_it_moved(first: Sheet, other: Sheet) -> Mapping[str, Optional[float]]:
    """What the second reading did to the only number on the sheet."""
    return {
        "share_of_bar": first.share_of_bar,
        "share_of_bar_otherwise": other.share_of_bar,
        "verdict_changed": 1.0 if first.verdict != other.verdict else 0.0,
    }


__all__ = [
    "to_frame", "measure", "both_sides", "inspect", "inspected_two_ways",
    "inspected_every_boundary", "how_far_it_moved",
    "g2_luck_floor", "g3_mirror",
    "c1_costs", "c2_survives_cost", "c3_beats_doing_nothing", "c4_clustering", "c5_one_name",
    "a1_sample", "a2_self_reported",
]
