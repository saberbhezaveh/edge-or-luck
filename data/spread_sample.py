"""What the spread actually was, at the moments our own signals traded.

    python data/spread_sample.py --draws 1000

`analysis/costs.py` refuses to invent a spread. This is where the spread comes
from: a random sample of the swept signals themselves, each asked what the NBBO
was at the moment it filled and at the moment it left.

The sample is drawn from the signals rather than from a grid of symbols and
times because the cost that matters is the one paid where the rules actually
fire, and the rules do not fire uniformly through the day. A grid would measure
the universe; this measures us.

Two things it does not claim. A 5Min bar is stamped at its OPEN, so the quote
asked for is the one at the start of the bar the fill happened in, not at the
instant of the fill, which no bar can tell us -- so this measures the spread
prevailing around our trades, not the spread each trade paid. And the rates in
`[backtest.costs.regulatory]` are today's applied back to 2021; the spread
measured here is not, it is the spread of the day it is asked about.

The network is the whole point of this script, so it runs on the machine with
one. Everything it does with the answers is in functions that take the fetcher
as an argument, so the arithmetic can be tested without a network at all.
"""
import argparse
import logging
import sys
import time
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.costs import (REST, bps, implausible, opening_bucket,  # noqa: E402
                            tick_floor)
from core.config import CONFIG, project_path              # noqa: E402
# The bar the sweep ran on, taken from the sweep itself so the two cannot drift.
from analysis.backtest_sweep import MINUTES_PER_BAR       # noqa: E402

log = logging.getLogger("data.spread_sample")

SAMPLE = CONFIG["backtest"]["spread_sample"]
SWEEP_DIR = "logs/backtests/sweep"
# The two moments a trade pays: where it got in, and where it got out.
LEGS = {"entry": ("fill_timestamp", "signal_entry"), "exit": ("exit_timestamp", "exit")}
MEASURED = ("bid", "ask", "spread", "mid", "bid_size", "ask_size")
SECONDS_PER_MINUTE = 60


def filled_signals(folder=SWEEP_DIR):
    """Every swept signal that became a trade. A signal that never filled paid nothing."""
    files = sorted(project_path(folder).glob("*.parquet"))
    if not files:
        return None
    frames = [pd.read_parquet(path) for path in files]
    signals = pd.concat(frames, ignore_index=True)
    return signals[signals["fill_timestamp"].notna()].reset_index(drop=True)


def draw(signals, draws=None, seed=None):
    """A reproducible random sample of trades.

    The seed is fixed in config so a later, larger draw is a SUPERSET of this
    one rather than a different sample that happens to be bigger -- which would
    make the two impossible to compare.
    """
    draws = SAMPLE["draws"] if draws is None else draws
    seed = SAMPLE["seed"] if seed is None else seed
    if signals is None or signals.empty:
        return None
    if draws >= len(signals):
        return signals.copy()
    return signals.sample(n=draws, random_state=seed).sort_values(
        ["symbol", "fill_timestamp"]).reset_index(drop=True)


def legs_of(sample, bar_minutes=None, seed=None):
    """One row per quote to ask for: the entry leg and the exit leg of each trade.

    The moment asked about is drawn UNIFORMLY INSIDE the bar rather than taken
    at the bar's open stamp, because a bar does not say when in itself the
    trade happened and its open is not a neutral guess.

    MEASURED, which is why: asking at the open stamp put every question about
    the first bar of the session at 09:30:00, twelve milliseconds after the
    bell, where the book has not refilled after the opening cross. Those 156
    quotes came back with a 22.5-cent median -- 17.4 basis points against 1.4
    for the rest of the day -- and it is real, not an artefact: the quote
    genuinely is that wide in the first instants. It is simply not the moment
    our trades transacted in, and 13.6% of all exits land on that bar. By 09:35
    the same names quote at 3 bps.

    A uniform draw is unbiased for a fill equally likely anywhere in the bar.
    That is not exactly our fill either -- a fill happens where price reached
    the limit, which is not independent of how wide the book is at the time --
    so this measures the bar our trades were in, not the instant they paid.
    The open-of-bar reading stands as the pessimistic bound beside it.
    """
    from numpy.random import default_rng

    minutes = MINUTES_PER_BAR if bar_minutes is None else bar_minutes
    rng = default_rng(SAMPLE["seed"] if seed is None else seed)
    rows = []
    for position, trade in sample.iterrows():
        for leg, (stamp, price) in LEGS.items():
            bar_open = trade[stamp]
            if pd.isna(bar_open) or pd.isna(trade[price]):
                continue
            # Half-open, so the draw can never land in the next bar.
            offset = float(rng.uniform(0, minutes * SECONDS_PER_MINUTE))
            rows.append({"trade": position, "symbol": trade["symbol"], "leg": leg,
                         "bar_open": bar_open, "offset_seconds": offset,
                         "when": bar_open + pd.Timedelta(seconds=offset),
                         "price": float(trade[price]),
                         "direction": trade["direction"], "outcome": trade["outcome"]})
    return pd.DataFrame(rows)


def measure(legs, fetch, sleep=time.sleep, attempts=None, wait=None, report_every=100):
    """Ask for each quote, and say plainly which ones could not be read.

    A failure is recorded as a row with a reason, not dropped: a sample that
    silently loses its hardest cases measures the easy ones.
    """
    attempts = SAMPLE["max_attempts"] if attempts is None else attempts
    wait = SAMPLE["retry_wait_seconds"] if wait is None else wait
    answers = []
    for count, leg in enumerate(legs.to_dict("records"), start=1):
        quote, why = None, "no quote in the window"
        for attempt in range(attempts):
            try:
                quote = fetch(leg["symbol"], leg["when"])
            except Exception as error:                       # noqa: BLE001
                why = f"{type(error).__name__}: {error}"
                if attempt + 1 < attempts:
                    sleep(wait)
                continue
            break
        row = dict(leg)
        if quote:
            row.update({field: quote.get(field) for field in MEASURED})
            row["quoted_at"] = quote.get("as_of")
            # Against the quote's OWN midpoint, never the bar price: our bars are
            # split AND dividend adjusted and the quote is raw, so the two are
            # different prices for the same share. See describe().
            row["why_missing"] = implausible(quote.get("spread"), quote.get("mid"), leg["when"])
        else:
            row.update({field: None for field in MEASURED})
            row["quoted_at"] = None
            row["why_missing"] = why
        answers.append(row)
        if count % report_every == 0:
            log.info(f"{count}/{len(legs)} quotes")
    return pd.DataFrame(answers)


def describe(measured):
    """The distribution, in the two units that disagree about it.

    Cents and basis points are both reported because the whole argument for
    replacing a flat rate is that a spread is roughly constant in one of them
    and therefore cannot be constant in the other.
    """
    good = measured[measured["why_missing"].isna() & measured["spread"].notna()].copy()
    if good.empty:
        return None
    # Everything derived from the quote is derived from the QUOTE. The bar
    # price cannot be used for this: the cached bars are adjusted for splits
    # AND dividends while a quote is raw, so for any name that has split or
    # paid a dividend since, the two are different prices for the same share.
    # MEASURED: 448 of 1,999 sampled quotes -- 22% -- had a bar price and a
    # quote midpoint more than 10% apart, ABBV at 112.38 against 133.34 among
    # them. Dividing a raw spread by an adjusted price overstated the cost of
    # every dividend payer in the sample.
    good["bps"] = [bps(spread, mid) for spread, mid in zip(good["spread"], good["mid"])]
    good["half_spread_bps"] = good["bps"] / 2
    good["adjustment_ratio"] = good["price"] / good["mid"]
    good["tick"] = [tick_floor(mid, when) for mid, when in zip(good["mid"], good["when"])]
    good["ticks_wide"] = good["spread"] / good["tick"]
    # Bucketed by the BAR, not by the instant drawn inside it, so the table
    # still lines up with the bars the strategy actually trades.
    good["minute"] = pd.to_datetime(good["bar_open"], utc=True).dt.tz_convert("America/New_York")
    good["hour"] = good["minute"].dt.strftime("%H:%M")
    return good


def spread_table(good, bootstraps=400, seed=None):
    """The measurement, reduced to what a cost model can be handed.

    Per SYMBOL, in basis points, and not pooled: the spread of SPY is 0.22 bps
    and of LIN 5.75, a factor of twenty-six, so any single number is wrong for
    half the universe. MEASURED on a split half of the sample, mean absolute
    error against the other half: 1.94 bps for one number everywhere, 1.31 for
    a per-symbol rate, 1.20 once the opening is separated. The same test is why
    the rate is in basis points with a TICK FLOOR under it rather than in cents
    -- for a name pinned at one tick the cents are constant and the rate is
    not, and for a name wide enough to be unconstrained it is the other way
    round, so the floor picks whichever binds.

    It predicts an AVERAGE well and a single trade badly: the mean error is
    1.20 bps against a median spread of 1.78. That is the right way round for
    what it is for, but it is not a quote.
    """
    from numpy.random import default_rng

    rng = default_rng(SAMPLE["seed"] if seed is None else seed)
    good = good.copy()
    good["bucket"] = [opening_bucket(bar) for bar in good["bar_open"]]
    rest = good[good["bucket"] == REST]["bps"].median()
    table = {"by_symbol": {}, "opening": {}, "pooled_bps": float(good["bps"].median())}
    for bucket in ("first", "early", REST):
        part = good[good["bucket"] == bucket]
        table["opening"][bucket] = {
            "multiple": round(float(part["bps"].median() / rest), 3) if len(part) else 1.0,
            "n": int(len(part))}
    for symbol, part in good.groupby("symbol"):
        values = part["bps"].to_numpy()
        spread_of_medians = [float(pd.Series(rng.choice(values, len(values))).median())
                             for _ in range(bootstraps)]
        table["by_symbol"][symbol] = {
            "bps": round(float(pd.Series(values).median()), 4),
            "n": int(len(values)),
            "bootstrap_se": round(float(pd.Series(spread_of_medians).std()), 4)}
    return table


def _table(frame, by, label):
    if frame is None or frame.empty:
        return
    grouped = frame.groupby(by, observed=True)
    log.info("")
    log.info(f"{label:>14}{'n':>7}{'spread c':>10}{'p90 c':>8}{'bps':>8}{'p90 bps':>9}{'ticks':>8}")
    log.info("-" * 70)
    for key, part in grouped:
        log.info(f"{str(key):>14}{len(part):>7}{100 * part['spread'].median():>10.2f}"
                 f"{100 * part['spread'].quantile(0.9):>8.2f}{part['bps'].median():>8.2f}"
                 f"{part['bps'].quantile(0.9):>9.2f}{part['ticks_wide'].median():>8.2f}")


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="Measure the spread our own signals traded at.")
    parser.add_argument("--draws", type=int, default=SAMPLE["draws"])
    parser.add_argument("--seed", type=int, default=SAMPLE["seed"])
    parser.add_argument("--out", default=None)
    parser.add_argument("--read", default=None, metavar="PARQUET",
                        help="describe a measurement already taken, instead of taking one")
    parser.add_argument("--table", nargs="?", const=SAMPLE["table"], default=None,
                        help="also write the reduced table a cost model is handed")
    arguments = parser.parse_args()
    setup_logging()

    if arguments.read:
        measured = pd.read_parquet(arguments.read)
        log.info(f"describing {len(measured):,} quotes already measured in {arguments.read}")
        return _report(measured, arguments, taken=False)

    signals = filled_signals()
    if signals is None:
        log.error(f"No swept signals in {SWEEP_DIR}. Run the sweep first.")
        return 1
    sample = draw(signals, arguments.draws, arguments.seed)
    legs = legs_of(sample)
    log.info(f"{len(signals):,} filled signals; drawing {len(sample):,}, "
             f"which is {len(legs):,} quotes to ask for.")

    from data.quotes import data_client, quote_at

    client = data_client()
    started = time.time()
    measured = measure(legs, lambda symbol, when: quote_at(symbol, when, client=client))
    log.info(f"asked for {len(measured):,} quotes in {time.time() - started:,.0f}s")

    return _report(measured, arguments, taken=True)


def _report(measured, arguments, taken):
    import json

    missing = measured["why_missing"].notna().sum()
    log.info(f"{len(measured) - missing:,} read, {missing:,} not -- "
             f"{100 * missing / max(len(measured), 1):.1f}% missing")
    if missing:
        for why, count in measured["why_missing"].value_counts().head().items():
            log.info(f"    {count:>6}  {why}")

    good = describe(measured)
    if good is None:
        log.error("Nothing measurable came back.")
        return 1
    log.info("")
    log.info(f"POOLED: median spread {100 * good['spread'].median():.2f}c "
             f"= {good['bps'].median():.2f} bps; "
             f"half-spread {good['half_spread_bps'].median():.2f} bps "
             f"against the 1.0 bps that used to be assumed for every name.")
    _table(good, "leg", "leg")
    _table(good, pd.cut(good["mid"], [0, 25, 50, 100, 200, 400, 1e6]), "price")
    _table(good, "hour", "time (ET)")
    _table(good, good["when"] >= pd.Timestamp(CONFIG["backtest"]["costs"]["tick"]["half_penny_from"],
                                              tz="UTC"), "half-penny era")
    _table(good, "symbol", "symbol")

    stamp = pd.Timestamp.now("UTC").strftime("%Y%m%dT%H%M%SZ")
    log.info("")
    if taken:
        out = Path(arguments.out) if arguments.out else (
            project_path(SAMPLE["output_dir"]) / f"spread_sample_{stamp}.parquet")
        out.parent.mkdir(parents=True, exist_ok=True)
        measured.to_parquet(out, index=False)
        log.info(f"written: {out}")
    if arguments.table:
        table = spread_table(good, seed=arguments.seed)
        table["measured"] = {
            "on": stamp, "quotes": int(len(good)),
            "source": str(arguments.read or (arguments.out or f"spread_sample_{stamp}.parquet")),
            "draws": int(arguments.draws), "seed": int(arguments.seed)}
        where = project_path(arguments.table)
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_text(json.dumps(table, indent=2, sort_keys=True) + "\n")
        log.info(f"table:   {where}  ({len(table['by_symbol'])} symbols)")
        for bucket, what in sorted(table["opening"].items()):
            log.info(f"    {bucket:>6}  x{what['multiple']:.2f}  (n={what['n']})")
    return 0


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "spread_sample")
