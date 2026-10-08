"""What size of effect would clear our own bar? The arithmetic, before the code.

    python analysis/power.py                  # the table
    python analysis/power.py --record         # ... and write the looks to the ledger

Phase 8's first task, and the cheapest one. Four years of phase 7 produced one
lesson worth generalising: a hypothesis that cannot clear the bar is cheaper to
kill on paper than in code. Walk-forward's P1 was predictable before the run
because somebody did this sum first.

Two bars, and which one binds is the whole question:

**The statistical bar.** With the trials behind us a single result must clear
`sidak_threshold(trials)` for the family to hold its error rate. So the smallest
effect worth coding is that times the standard error -- and the standard error
is NOT a property of the hypothesis. It is a property of this universe's
correlation structure, which is measurable here without knowing whether any
effect exists. That is why this module measures variances and not means.

**The cost bar.** An effect can be real, significant and still worth nothing:
the measured round trip is paid per share whatever the horizon. So the second
number is what the smallest significant effect is WORTH -- the required
correlation times the outcome's own spread -- against the cost of the bars that
candidate trades in. The ratio is the margin a candidate has to live in, and
across the five it runs from 1.5x to 27x.

One correction this module makes to its own author: **there is no single
required correlation.** The 0.115 written into the plan came from the
textbook formula at n = 1,073 days; measured per candidate the requirement runs
from 0.060 to 0.179, because the clustering unit and the effective n differ by
candidate. The number was wrong and so was the idea of one number.

The out-of-sample seal is not opened: held-out symbols and sealed dates are
dropped before anything is measured, and `_assert_sealed` fails loudly rather
than quietly if they are not. Bars come through `data.bar_cache`, which reads
what is on disk and never reaches the network, and costs come through
`analysis.costs`, so neither the cache layout nor the spread table is written
down twice.
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis import costs                                                       # noqa: E402
from analysis.robustness import record_trial, required_effect, sidak_threshold, total_trials  # noqa: E402
from analysis.sweep_report import cluster_test                                    # noqa: E402
from core.config import CONFIG                                                    # noqa: E402
from data.bar_cache import BarCache, CacheKey                                      # noqa: E402
from data.multi_timeframe import MultiTimeframeDataEngine                          # noqa: E402

log = logging.getLogger("analysis.power")

RULES = CONFIG["power"]
DATA = CONFIG["data"]
SEAL = CONFIG["backtest"]["out_of_sample"]
HELD_OUT = frozenset(SEAL["symbols"])
SEAL_STARTS = pd.Timestamp(SEAL["starts"]).date()
UNIVERSE = [symbol for symbol in CONFIG["history"]["symbols"] if symbol not in HELD_OUT]

# Index products do not report earnings, so the event-study row is 16 names, not 31.
INDEX_PRODUCTS = frozenset(
    symbol for symbol in UNIVERSE
    if symbol.startswith("XL") or symbol in {"SPY", "QQQ", "IWM", "DIA"}
)

TIMEFRAME = "5Min"
MINUTES_PER_HOUR = 60               # definitional
BASIS_POINTS = 10_000               # definitional: basis points per unit
HALVES = 2                          # definitional: the mid is half a spread from each side
FEWEST_FOR_A_CORRELATION = 3        # definitional: two points lie on a line


def _minutes(clock):
    hour, minute = (int(part) for part in str(clock).split(":"))
    return hour * MINUTES_PER_HOUR + minute


FIRST_WINDOW_ENDS = _minutes(RULES["first_window_ends"])
LAST_HOUR_STARTS = _minutes(RULES["last_hour_starts"])
LAST_HALF_HOUR_STARTS = _minutes(RULES["last_half_hour_starts"])
FORWARD_SESSIONS = RULES["forward_sessions"]


def _assert_sealed(frame):
    """The seal, enforced rather than trusted."""
    leaked = sorted(set(frame["symbol"]) & HELD_OUT)
    if leaked:
        raise AssertionError(f"held-out symbols reached the measurement: {leaked}")
    latest = pd.Series(frame["date"]).max()
    if latest is not None and pd.Timestamp(latest).date() >= SEAL_STARTS:
        raise AssertionError(f"sealed dates reached the measurement: up to {latest}")
    return frame


def cached_bars(symbol, cache=None, timeframe=TIMEFRAME):
    """The bars on disk, through the cache's own reader, with no network behind it."""
    cache = cache or BarCache()
    frame, _ = cache.load(CacheKey(symbol.upper(), timeframe,
                                   DATA["historical_feed"], DATA["historical_adjustment"]))
    return frame


def session_rows(symbol, cache=None):
    """One row per session for one symbol: the quantities every candidate needs."""
    frame = cached_bars(symbol, cache)
    if frame is None or frame.empty:
        return None
    five = MultiTimeframeDataEngine.filter_regular_session(frame)
    if five.empty:
        return None
    eastern = five.index.tz_convert("America/New_York")
    five = five.assign(_day=eastern.date,
                       _minute=eastern.hour * MINUTES_PER_HOUR + eastern.minute)
    rows = []
    for day, group in five.groupby("_day", sort=True):
        if day >= SEAL_STARTS or len(group) < RULES["min_session_bars"]:
            continue
        minute = group["_minute"].to_numpy()
        opens, closes = group["open"].to_numpy(), group["close"].to_numpy()
        first_window = int(np.searchsorted(minute, FIRST_WINDOW_ENDS))
        last_hour = int(np.searchsorted(minute, LAST_HOUR_STARTS))
        last_half_hour = int(np.searchsorted(minute, LAST_HALF_HOUR_STARTS))
        if first_window < 1 or last_hour < 1 or last_half_hour >= len(minute):
            continue
        rows.append({
            "symbol": symbol, "date": day,
            "open": opens[0], "close": closes[-1],
            "high": float(group["high"].max()), "low": float(group["low"].min()),
            "first_window": closes[first_window - 1] / opens[0] - 1,
            "last_half_hour": closes[-1] / opens[last_half_hour] - 1,
            "open_to_last_hour": closes[last_hour - 1] / opens[0] - 1,
            "last_hour": closes[-1] / opens[last_hour] - 1,
            "session": closes[-1] / opens[0] - 1,
            "dollars": float((group["vwap"].to_numpy() * group["volume"].to_numpy()).sum()),
        })
    if not rows:
        return None
    frame = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    previous = frame["close"].shift(1)
    frame["gap"] = frame["open"] / previous - 1
    frame["close_to_close"] = frame["close"] / previous - 1
    frame["mean_range"] = (((frame["high"] - frame["low"]) / frame["close"])
                           .rolling(RULES["range_lookback"]).mean())
    frame["mean_dollars"] = frame["dollars"].rolling(RULES["volume_lookback"]).mean()
    frame["next_session"] = frame["close"].shift(-1) / frame["close"] - 1
    frame["forward"] = frame["close"].shift(-FORWARD_SESSIONS) / frame["close"] - 1
    return frame


def panel(symbols=None, cache=None):
    """The symbol x session panel, in-sample only."""
    cache = cache or BarCache()
    frames = []
    for symbol in symbols or UNIVERSE:
        rows = session_rows(symbol, cache)
        if rows is not None:
            frames.append(rows)
        log.debug("panel: %s -> %s sessions", symbol, 0 if rows is None else len(rows))
    if not frames:
        raise RuntimeError(f"no {TIMEFRAME} bars on disk under {cache.root}")
    return _assert_sealed(pd.concat(frames, ignore_index=True))


def correlation_as_a_mean(frame, signal, outcome):
    """A correlation rewritten as the mean of a per-row value, so `cluster_test` applies.

    Standardising both columns and multiplying gives rows whose mean IS the
    Pearson correlation -- the same trick `survivorship.difference` uses to put a
    difference through the clustered test. The point is not elegance: the test we
    trust handles one shape, a mean, and this is how a correlation becomes one.
    """
    rows = frame.dropna(subset=[signal, outcome]).copy()
    if len(rows) < FEWEST_FOR_A_CORRELATION:
        return None
    for column, standardised in ((signal, "_signal"), (outcome, "_outcome")):
        # ddof=0 on purpose: it makes the mean of the products EXACTLY the Pearson
        # correlation. With ddof=1 it is r*(n-1)/n, which is invisible at n=33,000
        # and still the kind of almost-right a test should not have to tolerate.
        spread = rows[column].std(ddof=0)
        if not spread or not np.isfinite(spread):
            return None
        rows[standardised] = (rows[column] - rows[column].mean()) / spread
    rows["paired"] = rows["_signal"] * rows["_outcome"]
    return rows


def wild_cluster_error(frame, value, cluster, draws=None, seed=None):
    """Rademacher wild cluster bootstrap: the answer when a cluster count is small.

    Flips the sign of every residual in a whole cluster at once. It is here as a
    check on `cluster_test`, not a replacement -- when a dimension holds sixteen
    clusters the formula's standard error deserves a second opinion from
    something that does not assume the cluster count is large. On 2026-10-07 it
    was the thing that said the formula was fine and the suspicion was not.
    """
    values = frame[value].to_numpy(float)
    codes = pd.factorize(frame[cluster])[0]
    count = int(codes.max()) + 1
    residual = values - values.mean()
    generator = np.random.default_rng(RULES["bootstrap_seed"] if seed is None else seed)
    signs = generator.choice((-1.0, 1.0), size=(RULES["bootstrap_draws"] if draws is None
                                                else draws, count))
    return float((signs[:, codes] * residual).mean(axis=1).std(ddof=1)), count


def event_calendar(symbols, years):
    """A SIMULATED earnings calendar: four reports a year, inside the four seasons.

    No announcement dates are cached, and the plan's own objection stands --
    a 10-Q is filed days after the release, so its date puts day 0 in the wrong
    place. What this builds is the SHAPE of an event calendar, one date per name
    per season, laid over the real return covariance. It answers "how precisely
    could this universe measure such a study", which needs no real dates, and it
    answers nothing about PEAD itself, which does.

    The offset is arithmetic on the ticker rather than `hash`, which is salted
    per process -- the first version of this moved the answer by 40bps between
    two runs of the same script.
    """
    spread_days = RULES["season_spread_days"]
    picks = []
    for symbol in sorted(symbols):
        offset = pd.Timedelta(days=sum(ord(letter) for letter in symbol) % spread_days)
        for year in years:
            for season in RULES["earnings_seasons"]:
                picks.append((symbol, pd.Timestamp(f"{year}-{season}") + offset))
    return pd.DataFrame(picks, columns=["symbol", "target"])


def events_from(frame, calendar):
    """Snap each calendar date to that symbol's next available session."""
    rows = []
    for symbol, sessions in frame.groupby("symbol"):
        sessions = sessions.sort_values("date")
        wanted = calendar.loc[calendar["symbol"] == symbol, "target"].sort_values()
        stamps = pd.to_datetime(sessions["date"]).to_numpy()
        for position in np.searchsorted(stamps, wanted.to_numpy()):
            if position < len(sessions):
                rows.append(sessions.iloc[position])
    if not rows:
        return None
    return pd.DataFrame(rows).drop_duplicates(["symbol", "date"]).reset_index(drop=True)


def leg_cost_bps(entry="rest", exit_bucket="rest", table=None):
    """The round trip a candidate actually pays, by where each of its legs lands.

    The multiples are the measured ones in `analysis.costs`, not retyped here,
    and the buckets are that module's own: the opening is wider and there is no
    closing effect to match it. The plan put the gap candidate's cost floor at
    2.8x the pooled round trip, which double counted -- only its ENTRY is in the
    first bar, so the measured answer is 1.89x.
    """
    table = table or costs.measured_table()
    opening = table["opening"]

    def multiple(bucket):
        return opening.get(bucket, {}).get("multiple", 1)

    half = table["pooled_bps"] / HALVES
    return half * (multiple(entry) + multiple(exit_bucket))


# name, signal, outcome, entry bucket, exit bucket
CANDIDATES = (
    ("1 intraday momentum", "first_window", "last_half_hour", "rest", "rest"),
    ("2 end of day", "open_to_last_hour", "last_hour", "rest", "rest"),
    ("3 gap fade", "gap", "session", "first", "rest"),
    ("4 conditional reversal", "close_to_close", "next_session", "first", "rest"),
    # first/rest, not rest/rest. This row priced the SIGNAL when it was written
    # and the backtester then IMPLEMENTED it: a decision at one session's close
    # fills at the NEXT session's open, which is the widest book of the day. Two
    # answers to one question is worse than either, so this follows the
    # implementation. The margin falls from 27.0x to about 14x and stays the
    # largest in the phase by a distance.
    ("6 daily horizon lever", "close_to_close", "forward", "first", "rest"),
)


def conditional_reversal_rows(frame, volume_multiple=None):
    """Candidate 4's own subsample: a big move ON high volume, faded the next day.

    Its signal is the move divided by the name's recent range and negated, and it
    exists only on the days the volume condition selects -- which is the reason it
    is here, because the condition that makes it a story is also what removes the
    power to test it.
    """
    multiple = RULES["volume_multiple"] if volume_multiple is None else volume_multiple
    rows = frame[(frame["dollars"] > multiple * frame["mean_dollars"])
                 & frame["mean_range"].notna()].copy()
    rows["close_to_close"] = -(rows["close_to_close"] / rows["mean_range"])
    return rows


def measure(frame, ledger=None):
    """One row per candidate: the standard error, the two bars, and the margin."""
    running = total_trials() if ledger is None else ledger
    table = costs.measured_table()
    results = []
    for name, signal, outcome, entry, exit_bucket in CANDIDATES:
        source = conditional_reversal_rows(frame) if name.startswith("4") else frame
        paired = correlation_as_a_mean(source, signal, outcome)
        if paired is None:
            continue
        test = cluster_test(paired, value="paired", by="symbol", and_by="date")
        running += RULES["claims_per_candidate"]
        bar = sidak_threshold(running)
        needed = required_effect(test["se"], running)
        spread = paired[outcome].std(ddof=1)
        cost = leg_cost_bps(entry, exit_bucket, table)
        worth = needed * spread * BASIS_POINTS
        results.append({
            "candidate": name, "unit": "symbol-session", "n": test["n"],
            "symbols": paired["symbol"].nunique(), "days": paired["date"].nunique(),
            "se_naive": test["se_naive"], "se_symbol": test["se_by"],
            "se_day": test["se_and_by"], "se_two_way": test["se"],
            "bar": bar, "required": needed, "required_day_only": bar * test["se_and_by"],
            "outcome_bps": spread * BASIS_POINTS, "worth_bps": worth,
            "cost_bps": cost, "margin": worth / cost,
            "observed": test["mean"], "observed_t": test["cluster_t"],
        })
    return pd.DataFrame(results), running


def measure_events(frame, ledger=None, market="SPY"):
    """The PEAD-shaped row, whose unit is an event and whose clusters are sixteen names."""
    names = sorted(set(frame["symbol"]) - INDEX_PRODUCTS)
    years = sorted({pd.Timestamp(day).year for day in frame["date"]})
    events = events_from(frame[frame["symbol"].isin(names)], event_calendar(names, years))
    if events is None:
        return None
    benchmark = (frame.loc[frame["symbol"] == market, ["date", "forward"]]
                 .rename(columns={"forward": "market"}))
    events = events.merge(benchmark, on="date", how="left").dropna(subset=["forward", "market"])
    events["abnormal"] = events["forward"] - events["market"]
    test = cluster_test(events, value="abnormal", by="symbol", and_by="date")
    running = (total_trials() if ledger is None else ledger) + RULES["claims_per_event_study"]
    bar = sidak_threshold(running)
    return {
        "candidate": "5 PEAD (simulated calendar)", "unit": "event",
        "n": test["n"], "symbols": events["symbol"].nunique(), "days": events["date"].nunique(),
        "se_naive": test["se_naive"], "se_symbol": test["se_by"],
        "se_day": test["se_and_by"], "se_two_way": test["se"],
        "bar": bar, "required": bar * test["se"],
        "required_conservative": bar * max(test["se_naive"], test["se_and_by"]),
        "outcome_bps": events["abnormal"].std(ddof=1) * BASIS_POINTS,
        "observed": test["mean"], "observed_t": test["cluster_t"],
    }


def _report(frame, events, ledger):
    print(f"ledger {ledger} trials | Sidak bar {sidak_threshold(ledger):.2f} "
          f"| round trip {costs.measured_table()['pooled_bps']:.2f}bps measured\n")
    print(f"{'candidate':24s} {'n':>7s} {'sym':>4s} {'days':>5s} "
          f"{'naive':>7s} {'symbol':>7s} {'day':>7s} {'2-way':>7s} {'x/naive':>8s} {'x/day':>7s}")
    for row in frame.itertuples():
        print(f"{row.candidate:24s} {row.n:7,d} {row.symbols:4d} {row.days:5d} "
              f"{row.se_naive:7.4f} {row.se_symbol:7.4f} {row.se_day:7.4f} {row.se_two_way:7.4f} "
              f"{row.se_two_way / row.se_naive:7.2f}x {row.se_two_way / row.se_day:6.2f}x")
    print(f"\n{'candidate':24s} {'bar':>5s} {'need |r|':>9s} {'day-only':>9s} "
          f"{'sd(y) bp':>9s} {'worth bp':>9s} {'cost bp':>8s} {'margin':>7s}")
    for row in frame.itertuples():
        print(f"{row.candidate:24s} {row.bar:5.2f} {row.required:9.3f} {row.required_day_only:9.3f} "
              f"{row.outcome_bps:9.1f} {row.worth_bps:9.1f} {row.cost_bps:8.2f} {row.margin:6.1f}x")
    if events:
        print(f"\n{events['candidate']}: {events['n']} events, {events['symbols']} names, "
              f"{events['days']} dates, unit = {events['unit']}")
        print(f"  SE naive {events['se_naive'] * BASIS_POINTS:.1f} | "
              f"symbol {events['se_symbol'] * BASIS_POINTS:.1f} | "
              f"day {events['se_day'] * BASIS_POINTS:.1f} | "
              f"two-way {events['se_two_way'] * BASIS_POINTS:.1f} bp")
        print(f"  bar {events['bar']:.2f} -> needs "
              f"{events['required'] * BASIS_POINTS:.0f}bp of abnormal return over "
              f"{FORWARD_SESSIONS} sessions "
              f"({events['required_conservative'] * BASIS_POINTS:.0f}bp on the conservative error)")
    print("\nobserved values come last and on purpose: they are LOOKS, and --record "
          "puts them in the ledger.")
    for row in frame.itertuples():
        print(f"  {row.candidate:24s} r = {row.observed:+.4f}  t = {row.observed_t:+.2f}")
    if events:
        print(f"  {events['candidate']:24s} mean = "
              f"{events['observed'] * BASIS_POINTS:+.1f}bp  t = {events['observed_t']:+.2f}")


SEEN_WHILE_MEASURING = (
    "Printed while measuring the standard error for docs/what-would-be-enough.md. "
    "The mean was not needed for that and is recorded because it was seen."
)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--symbols", nargs="*", default=None)
    parser.add_argument("--record", action="store_true", help="append the looks to the ledger")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(message)s")
    ledger = total_trials()
    rows = panel(args.symbols)
    log.info("panel: %s symbol-sessions | %s symbols | %s days",
             f"{len(rows):,}", rows["symbol"].nunique(), f"{rows['date'].nunique():,}")
    table, _ = measure(rows, ledger)
    events = measure_events(rows, ledger)
    _report(table, events, ledger)
    if args.record:
        for row in table.itertuples():
            record_trial(f"power: {row.candidate}, unconditional correlation, in-sample",
                         1, best=row.observed_t, note=SEEN_WHILE_MEASURING)
        if events:
            record_trial("power: PEAD-shaped event study, mean abnormal return on a "
                         "SIMULATED calendar", 1, best=events["observed_t"],
                         note=SEEN_WHILE_MEASURING + " The calendar is simulated, so this "
                              "is not a measurement of PEAD.")
        print(f"\nledger {ledger} -> {total_trials()}; bar {sidak_threshold(ledger):.2f} "
              f"-> {sidak_threshold(total_trials()):.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
