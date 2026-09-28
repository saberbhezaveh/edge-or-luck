"""Does anything at all separate the winners from the losers?

    python analysis/sweep_report.py

The sweep produced 7,898 trades whose mean gross R is -0.012 with a standard
error of 0.012. That is a coin. Before any weight or threshold is touched, this
module asks the only question worth asking first: is there *any* variable in
what we already record that tells the good trades from the bad ones? If nothing
does, the entry engine is noise and no amount of tuning will fix it. If
something does, that is where to look -- and it still has to survive
out-of-sample before anyone believes it.

This file is deliberately more careful than its size suggests, because looking
for a pattern in 7,898 trades is exactly how a losing system gets built. Four
guards:

**Gross R, never net.** Costs are charged per share while R is measured against
the stop, so cost-in-R is mechanically larger when the stop is tighter. Any
variable correlated with stop width would look predictive of *net* R while
predicting nothing but the cost. Net R is reported beside it for context and is
never the thing tested.

**Clustered by symbol.** The trades are not independent: they overlap in time,
and the universe holds sector ETFs together with their own members. Treating
7,898 overlapping trades as 7,898 observations inflates every t-statistic. So
each effect is computed per symbol first and then tested across the 31 symbols,
which is the honest unit here. Both numbers are printed, and the naive one is
labelled as the wrong one.

**Every comparison is counted.** Testing enough splits guarantees a "finding" at
p < 0.05. The report prints how many comparisons it made and how many results
that many comparisons would be expected to throw up by chance alone, so a
reader can see whether the harvest beats the noise floor.

**Nothing here is a conclusion.** Anything found is marked UNCONFIRMED. It is a
hypothesis to be tested on data this analysis never saw, which is the next task
in the plan and not this one.
"""
import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np                                            # noqa: E402
import pandas as pd                                           # noqa: E402

from analysis.backtest_sweep import SWEEP_DIR                 # noqa: E402
from analysis.out_of_sample import in_sample                  # noqa: E402
from core.config import CONFIG                                # noqa: E402

log = logging.getLogger("analysis.sweep_report")

PERCENT = 100.0
EASTERN = "America/New_York"

READING = CONFIG["sweep_report"]
OUT_OF_SAMPLE = CONFIG["backtest"]["out_of_sample"]
MIN_GROUP = READING["min_trades_per_level"]
MIN_CLUSTERS = READING["min_symbols_per_level"]
QUANTILES = READING["quantiles"]
NOISE_LEVEL = READING["noise_level"]
WEAK_SIGNAL = READING["weak_signal"]
SURVIVES = READING["surviving_t"]
DUPLICATE_SHARE = READING["duplicate_share"]
SPY_AVERAGE_DAYS = READING["spy_average_days"]
FEWEST_FOR_A_SHAPE = 3    # two points are a line; a shape needs a third
HALVES = 2                # earlier and later, the cheapest stability check there is


def load(folder=None, include_held_out=False):
    """Every swept signal this analysis is allowed to see.

    In-sample by default, and the default is the point: a loader that quietly
    handed back the held-out window would spend it within a week and nobody
    would notice. `include_held_out=True` exists for the sealing machinery
    itself and for tests, not for analysis.
    """
    folder = Path(folder) if folder else SWEEP_DIR
    files = sorted(folder.glob("*.parquet"))
    if not files:
        return None
    frame = pd.concat([pd.read_parquet(path) for path in files], ignore_index=True)
    if not include_held_out:
        frame = in_sample(frame).reset_index(drop=True)
        if frame.empty:
            return None
    frame["filled"] = frame["outcome"] != "NO_FILL"
    risk = (frame["signal_entry"] - frame["stop_loss"]).abs()
    frame["risk_per_share"] = risk
    frame["risk_pct"] = PERCENT * risk / frame["signal_entry"]
    # Gross, because net mixes the trade's result with the cost of having made it.
    frame["gross_r"] = frame["gross_pnl_per_share"] / risk
    frame["cost_r"] = frame["estimated_costs_per_share"] / risk
    eastern = frame["entry_timestamp"].dt.tz_convert(EASTERN)
    frame["hour"] = eastern.dt.hour
    frame["date"] = eastern.dt.date
    return frame


def cluster_test(frame, value="gross_r", by="symbol"):
    """Mean of `value`, tested across clusters rather than across rows.

    The rows overlap in time and across correlated names, so the number that
    matters is how many *symbols* agree, not how many trades there are. Returns
    the naive figures too, labelled, because the gap between them is the point.
    """
    rows = frame[value].dropna()
    if rows.empty:
        return None
    means = frame.groupby(by, observed=True)[value].mean().dropna()
    clusters = len(means)
    spread = means.std(ddof=1) if clusters > 1 else np.nan
    error = spread / np.sqrt(clusters) if clusters > 1 and spread > 0 else np.nan
    # No spread is not infinite confidence, it is a sample that cannot say how
    # sure it is -- most often a contrived one. Undefined, not overwhelming.
    naive_spread = rows.std(ddof=1) if len(rows) > 1 else np.nan
    return {
        "n": int(len(rows)),
        "mean": float(rows.mean()),
        "naive_t": (float(rows.mean() / (naive_spread / np.sqrt(len(rows))))
                    if naive_spread and naive_spread > 0 else np.nan),
        "clusters": int(clusters),
        "cluster_mean": float(means.mean()),
        "cluster_t": float(means.mean() / error) if error and error > 0 else np.nan,
        "clusters_positive": int((means > 0).sum()),
    }


def by_level(frame, column, value="gross_r", min_group=MIN_GROUP):
    """One clustered test per level of `column`, plus the spread between levels."""
    rows = []
    for level, part in frame.groupby(column, observed=True, dropna=False):
        if len(part) < min_group:
            continue
        result = cluster_test(part, value=value)
        if result is None:
            continue
        rows.append({"level": level, **result})
    if not rows:
        return None
    return pd.DataFrame(rows).set_index("level")


def bands(frame, column, quantiles=QUANTILES):
    """`column` cut into equal-count bands, as an ordered category."""
    try:
        return pd.qcut(frame[column], quantiles, duplicates="drop")
    except (ValueError, TypeError):
        return None


def monotone(table):
    """Whether the level means rise or fall in order -- a real effect usually does."""
    means = table["cluster_mean"].to_numpy()
    if len(means) < FEWEST_FOR_A_SHAPE:
        return None
    steps = np.diff(means)
    return bool((steps > 0).all() or (steps < 0).all())


def spy_trend(frame, cache=None):
    """A declared proxy for the market's state, not the regime engine's answer.

    The sweep did not record what `analysis/market_regime.py` thought at each
    moment, and re-running it for 34,317 points would cost another afternoon.
    So this is SPY's own daily close against its 50-day average: a crude two-way
    label, honest about being crude. If it separates anything, the real regime
    engine is worth the re-run; if it does not, that is weak evidence either way.
    """
    from data.bar_cache import BarCache, CacheKey

    cache = cache or BarCache()
    daily, _ = cache.load(CacheKey("SPY", "1D", CONFIG["backtest"].get("sweep_feed", "sip"),
                                   CONFIG["backtest"].get("sweep_adjustment", "all")))
    if daily is None or daily.empty:
        return None
    average = daily["close"].rolling(SPY_AVERAGE_DAYS).mean()
    state = pd.Series(np.where(daily["close"] > average, "SPY_ABOVE_50D", "SPY_BELOW_50D"),
                      index=daily.index.tz_convert(EASTERN).date)
    state[average.isna().to_numpy()] = None
    state = state[~state.index.duplicated(keep="last")]
    # The label must come from a day that had already closed when the trade was taken.
    return frame["date"].map(state.shift(1).to_dict())


def halves(frame):
    """The trades split at the midpoint of the date range, earlier and later."""
    stamps = frame["entry_timestamp"]
    middle = stamps.min() + (stamps.max() - stamps.min()) / HALVES
    return frame[stamps <= middle], frame[stamps > middle]


def stability(frame, column, level):
    """The same level, measured separately on the first and second half of the history.

    This is NOT the out-of-sample test -- that is the next task, on data this
    analysis will never have seen. It is the cheapest possible sanity check: an
    effect that changes sign between the first year and the second was never an
    effect, and there is no reason to carry it forward and waste the real test
    on it.
    """
    part = frame[frame[column] == level] if not pd.isna(level) else frame[frame[column].isna()]
    early, late = halves(part)
    first = cluster_test(early)
    second = cluster_test(late)
    if first is None or second is None:
        return None
    agree = np.sign(first["cluster_mean"]) == np.sign(second["cluster_mean"])
    return {"early_n": first["n"], "early": first["cluster_mean"],
            "late_n": second["n"], "late": second["cluster_mean"], "same_sign": bool(agree)}


def findings(frame, named_tables, threshold=SURVIVES):
    """Every level that cleared the clustered bar, with its halves beside it."""
    found = []
    for column, table in named_tables:
        if table is None:
            continue
        for level, row in table.iterrows():
            if abs(row["cluster_t"]) < threshold or row["clusters"] < MIN_CLUSTERS:
                continue
            found.append({"column": column, "level": level, "n": int(row["n"]),
                          "gross_r": row["cluster_mean"], "t": row["cluster_t"],
                          **(stability(frame, column, level) or {})})
    return found


def counted(tables):
    """How many comparisons were made, and how many the noise alone would supply."""
    comparisons = sum(len(table) for table in tables if table is not None)
    return {"comparisons": comparisons,
            "expected_by_chance": comparisons * NOISE_LEVEL,
            "level": NOISE_LEVEL}


def overlapping(frame, first, second, share=DUPLICATE_SHARE):
    """Pairs of levels that are really the same trades wearing two names.

    Two bands that hold the same rows are one finding counted twice, which
    flatters the harvest against the noise floor. Reported rather than silently
    merged, because which name is the better description is a judgement.
    """
    pairs = []
    for left in frame[first].dropna().unique():
        rows = frame.index[frame[first] == left]
        for right in frame[second].dropna().unique():
            other = frame.index[frame[second] == right]
            if len(rows) == 0:
                continue
            common = len(rows.intersection(other)) / len(rows)
            if common >= share:
                pairs.append({"a": f"{first}={left}", "b": f"{second}={right}",
                              "shared_pct": PERCENT * common})
    return pairs


def crosstab(frame, rows_by, columns_by, value="gross_r", min_group=MIN_GROUP):
    """Every combination of two variables, each cell clustered by symbol.

    An effect that lives in only one cell of a two-way table is a different
    claim from one that holds everywhere, and the two are worth telling apart
    before either is carried to the out-of-sample test.
    """
    cells = []
    for (left, right), part in frame.groupby([rows_by, columns_by], observed=True, dropna=False):
        if len(part) < min_group:
            continue
        result = cluster_test(part, value=value)
        if result is not None:
            cells.append({rows_by: left, columns_by: right, **result})
    return pd.DataFrame(cells) if cells else None


def _print(name, table, note=""):
    if table is None:
        log.info(f"{name}: not enough trades to say anything")
        return
    log.info("")
    log.info(f"--- {name}{('  (' + note + ')') if note else ''}")
    log.info(f"{'level':>18} {'trades':>7} {'gross R':>9} {'naive t':>8} "
             f"{'symbols':>8} {'per-symbol R':>13} {'clustered t':>12} {'+ve':>5}")
    for level, row in table.iterrows():
        marker = "" if row["clusters"] >= MIN_CLUSTERS else "  (too few symbols)"
        log.info(f"{str(level):>18} {int(row['n']):>7,} {row['mean']:>+9.3f} {row['naive_t']:>+8.2f} "
                 f"{int(row['clusters']):>8} {row['cluster_mean']:>+13.3f} {row['cluster_t']:>+12.2f} "
                 f"{int(row['clusters_positive']):>3}/{int(row['clusters']):<2}{marker}")
    shape = monotone(table)
    if shape is not None:
        log.info(f"{'':>18} levels are {'in order' if shape else 'NOT in order'} "
                 f"— a real effect usually is")
    spread = table["cluster_mean"].max() - table["cluster_mean"].min()
    log.info(f"{'':>18} spread between best and worst level: {spread:.3f} R")


def report(frame):
    """Every candidate, one clustered test each, and an honest tally at the end."""
    trades = frame[frame["filled"]].copy()
    log.info("=" * 96)
    log.info(f"WHAT SEPARATES THE WINNERS FROM THE LOSERS?   "
             f"{len(frame):,} signals, {len(trades):,} trades, "
             f"{frame['symbol'].nunique()} symbols")
    log.info(f"{frame['entry_timestamp'].min():%Y-%m-%d} to {frame['entry_timestamp'].max():%Y-%m-%d}"
             f"  — IN SAMPLE ONLY; everything from {OUT_OF_SAMPLE['starts']} is sealed")
    log.info("=" * 96)

    overall = cluster_test(trades)
    log.info(f"Baseline gross R  {overall['mean']:+.4f}  (naive t {overall['naive_t']:+.2f}, "
             f"clustered t {overall['cluster_t']:+.2f}, {overall['clusters_positive']}"
             f"/{overall['clusters']} symbols positive)")
    log.info(f"Baseline net   R  {trades['r_multiple'].mean():+.4f}   "
             f"mean cost {trades['cost_r'].mean():.4f} R — tested on GROSS, never net")

    trades["mtf_band"] = bands(trades, "mtf_score")
    trades["risk_band"] = bands(trades, "risk_pct")
    trades["abs_mtf_band"] = bands(trades.assign(a=trades["mtf_score"].abs()), "a")
    regime = spy_trend(trades)
    if regime is not None:
        trades["spy_trend"] = regime

    # A two-way cut is not a different kind of analysis, so it is not given one:
    # it is another column, tested and counted exactly like the rest.
    trades["signal"] = np.where(trades["mtf_score"].abs() < WEAK_SIGNAL, "weak", "strong")
    trades["setup_signal"] = trades["setup"].fillna("(none)") + " | " + trades["signal"]
    trades["hour_signal"] = trades["hour"].astype(str) + "h | " + trades["signal"]

    candidates = [
        ("setup", "the strategy that fired", ""),
        ("direction", "LONG against SHORT", ""),
        ("confidence", "what the engine claimed about itself", ""),
        ("hour", "time of day, ET", ""),
        ("mtf_band", "multi-timeframe score, in five bands", "higher should be better"),
        ("abs_mtf_band", "conviction regardless of side", "stronger should be better"),
        ("risk_band", "stop width as % of price", "beware: this drives cost, hence gross only"),
        ("signal", "do the timeframes agree at all", f"|MTF| under {WEAK_SIGNAL} is the lowest measured band"),
        ("setup_signal", "setup crossed with agreement", "does the effect live in one cell?"),
        ("hour_signal", "hour crossed with agreement", "does the effect live in one cell?"),
    ]
    if regime is not None:
        candidates.append(("spy_trend", "SPY against its long average", "a declared proxy"))

    named = []
    for column, title, note in candidates:
        if column not in trades:
            continue
        table = by_level(trades, column, min_group=MIN_GROUP)
        named.append((column, table))
        _print(f"{column} — {title}", table, note)
    tables = [table for _, table in named]

    duplicates = overlapping(trades, "mtf_band", "abs_mtf_band")
    if duplicates:
        log.info("")
        log.info("--- the same trades under two names — one finding, not two:")
        for pair in duplicates:
            log.info(f"    {pair['a']}  and  {pair['b']}  share {pair['shared_pct']:.0f}% of their rows")

    log.info("")
    log.info("-" * 96)
    tally = counted(tables)
    log.info(f"Comparisons made: {tally['comparisons']}. At p<{tally['level']}, pure noise would be "
             f"expected to hand back about {tally['expected_by_chance']:.1f} of them looking "
             f"'significant'.")
    log.info(f"A clustered |t| above {SURVIVES:.0f} across {overall['clusters']} symbols is the "
             "bar here, and even that is a hypothesis, not a result.")

    survivors = findings(trades, named)
    log.info("")
    log.info("=" * 96)
    log.info(f"CLEARED THE BAR: {len(survivors)} of {tally['comparisons']} comparisons "
             f"(noise alone would give about {tally['expected_by_chance']:.1f})")
    log.info("=" * 96)
    log.info(f"{'where':>16} {'level':>20} {'trades':>7} {'gross R':>9} {'t':>6} "
             f"{'first half':>11} {'second half':>12}  verdict")
    for item in sorted(survivors, key=lambda row: -abs(row["t"])):
        same = item.get("same_sign")
        verdict = "UNCONFIRMED, stable in both halves" if same else \
                  "DISCARD — changes sign between halves" if same is False else "too thin to split"
        log.info(f"{item['column']:>16} {str(item['level']):>20} {item['n']:>7,} "
                 f"{item['gross_r']:>+9.3f} {item['t']:>+6.2f} "
                 f"{item.get('early', float('nan')):>+11.3f} {item.get('late', float('nan')):>+12.3f}"
                 f"  {verdict}")
    log.info("")
    log.info("Nothing above is a result. A level that held its sign across both halves is a "
             "HYPOTHESIS, to be tested once on data this analysis never saw — the out-of-sample "
             "task, which is next and is not this one. Acting on anything here before that is "
             "how a system that looks good on history loses money live.")
    return tables, survivors


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="What separates winning trades from losing ones.")
    parser.add_argument("--folder", default=None, help=f"sweep output; default {SWEEP_DIR}")
    arguments = parser.parse_args()
    setup_logging()

    frame = load(arguments.folder)
    if frame is None:
        log.error(f"no sweep files in {arguments.folder or SWEEP_DIR}. "
                  f"Run analysis/backtest_sweep.py first.")
        return
    report(frame)


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "sweep_report")
