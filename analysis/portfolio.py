"""What the ACCOUNT would have done, which is not what the average share did.

    python analysis/portfolio.py

Every number in phase 7 so far has been per share, or in R. Neither says what
an account would have experienced, because an account cannot take every signal:
the Risk Engine refuses most of them. 17,734 filled trades arrived at 16 a day
across 31 names, and the caps -- 0.5% of equity risked per trade, 10% in any
one position, 50% invested, 25% in a sector, one position per name, a daily
loss limit, an overtrading cooldown -- decide which of those an account could
actually have held, and at what size.

So this is not a prettier presentation of the same result. It is the first
measurement of a different thing: **how much of this strategy is even
reachable**, and what the equity curve looks like for the part that is.

The gate is not reimplemented here. `analysis/risk_engine.py::evaluate_trade`
is called with a simulated account and simulated positions, which is exactly
the live code path with its inputs supplied rather than fetched -- the same
property phase 7's one-code-path task will ask for. Where an input cannot be
reconstructed from what is on disk, the rule that needs it is NOT applied, and
every such rule is named in the output rather than quietly skipped.

Nothing here can manufacture an edge. The underlying trades are the same ones,
costed the same way; the portfolio layer can only subtract.
"""
import argparse
import heapq
import logging
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.costs import measured_table                          # noqa: E402
from analysis.reprice import markets, priced                       # noqa: E402
from analysis.risk_engine import evaluate_trade                    # noqa: E402
from analysis.sweep_report import load                             # noqa: E402
from core.config import CONFIG                                     # noqa: E402
from risk import kill_switch                                       # noqa: E402
from data.multi_timeframe import EASTERN as EXCHANGE               # noqa: E402
from risk.session_rules import session_window                      # noqa: E402

log = logging.getLogger("analysis.portfolio")

PORTFOLIO = CONFIG["backtest"]["portfolio"]
PERCENT = 100

# The order two events stamped at the SAME moment are applied in. A fill must
# come before a close, and not because it reads better: `analysis/fills.py`
# allows a bar to both fill a trade and stop it, so the two events share a
# timestamp, and closing first found no position to close and then opened one
# that never shut. Seventeen positions were left open for years that way, and
# the equity curve carried their mark instead of their result -- it read
# -27.9% against a realised -0.3%. Nothing in the output said so; the books not
# balancing is what said so, which is why `simulate` now checks that they do.
FILL, CLOSE, EXPIRE = 0, 1, 1
PENNY = 0.01          # the tolerance the books have to balance within, per trade

# Rules the gate applies only when it is given the input they need. Anything in
# the second list was NOT applied, and saying so is the point: a portfolio
# simulation that silently skips half the gate overstates what the gate allows.
# Assumed rather than checked, and the direction of the error is stated. Only
# the broker knows whether a name can be borrowed today, and the gate refuses a
# short it cannot ask about -- correct live, and wrong here: left alone it threw
# out EVERY short, 31% of the trades, and silently turned this into a long-only
# result. All 31 names are mega-caps and sector ETFs where borrow is routine, so
# the assumption is right far more often than not; where it is wrong the real
# account would have refused the trade, which makes this the OPTIMISTIC side.
ASSUMED_BORROW = {"shortable": True, "easy_to_borrow": True}

SUPPLIED = ("risk per trade", "position cap", "total exposure", "sector cap",
            "one position per name", "one open order per name", "daily loss",
            "overtrading", "session rules", "liquidity and spread",
            "participation", "margin")
WITHHELD = {
    "correlation": "needs the rolling correlation matrix as of each day",
    "market regime / day type": "needs the regime engine run on every decision date",
    "event blackout and earnings": "no earnings calendar is on disk",
    "circuit breakers": "stale-data, API-error and volatility evidence do not exist offline",
    "PDT": "needs the broker's day-trade count",
    "first-minutes-of-session": "session_window reports OPENING only when the day type is "
                                "known, and the day type is one of the withheld inputs",
}


def prices_from(frames):
    """`(symbol, when) -> the last close at or before `when``, from the cached bars."""
    books = {symbol: (book["index"], book["close"]) for symbol, book in frames.items()}

    def price(symbol, when):
        found = books.get(symbol)
        if found is None:
            return None
        index, close = found
        where = index.searchsorted(when, side="right") - 1
        return None if where < 0 else float(close[where])

    return price


def liquidity_from(daily, spreads=None):
    """`(symbol, when, price) -> what the liquidity rules read`, or None.

    Dollar volume is the median of recent daily turnover, as `data/quotes.py`
    defines it -- a property of the name. The spread is the one MEASURED in
    `data/measured_spreads.json`, which is what makes this rule applicable at
    all: before that measurement there was no spread to give it.
    """
    from analysis.costs import measured_spread
    from data.quotes import dollar_volume

    spreads = spreads or measured_table()

    def liquidity(symbol, when, price):
        bars = daily.get(symbol)
        if bars is None or price is None:
            return None
        window = bars[bars.index <= when]
        if window.empty:
            return None
        try:
            spread = measured_spread(symbol, price, when, table=spreads)
        except Exception:                                   # noqa: BLE001
            spread = None
        return {"symbol": symbol, "price": price, "spread": spread,
                "dollar_volume": dollar_volume(window)}

    return liquidity


def plan_of(row):
    """One swept decision, in the shape the gate expects to be handed."""
    entry, stop = float(row["signal_entry"]), float(row["stop_loss"])
    return {"action": row["direction"], "setup": row.get("setup"),
            "risk_plan": {"entry": entry, "stop_loss": stop,
                          "target_2": float(row["target_2"]),
                          "risk_per_share": abs(entry - stop)}}


class Book:
    """The simulated account: cash, open positions, resting orders, history."""

    def __init__(self, equity, price):
        self.cash = float(equity)
        self.price = price
        self.open = {}                  # symbol -> position
        self.orders = {}                # symbol -> the decision waiting to fill
        self.closed = []
        # What the overtrading rules read, in the shape they read it in:
        # entries taken today, when the last loss closed, and when each name
        # was last entered.
        self.entries_today = 0
        self.last_loss_at = None
        self.last_entry_at = {}
        self.day = None
        self.day_start_equity = float(equity)
        self.day_realized = 0.0
        self.curve = []
        # Concurrency has to be watched as it happens. Sampling it when the day
        # rolls over samples it at the first decision of the morning, when
        # almost nothing is open, and reports a median of zero for an account
        # that was never empty by lunchtime.
        self.peak_today = 0
        self.peak = 0
        # The moment the last thing happened. A day's closing equity is marked
        # here, not at the next morning's first decision: marking tomorrow's
        # price onto yesterday's date is a small lie, and the whole daily
        # return series -- and so every ratio built on it -- is made of those.
        self.last_at = None
        # Exposure has to be integrated over the session, not read at its end.
        # This strategy holds for about two hours and is flat by the close, so
        # a closing snapshot reports 0.0% for an account that was a tenth
        # invested all afternoon.
        self.exposed_seconds = 0.0
        self.session_seconds = 0.0
        self.day_exposed, self.day_session = 0.0, 0.0

    # ---------------------------------------------------------------- marking

    def market_value(self, position, at):
        price = self.price(position["symbol"], at) or position["entry"]
        return position["signed"] * position["shares"] * price

    def equity(self, at):
        return self.cash + sum(self.market_value(p, at) for p in self.open.values())

    def positions(self, at):
        return [{"symbol": symbol, "market_value": self.market_value(position, at),
                 "side": "long" if position["signed"] > 0 else "short"}
                for symbol, position in self.open.items()]

    def account(self, at):
        equity = self.equity(at)
        return {"equity": equity, "last_equity": self.day_start_equity,
                "equity_change": equity - self.day_start_equity,
                "realized_pnl": self.day_realized}

    def roll_day(self, at):
        """A new session resets what the daily rules measure against."""
        day = pd.Timestamp(at).tz_convert("America/New_York").date()
        if self.day == day:
            return
        if self.day is not None:
            closed_at = self.last_at or at
            equity = self.equity(closed_at)
            self.curve.append({"date": self.day, "equity": equity,
                               "realized": self.day_realized,
                               # Time-weighted across the session, not a closing
                               # snapshot: this strategy is flat by the bell, so
                               # a snapshot reads zero for a day it was invested
                               # all afternoon.
                               "exposure": (self.day_exposed / self.day_session
                                            if self.day_session else 0.0),
                               "positions": self.peak_today, "orders": len(self.orders)})
        self.day, self.day_start_equity, self.day_realized = day, self.equity(at), 0.0
        self.entries_today, self.peak_today = 0, len(self.open)
        self.day_exposed, self.day_session = 0.0, 0.0

    # ---------------------------------------------------------------- the trade

    def balance(self, started_with, at):
        """The books must balance, and a simulator that cannot show they do is wrong.

        Once nothing is open, equity can only be the starting cash plus every
        realised profit. The first version failed this by $27,614 and said
        nothing: the number simply came out worse than it was.
        """
        if self.open or self.orders:
            raise AssertionError(
                f"{len(self.open)} positions and {len(self.orders)} orders are still "
                f"open after the last event, so nothing can be reconciled")
        realised = sum(trade["profit"] for trade in self.closed)
        equity = self.equity(at)
        drift = abs(equity - (started_with + realised))
        if drift > PENNY * max(len(self.closed), 1):
            raise AssertionError(
                f"the books do not balance: equity ${equity:,.2f} against "
                f"${started_with:,.2f} started with plus ${realised:,.2f} realised "
                f"(off by ${drift:,.2f})")
        return {"started_with": started_with, "realised": realised, "equity": equity}

    def exposure(self):
        """Average dollars at risk, weighted by how long they were at risk."""
        return self.exposed_seconds / self.session_seconds if self.session_seconds else 0.0

    def history(self):
        return {"entries_today": self.entries_today, "last_loss_at": self.last_loss_at,
                "last_entry_at": self.last_entry_at}

    def accrue(self, at):
        """Add the time since the last event at the exposure that was held through it.

        Called BEFORE the event changes anything, so the stretch is credited to
        the positions that actually spanned it. Overnight is not accrued: the
        market was shut and nothing was at risk in it.
        """
        if self.last_at is not None and pd.Timestamp(at) > self.last_at:
            seconds = (pd.Timestamp(at) - self.last_at).total_seconds()
            same_day = (pd.Timestamp(at).tz_convert(EXCHANGE).date()
                        == self.last_at.tz_convert(EXCHANGE).date())
            if same_day:
                invested = sum(abs(self.market_value(p, self.last_at))
                               for p in self.open.values())
                self.exposed_seconds += invested * seconds
                self.session_seconds += seconds
                equity = self.equity(self.last_at)
                self.day_exposed += (invested / equity if equity else 0.0) * seconds
                self.day_session += seconds
        self.last_at = pd.Timestamp(at)

    def seen(self, at):
        self.last_at = pd.Timestamp(at)

    def place(self, row, shares, at):
        self.orders[row["symbol"]] = {"symbol": row["symbol"], "shares": shares,
                                      "row": row, "placed": at}
        # An order placed is an entry taken, for the rules that count them: the
        # point of a daily ceiling is to stop the system acting, and placing an
        # order is the act.
        self.entries_today += 1
        self.last_entry_at[row["symbol"].upper()] = at

    def fill(self, symbol, at):
        order = self.orders.pop(symbol, None)
        if order is None:
            return
        row, shares = order["row"], order["shares"]
        signed = 1 if row["direction"] == "LONG" else -1
        entry = float(row["signal_entry"])
        self.cash -= signed * shares * entry
        self.open[symbol] = {"symbol": symbol, "shares": shares, "entry": entry,
                             "signed": signed, "opened": at, "row": row}
        self.peak_today = max(self.peak_today, len(self.open))
        self.peak = max(self.peak, len(self.open))
        self.seen(at)

    def expire(self, symbol):
        self.orders.pop(symbol, None)

    def close(self, symbol, at):
        position = self.open.pop(symbol, None)
        if position is None:
            return
        row = position["row"]
        shares, signed = position["shares"], position["signed"]
        self.cash += signed * shares * float(row["exit"])
        cost = shares * float(row["new_cost_per_share"] or 0.0)
        self.cash -= cost
        profit = signed * shares * (float(row["exit"]) - position["entry"]) - cost
        self.day_realized += profit
        self.seen(at)
        self.closed.append({"symbol": symbol, "opened": position["opened"], "closed": at,
                            "shares": shares, "direction": row["direction"],
                            "profit": profit, "cost": cost})
        if profit < 0:
            self.last_loss_at = at


def simulate(trades, price, liquidity=None, equity=None, limits=None, asset=ASSUMED_BORROW):
    """Walk the decisions in time order through the real gate.

    Exits and expiries are processed before the decisions stamped at the same
    moment, so capital freed at 10:05 can be committed at 10:05 -- the other
    order would make the account look more constrained than it was.
    """
    equity = PORTFOLIO["starting_equity"] if equity is None else equity
    book = Book(equity, price)
    pending = []                        # (when, order, symbol) -> fill or close
    refusals, taken = [], []
    rows = trades.sort_values("entry_timestamp").to_dict("records")

    def drain(until):
        """Everything already due before the next decision is considered."""
        while pending and pending[0][0] <= until:
            when, _, kind, symbol = heapq.heappop(pending)
            book.accrue(when)
            if kind == "fill":
                book.fill(symbol, when)
            elif kind == "close":
                book.close(symbol, when)
            else:
                book.expire(symbol)

    for row in rows:
        at = row["entry_timestamp"]
        drain(at)
        book.accrue(at)
        book.roll_day(at)

        price_now = price(row["symbol"], at)
        decision = evaluate_trade(
            plan_of(row), row["symbol"], book.account(at),
            positions=book.positions(at), limits=limits,
            open_orders=[{"symbol": s} for s in book.orders],
            trade_history=book.history(), at=at, asset=asset,
            session_state=session_window(at),
            liquidity=None if liquidity is None else liquidity(row["symbol"], at, price_now))
        if not decision["approved"] or decision["shares"] <= 0:
            refusals.append({"symbol": row["symbol"], "at": at,
                             "rule": (decision["vetoes"][0].rule if decision.get("vetoes")
                                      else "zero_shares")})
            continue

        shares = int(decision["shares"])
        book.place(row, shares, at)
        taken.append({**{k: row[k] for k in ("symbol", "direction", "setup", "outcome")},
                      "at": at, "shares": shares,
                      "notional": shares * float(row["signal_entry"])})
        if pd.isna(row["fill_timestamp"]):
            heapq.heappush(pending, (row["exit_timestamp"], EXPIRE, "expire", row["symbol"]))
        else:
            heapq.heappush(pending, (row["fill_timestamp"], FILL, "fill", row["symbol"]))
            heapq.heappush(pending, (row["exit_timestamp"], CLOSE, "close", row["symbol"]))

    drain(pd.Timestamp.max.tz_localize("UTC"))
    last = rows[-1]["exit_timestamp"] if rows else pd.Timestamp.now("UTC")
    book.roll_day(last)
    book.balance(equity, last)
    return book, pd.DataFrame(taken), pd.DataFrame(refusals)


KEY = ["symbol", "entry_timestamp"]


def with_costs(frame, costed):
    """Every decision, with the measured cost of the ones that became trades.

    Joined on (symbol, decision time) rather than on position: `priced` keeps
    only the filled rows and renumbers them, so the two frames do not line up
    and joining on the index would attach each cost to the wrong trade.
    """
    frame = frame.drop(columns=["new_cost_per_share"], errors="ignore")
    if costed is None or costed.empty:
        return frame.assign(new_cost_per_share=0.0).sort_values("entry_timestamp")
    costs = costed[KEY + ["new_cost_per_share"]].drop_duplicates(KEY)
    joined = frame.merge(costs, on=KEY, how="left", validate="one_to_one")
    joined["new_cost_per_share"] = joined["new_cost_per_share"].fillna(0.0)
    return joined.sort_values("entry_timestamp").reset_index(drop=True)


def summarise(book, taken, refusals, offered):
    """Dollars and percent, which is what the task asked for."""
    curve = pd.DataFrame(book.curve)
    if curve.empty:
        return None
    start = PORTFOLIO["starting_equity"]
    end = float(curve["equity"].iloc[-1])
    peak = curve["equity"].cummax()
    drawdown = (curve["equity"] - peak) / peak
    years = max((curve["date"].iloc[-1] - curve["date"].iloc[0]).days / 365.25, 1e-9)
    return {"offered": offered, "approved": len(taken), "refused": len(refusals),
            "filled": len(book.closed), "start": start, "end": end,
            "return_pct": PERCENT * (end / start - 1),
            "cagr_pct": PERCENT * ((end / start) ** (1 / years) - 1),
            "max_drawdown_pct": PERCENT * float(drawdown.min()),
            "days": len(curve), "years": years,
            "busiest": int(book.peak),
            "mean_exposure_pct": PERCENT * book.exposure() / max(float(curve["equity"].mean()), 1),
            "peak_exposure_pct": PERCENT * float(curve["exposure"].max()),
            "median_positions": float(curve["positions"].median()),
            "idle_days": int((curve["positions"] == 0).sum()),
            "deployed_pct": PERCENT * float(taken["notional"].sum()) / max(len(curve), 1)
                            / PORTFOLIO["starting_equity"] if len(taken) else 0.0,
            "median_notional": float(taken["notional"].median()) if len(taken) else 0.0,
            "curve": curve}


def seal():
    """Whether the holdout is still sealed, and what it holds.

    In the report because a result read without it is a result read without
    knowing whether it was allowed to be measured at all.
    """
    from analysis import out_of_sample

    used = out_of_sample.openings()
    return {"starts": CONFIG["backtest"]["out_of_sample"]["starts"],
            "symbols": sorted(out_of_sample.sealed_symbols()),
            "openings": len(used), "intact": not used,
            "why": CONFIG["backtest"]["out_of_sample"]["why"]}


def searching():
    """How high the bar is, because it rises with everything ever looked at."""
    from analysis.robustness import expected_best_t, sidak_threshold, total_trials

    tried = total_trials()
    return {"trials": tried, "bar": sidak_threshold(tried),
            "luck_floor": expected_best_t(tried)}


def assemble(equity=None, frames=None, daily=None, liquidity=True, log_progress=True):
    """Every number the report needs, computed once, in one structure.

    `frames` and `daily` can be supplied instead of loaded -- the same
    inputs-supplied-not-fetched pattern the gate itself is run with here, and
    what lets an offline check run this inside one short-lived shell.

    Returns None, with the reason logged, when there is nothing to report on.
    """
    from analysis import calibration, metrics, monte_carlo

    equity = PORTFOLIO["starting_equity"] if equity is None else equity
    if kill_switch.state():
        log.error("the kill switch is engaged, so the gate would refuse every trade and "
                  "this simulation would measure the switch. Clear it first.")
        return None
    frame = load()
    if frame is None:
        log.error("no sweep on disk; run analysis/backtest_sweep.py first")
        return None
    if "market_at_order" not in frame.columns:
        frame = markets(frame)
    # Signals that never filled are still decisions: they occupy the one-order-
    # per-name budget while they rest, so they belong in the simulation. They
    # cost nothing, because nothing traded.
    offered = with_costs(frame, priced(frame))
    symbols = sorted(offered["symbol"].unique())

    if frames is None:
        from analysis.structure_search import bars_for

        if log_progress:
            log.info(f"loading bars for {len(symbols)} symbols to mark positions…")
        frames = bars_for(symbols)
    if daily is None:
        daily = daily_bars(symbols)

    book, taken, refusals = simulate(offered, prices_from(frames),
                                     liquidity_from(daily) if liquidity else None,
                                     equity=equity)
    numbers = summarise(book, taken, refusals, len(offered))
    if numbers is None:
        log.error("nothing was simulated")
        return None
    closed = pd.DataFrame(book.closed)

    ratios, missing_rate = None, None
    try:
        ratios = metrics.report(numbers["curve"], closed,
                               exposure_pct=numbers["mean_exposure_pct"])
    except metrics.MissingRate as why:
        missing_rate = str(why)
        log.warning(f"no ratios: {why}")

    return {"equity": equity, "symbols": symbols, "numbers": numbers, "closed": closed,
            "taken": taken, "refusals": refusals, "offered": len(offered),
            "metrics": ratios, "missing_rate": missing_rate,
            "benchmarks": against_doing_nothing(book, daily, symbols, equity),
            "stress": under_stress(book, daily, equity),
            "monte_carlo": monte_carlo.report(closed, equity=numbers["start"]),
            # Measured on the sweep rather than on the costed frame: confidence is
            # asked about GROSS R, since cost is a property of the stop width and
            # the symbol and not of how sure the system was.
            "calibration": calibration.measure(frame),
            "withheld": dict(WITHHELD), "seal": seal(), "searching": searching(),
            "generated_at": pd.Timestamp.now(tz="UTC")}


def daily_bars(symbols):
    """Daily bars for the traded names and the benchmark index, from the cache.

    Needed either way: the liquidity rules read a normal day's turnover, and the
    benchmarks are built from the same closes.
    """
    from data.bar_cache import BarCache, CacheKey

    cache, bars = BarCache(), {}
    for symbol in sorted(set(symbols) | {CONFIG["backtest"]["benchmarks"]["market"]}):
        frame, _ = cache.load(CacheKey(symbol, "1D", CONFIG["backtest"]["sweep_feed"],
                                       CONFIG["backtest"]["sweep_adjustment"]))
        if frame is not None and not frame.empty:
            bars[symbol] = frame
    return bars


def _report(result):
    """The console report, rendered from `assemble`'s structure.

    Both this and reports/backtest_report.py render the SAME structure. Neither
    computes a number of its own, so the HTML cannot disagree with the terminal.
    """
    from analysis import benchmarks as against
    from analysis import metrics
    from analysis import monte_carlo
    from analysis import stress as under

    numbers, refusals = result["numbers"], result["refusals"]
    log.info("")
    log.info("=" * 92)
    log.info("WHAT THE GATE LET THROUGH")
    log.info("=" * 92)
    log.info(f"  signals offered to the gate : {result['offered']:>8,}")
    log.info(f"  approved                    : {numbers['approved']:>8,}  "
             f"({PERCENT * numbers['approved'] / max(result['offered'], 1):.1f}%)")
    log.info(f"  refused                     : {numbers['refused']:>8,}")
    if len(refusals):
        for rule, count in refusals["rule"].value_counts().items():
            log.info(f"      {count:>7,}  {rule}")
    log.info("")
    log.info("=" * 92)
    log.info("WHAT THE ACCOUNT DID — dollars, not dollars per share")
    log.info("=" * 92)
    log.info(f"  ${numbers['start']:,.0f} -> ${numbers['end']:,.0f} over "
             f"{numbers['years']:.1f} years and {numbers['days']:,} sessions")
    log.info(f"  total return {numbers['return_pct']:+.1f}%   "
             f"CAGR {numbers['cagr_pct']:+.1f}%   "
             f"max drawdown {numbers['max_drawdown_pct']:.1f}%")
    log.info(f"  positions held at once: {numbers['median_positions']:.0f} on "
             f"the median session, {numbers['busiest']} at the peak; "
             f"{numbers['idle_days']:,} sessions held nothing at all")
    log.info(f"  invested: {numbers['mean_exposure_pct']:.1f}% of equity on average through "
             f"the session, measured by the clock, and {numbers['peak_exposure_pct']:.1f}% "
             f"at the close of its busiest day")
    log.info(f"  median position: ${numbers['median_notional']:,.0f} "
             f"({PERCENT * numbers['median_notional'] / numbers['start']:.1f}% of the "
             f"starting account)")
    closed = result["closed"]
    if len(closed):
        won = (closed["profit"] > 0).mean()
        log.info(f"  {len(closed):,} positions closed, {PERCENT * won:.1f}% profitable, "
                 f"total cost paid ${closed['cost'].sum():,.0f}")
    log.info("")
    log.info("  year by year:")
    for year in by_year(numbers["curve"]):
        log.info(f"    {year['year']}  ${year['start']:>10,.0f} -> ${year['end']:>10,.0f}  "
                 f"{year['return_pct']:+6.1f}%")
    log.info("")
    log.info("=" * 92)
    log.info("THE STANDARD RATIOS")
    log.info("=" * 92)
    if result["metrics"]:
        for line in metrics.lines(result["metrics"]):
            log.info("  " + line)
    else:
        log.warning(f"  no ratios: {result['missing_rate']}")
        log.warning("  They are NOT computed against a risk-free of zero instead. Over this "
                    "period that shortcut is worth about three percentage points a year, "
                    "which is more than the whole return being measured.")
    if result["stress"]:
        log.info("")
        log.info("=" * 92)
        log.info("THE WORST STRETCHES THE DATA ACTUALLY CONTAINS, picked by rule")
        log.info("=" * 92)
        for line in under.lines(result["stress"], result["equity"]):
            log.info("  " + line)
    if result["monte_carlo"]:
        log.info("")
        log.info("=" * 92)
        log.info("THE SAME TRADES IN A DIFFERENT ORDER")
        log.info("=" * 92)
        for line in monte_carlo.lines(result["monte_carlo"],
                                      observed=numbers["max_drawdown_pct"]):
            log.info("  " + line)
        log.info("  Resampling the trades we had cannot change their mean, so none of this "
                 "says anything about whether there is an edge.")
    if result["benchmarks"]:
        log.info("")
        log.info("=" * 92)
        log.info("AGAINST DOING NOTHING CLEVER, over exactly the same days")
        log.info("=" * 92)
        for line in against.lines(result["benchmarks"]["rows"]):
            log.info("  " + line)
    log.info("")
    log.info("RULES NOT APPLIED, because the inputs they need are not on disk")
    for rule, why in result["withheld"].items():
        log.info(f"  - {rule}: {why}")
    log.info("  Plus one ASSUMED: every short is taken to be easy to borrow. Left to the gate "
             "it refused all 31% of them for want of a broker it could not ask, which would "
             "have made this long-only without saying so.")
    log.info("  Everything above is therefore an UPPER bound on what the gate would allow.")
    sealed, hunt = result["seal"], result["searching"]
    log.info(f"  Holdout from {sealed['starts']} plus {len(sealed['symbols'])} symbols: "
             f"{sealed['openings']} openings — "
             f"{'INTACT' if sealed['intact'] else 'SPENT'}")
    log.info(f"  {hunt['trials']:,} searches have been run against this data in all, so a "
             f"claim needs |t| >= {hunt['bar']:.2f} and luck alone supplies "
             f"{hunt['luck_floor']:.2f}")
    return 0


def by_year(curve):
    """One row per calendar year. Shared so the HTML and the console agree."""
    frame = curve.copy()
    frame["year"] = [date.year for date in frame["date"]]
    rows = []
    for year, part in frame.groupby("year"):
        first, last = float(part["equity"].iloc[0]), float(part["equity"].iloc[-1])
        rows.append({"year": int(year), "start": first, "end": last,
                     "return_pct": PERCENT * (last / first - 1),
                     "sessions": len(part)})
    return rows


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="The account, not the average share.")
    parser.add_argument("--equity", type=float, default=PORTFOLIO["starting_equity"])
    parser.add_argument("--no-liquidity", action="store_true")
    arguments = parser.parse_args()
    setup_logging()

    result = assemble(equity=arguments.equity, liquidity=not arguments.no_liquidity)
    return 1 if result is None else _report(result)


def under_stress(book, daily, equity):
    """The stress windows as ROWS, or None when the index or VIX cannot be read.

    Rows, not printed lines: the console report and the HTML report both render
    these, and two renderers reading one structure cannot disagree about a
    number the way two that each compute it can.
    """
    from analysis import stress as under
    from core.config import project_path
    from data.fred import read_cache

    curve = pd.DataFrame(book.curve)
    if curve.empty:
        return None
    market = daily.get(CONFIG["backtest"]["stress"]["market"])
    vix = read_cache(project_path(CONFIG["regime"]["vix"]["cache_file"]))
    rows = under.report(pd.DataFrame(book.closed), curve, market, vix, equity)
    return rows or None


def against_doing_nothing(book, daily, symbols, equity):
    """The four benchmarks, scored by the same code as the account: rows AND curves.

    Returns None when the rate is missing -- a comparison with no risk-free is
    not one, and a silent zero would make cash look like it returned nothing for
    four years when it returned 17.7%.
    """
    from analysis import benchmarks, metrics

    curve = pd.DataFrame(book.curve)
    if curve.empty or not daily:
        return None
    dates = curve["date"]
    try:
        rate = metrics.risk_free(dates.iloc[1:])
    except metrics.MissingRate as why:
        log.warning(f"no benchmarks: {why}")
        return None
    market = CONFIG["backtest"]["benchmarks"]["market"]
    index = benchmarks.closes_on(daily.get(market), dates)
    held = benchmarks.cost_of_holding(market, float(index[0]), pd.Timestamp(dates.iloc[0])) \
        if index is not None else 0.0
    exposure = float(curve["exposure"].mean())
    curves = {
        f"{market}, bought and held": benchmarks.hold(index, dates, equity, held),
        f"the {len(symbols)} names, equal-weighted": benchmarks.equal_weight(
            {name: bars for name, bars in daily.items() if name in set(symbols)}, dates, equity),
        "Treasury bills": benchmarks.bills(dates, equity, rate),
        f"{market} at OUR exposure, rest in bills": benchmarks.at_our_exposure(
            index, dates, equity, rate, exposure),
    }
    rows = benchmarks.table(curve, curves, pd.DataFrame(book.closed), rate,
                            PERCENT * book.exposure() / max(float(curve["equity"].mean()), 1))
    # The curves come back beside the rows so a chart can draw the comparison the
    # table states. A report that tabulates +66.5% against -2.5% without drawing
    # it is asking the reader to picture it.
    return {"rows": rows, "curves": {name: frame for name, frame in curves.items()
                                     if frame is not None and len(frame)}}


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "portfolio")
