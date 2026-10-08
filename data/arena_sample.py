"""Is a thinner universe payable? Measure its spread before deciding anything.

    python data/arena_sample.py                     # needs the network
    python data/arena_sample.py --read <parquet>    # describe a measurement already taken

Phase 8 task 4. `docs/arena.md` holds the pre-registration and the arithmetic
that settled half the question before this module existed:

**The tick floor is set by PRICE, not by liquidity.** A penny crossed on a $5
share is 20 basis points however deep the book is, against the 1.78 bps we pay
now -- so `[risk.liquidity].min_price = 5.0` admits names that cannot be better
than eleven times as expensive before depth is even asked about.

**And what that costs depends on the holding horizon.** On the 36bps intraday
stop task 2 measured, a 5bps name costs 0.139 R a round trip, which is nearly
four times the whole gross R interval this project has ever produced: a thinner
arena is unpayable at two hours by arithmetic. On the 921bps daily stop the
break-even round trip is about 48bps, because that is where cost equals task 1's
entire required edge.

So what the download is for is the one thing no arithmetic gives: **for names in
each band of dollar volume, how far above their own tick floor does the book
actually sit?**

NO NAME IS CHOSEN HERE. A hand-picked basket of thin names would be the purest
cherry-pick available in this project, so the frame is a random, seeded sample of
the broker's tradable list, stratified AFTERWARDS by dollar volume. The output is
a curve against size, not a verdict on one list.

The measurement method is `data/spread_sample.py`'s, reused rather than rewritten
-- `measure`, `describe` and `spread_table` all take their input as frames, so
the moment is still drawn uniformly inside a 5Min bar and the basis points still
come from the quote's own midpoint. ONE difference, and it is the point of the
task: phase 7 drew from our own filled signals because "the cost that matters is
the one paid where the rules actually fire". There are no signals in a universe
we do not trade, so this draws a grid -- which that same docstring says "would
measure the universe".

Two biases, stated here rather than discovered later: the asset list is TODAY'S,
so delisted names are absent and these spreads are optimistic; and the tradable
list holds trusts, ADRs and shells beside operating companies, which are part of
the real arena and are kept, with each band's composition printed.

The network is the whole point, so it runs on the machine with one. Everything
done with the answers takes the fetcher or the client as an argument, so the
arithmetic is testable with no network at all.
"""
import argparse
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.costs import bps, tick_floor                          # noqa: E402
from core.config import CONFIG, project_path                        # noqa: E402
from data.spread_sample import describe, measure                    # noqa: E402

log = logging.getLogger("data.arena_sample")

ARENA = CONFIG["arena"]
BANDS = tuple(ARENA["volume_bands"])
MILLION = 1_000_000
BASIS_POINTS = 10_000
HALVES = 2
SECONDS_PER_MINUTE = 60
MINUTES_PER_BAR = 5             # the bar the measurement method is defined on
SESSIONS_FOR_A_RANGE = 14       # ATR14, the same window the stop geometry uses
SESSIONS_PER_YEAR = 252         # definitional: the market's own year
DAYS_PER_YEAR = 365             # definitional
CALENDAR_MARGIN = 1.15          # headroom so a holiday-heavy window still fills
OUT_DIR = "logs/backtests"


STOCK, FUND, PREFERRED = "stock", "fund", "preferred"
NOT_TRADED = ("warrant", "right", "unit")
# Suffixes the exchanges publish, so these are facts about ticker SYNTAX: a
# five-letter Nasdaq symbol ending W is a warrant, R a right, U a unit, and the
# NYSE spells the same things after a dot.
DOTTED = {".WS": "warrant", ".RT": "right", ".U": "unit"}
FIFTH_LETTER = {"W": "warrant", "R": "right", "U": "unit"}
TICKER_LENGTH = 5
# A fund, on the other hand, can only be recognised from its NAME, which is a
# guard tied to a phrasing and therefore the kind this project has learned
# needs re-fixing. It is PROVISIONAL, and the damage it can do is bounded by
# reporting every band split by kind: a misclassified name is then visible
# rather than averaged into a number that describes neither instrument.
# " shares" is NOT one of them, and run 3 is why: it matched "Logitech
# International S.A. Ordinary Shares" and "SKK Holdings Limited Class A Ordinary
# Shares", two operating companies, and put them in the fund column. "Ordinary
# Shares", "Common Shares" and "Class A Shares" are how an operating company is
# named; a fund says ETF, Fund or Trust somewhere, or names its issuer.
# KNOWN AND NOT FIXED: "trust" will catch a REIT named "... Realty Trust". No
# such name appeared in run 3's 77, so there is no evidence to narrow it on, and
# narrowing it on a guess is how the last three of these started.
FUND_WORDS = ("etf", " fund", "index fund", "trust", "portfolio",
              "etn", "index tr", "ishares", "spdr", "invesco", "vanguard",
              "graniteshares",
              # Issuer names that appear with no "etf" anywhere after them:
              # "ProShares UltraPro Short QQQ" is a fund and reads as a stock
              # without this line. Only issuers with no operating-company
              # namesake are listed -- "schwab" is deliberately absent, because
              # SCHW is a bank.
              "proshares", "direxion", "wisdomtree", "xtrackers", "global x")
PREFERRED_WORDS = ("preferred", "pfd", "depositary")
# An AMERICAN DEPOSITARY share is the common stock of a foreign company wearing a
# US wrapper, and "depositary" above caught every one of them: BHP, Sea Limited
# and Futu all sat in run 3's preferred column. US "depositary shares" really are
# the preferred-stock usage, so the word stays -- the American ones are named
# first and separately.
ADR_WORDS = ("american depositary",)


def kind_of(symbol, name=""):
    """Which instrument this is: stock, fund, preferred, or one we never trade.

    The reason it matters, measured on 2026-10-08 and the whole point of the
    re-run: a thin ETF's spread is held tight by arbitrage against its basket
    and a thin stock's is not. Over names under $20M a day the fund median came
    back at 14.67bps against the stock median's 51.70 -- three and a half times
    -- so averaging them produced a band figure that described neither.
    """
    symbol, text = str(symbol).upper(), str(name or "").lower()
    for suffix, kind in DOTTED.items():
        if symbol.endswith(suffix):
            return kind
    if "." in symbol and symbol.split(".")[-1].startswith("PR"):
        return PREFERRED
    if any(word in text for word in ADR_WORDS):
        return STOCK
    # FUND BEFORE PREFERRED, and run 3 is why: "Invesco Preferred ETF", "Global X
    # U.S. Preferred ETF" and "Fidelity Preferred Securities & Income ETF" are
    # funds, and with preferred tested first all three read as preferred stock.
    # Three of the twelve rows in run 3's preferred column were preferred-stock
    # ETFs, which is an ETF's spread reported as a preferred's.
    if any(word in text for word in FUND_WORDS):
        return FUND
    if any(word in text for word in PREFERRED_WORDS):
        return PREFERRED
    if len(symbol) == TICKER_LENGTH and symbol.isalpha():
        kind = FIFTH_LETTER.get(symbol[-1])
        if kind:
            return kind
    return STOCK


def eligible(assets):
    """The broker's tradable US equities, typed, from rows it already returned.

    Takes rows rather than fetching them so the filter is testable. A row whose
    class or status cannot be read is DROPPED rather than kept on a guess: a
    sample is allowed to be smaller than hoped and not allowed to be wrong.

    Warrants, rights and units are dropped too, for a different reason: they are
    not instruments this system would ever send an order for, so their spreads
    describe an arena that is not on offer. Funds and preferreds ARE kept --
    our own universe is fifteen index products beside sixteen single names --
    and they are kept SEPARATELY, never pooled with the stocks.
    """
    rows = []
    for asset in assets:
        get = (asset.get if isinstance(asset, dict)
               else lambda name, default=None: getattr(asset, name, default))
        symbol = str(get("symbol") or "").upper()
        if not symbol or not get("tradable"):
            continue
        if str(get("status") or "").lower() not in ("active", "assetstatus.active"):
            continue
        if "us_equity" not in str(get("asset_class") or "").lower():
            continue
        kind = kind_of(symbol, get("name"))
        if kind in NOT_TRADED:
            continue
        rows.append({"symbol": symbol, "kind": kind,
                     "name": str(get("name") or ""),
                     "exchange": str(get("exchange") or ""),
                     "shortable": bool(get("shortable")),
                     "marginable": bool(get("marginable"))})
    return pd.DataFrame(rows).drop_duplicates("symbol").reset_index(drop=True)


def candidates(assets, count=None, seed=None):
    """A random, seeded draw from the eligible list. Nothing is chosen by name."""
    frame = eligible(assets)
    count = ARENA["candidates"] if count is None else count
    seed = ARENA["seed"] if seed is None else seed
    if frame.empty:
        return frame
    if count >= len(frame):
        return frame.sort_values("symbol").reset_index(drop=True)
    return (frame.sample(n=count, random_state=seed)
            .sort_values("symbol").reset_index(drop=True))


def liquidity(daily_bars, sessions=None):
    """Median dollar volume, last price and the range an ATR-style stop would use.

    Takes a dict of {symbol: daily frame} so the fetch is the caller's problem.
    The MEDIAN, not the mean: one headline day must not make a thin name look
    liquid, which is the same reason `[risk.liquidity]` reads the median.
    """
    sessions = ARENA["history_sessions"] if sessions is None else sessions
    rows = []
    for symbol, bars in sorted(daily_bars.items()):
        if bars is None or bars.empty:
            continue
        tail = bars.tail(sessions)
        if len(tail) < SESSIONS_FOR_A_RANGE:
            continue
        price = float(tail["close"].iloc[-1])
        if not price > 0:
            continue
        dollars = (tail["close"] * tail["volume"]).median()
        spread_of_range = ((tail["high"] - tail["low"]) / tail["close"]
                           ).tail(SESSIONS_FOR_A_RANGE).mean()
        rows.append({"symbol": symbol, "price": price,
                     "dollar_volume": float(dollars), "sessions": len(tail),
                     "daily_range_bps": float(spread_of_range * BASIS_POINTS),
                     "tick_floor_bps": BASIS_POINTS * tick_floor(price) / price})
    return pd.DataFrame(rows)


def _key_values(key):
    """A groupby key as a tuple, whatever shape the library hands back.

    `groupby(["band"])` yields ONE-element tuples in current pandas and bare
    scalars in older ones, so `isinstance(key, tuple)` is not the question it
    looks like -- it was True for a single key and `key[1]` raised IndexError
    from inside a loop that read fine. The fact is how many keys were asked
    for, and this reads that instead of guessing from the shape.
    """
    return key if isinstance(key, tuple) else (key,)


def banded(frame, bands=BANDS):
    """Each name's dollar-volume band, as a lower bound in millions."""
    if frame.empty:
        return frame.assign(band=pd.Series(dtype=float))
    edges = sorted(bands, reverse=True)
    def band_of(dollars):
        for edge in edges:
            if dollars >= edge * MILLION:
                return float(edge)
        return float(edges[-1])
    return frame.assign(band=[band_of(value) for value in frame["dollar_volume"]])


def typed(readings, drawn):
    """Carry each name's instrument kind across from the sampling frame.

    THE BUG THIS EXISTS TO MAKE IMPOSSIBLE. Run 2's whole purpose was to split
    the bands by instrument, and it reported thirty-six names of which every
    single one read "stock" -- EFA and SQQQ among them -- because `liquidity`
    builds its rows from the bar dict's KEYS and so dropped the `kind` column
    `eligible` had already worked out. Nothing raised: `to_measure` fell back to
    a band-only draw and `grid_legs` defaulted the label to STOCK, so the run
    shipped the exact pooling flaw it was built to remove, wearing the word
    "stock". A missing kind is an exception from here on, never a default.
    """
    if readings is None or readings.empty:
        return readings
    if drawn is None or "kind" not in drawn:
        raise ValueError("the sampling frame carries no instrument kind to join")
    columns = [column for column in ("symbol", "kind", "name") if column in drawn]
    joined = readings.merge(drawn[columns].drop_duplicates("symbol"),
                            on="symbol", how="left")
    unknown = joined["kind"].isna()
    if unknown.any():
        raise ValueError("no instrument kind for "
                         f"{sorted(joined.loc[unknown, 'symbol'])[:5]}")
    return joined


def to_measure(frame, per_band=None, seed=None):
    """A few names per band, drawn at random inside the band rather than picked.

    Fewer names per band than a basket would hold, on purpose: the answer wanted
    is a curve against size, and spending the quote budget on breadth across
    bands beats spending it on depth inside one.
    """
    per_band = ARENA["names_per_band"] if per_band is None else per_band
    seed = ARENA["seed"] if seed is None else seed
    if frame.empty:
        return frame
    # Per band AND per kind. Pooling them was the flaw the first run exposed in
    # its own sample: the thinnest bands came back mostly funds, whose spreads
    # arbitrage holds tight, and the band median then described neither a fund
    # nor a stock.
    if "kind" not in frame:
        raise ValueError("the draw is per band AND per kind; a frame with no "
                         "instrument kind gets a band-only draw, which is what "
                         "run 2 shipped")
    keys = ["band", "kind"]
    chosen = []
    for key, part in banded(frame).groupby(keys):
        band = _key_values(key)[0]
        take = min(per_band, len(part))
        chosen.append(part.sample(n=take, random_state=seed + int(band)))
    return pd.concat(chosen).sort_values(["band", "kind", "symbol"],
                                         ascending=[False, True, True]) \
        .reset_index(drop=True)


def sessions_from(daily_index, count, seed=None):
    """Random trading days, taken from a real daily index rather than a guess."""
    generator = np.random.default_rng(ARENA["seed"] if seed is None else seed)
    days = pd.DatetimeIndex(daily_index)
    if len(days) == 0 or count <= 0:
        return pd.DatetimeIndex([])
    picks = generator.choice(len(days), size=min(count, len(days)), replace=False)
    return days[sorted(picks)]


def grid_legs(frame, session_days, per_symbol=None, seed=None, bar_minutes=MINUTES_PER_BAR):
    """One row per quote to ask for: a random RTH 5Min bar, a uniform draw inside it.

    The same convention as `spread_sample.legs_of`, for the same measured reason:
    asking at a bar's open stamp puts every question about the first bar at
    09:30:00, twelve milliseconds after the bell, where the book has not refilled
    -- 17.4bps against 1.4 for the rest of the day. A uniform draw inside the bar
    is unbiased for a moment equally likely anywhere in it.

    The session's own bounds come from the market calendar, so a half day closes
    at 13:00 and no draw lands after the bell.
    """
    from data.multi_timeframe import _session_bounds_utc

    per_symbol = ARENA["per_symbol_quotes"] if per_symbol is None else per_symbol
    generator = np.random.default_rng(ARENA["seed"] if seed is None else seed)
    days = pd.DatetimeIndex(session_days)
    if frame.empty or len(days) == 0:
        return pd.DataFrame()
    if "kind" not in frame:
        raise ValueError("every quote carries its own instrument kind; defaulting "
                         "it is how run 2 stamped thirty-six names 'stock'")
    opens, closes = _session_bounds_utc(days)
    usable = [(open_at, close_at) for open_at, close_at in zip(opens, closes)
              if not pd.isna(open_at) and not pd.isna(close_at)]
    if not usable:
        return pd.DataFrame()
    rows = []
    for name in frame.itertuples():
        for _ in range(per_symbol):
            open_at, close_at = usable[int(generator.integers(len(usable)))]
            bars = max(1, int((close_at - open_at).total_seconds()
                              // (bar_minutes * SECONDS_PER_MINUTE)))
            bar_open = open_at + pd.Timedelta(minutes=bar_minutes
                                              * int(generator.integers(bars)))
            offset = float(generator.uniform(0, bar_minutes * SECONDS_PER_MINUTE))
            rows.append({"trade": len(rows), "symbol": name.symbol, "leg": "grid",
                         "bar_open": bar_open, "offset_seconds": offset,
                         "when": bar_open + pd.Timedelta(seconds=offset),
                         # No bar price exists for a grid, so the name's last
                         # close stands in -- used only for the adjustment ratio,
                         # never for the basis points, which come from the mid.
                         "price": float(name.price),
                         "direction": "NONE", "outcome": "NONE",
                         "band": float(getattr(name, "band", float("nan"))),
                         "kind": str(name.kind),
                         "dollar_volume": float(name.dollar_volume)})
    return pd.DataFrame(rows)


def per_name(good):
    """Each measured name's own round trip, and how far above its tick it sits."""
    if good is None or good.empty:
        return pd.DataFrame()
    if "kind" not in good:
        raise ValueError("these measured quotes carry no instrument kind, so no "
                         "band of them can be split by one")
    rows = []
    for symbol, part in good.groupby("symbol"):
        median_bps = float(part["bps"].median())
        mid = float(part["mid"].median())
        # The DATE matters and this call used not to pass it, so one printed
        # table compared a spread against two different floors: `describe` sets
        # `ticks_wide` from the dated tick and this set `above_the_floor` from
        # the undated penny, which is why every at-the-floor name in run 3 read
        # "2.0 ticks" and "1.00x floor" at the same time. The stamp-versus-date
        # family again, and the sixth of them.
        when = pd.Timestamp(part["when"].min()) if "when" in part else None
        floor = BASIS_POINTS * tick_floor(mid, when) / mid if mid > 0 else float("nan")
        rows.append({"symbol": symbol, "quotes": len(part),
                     "band": float(part["band"].iloc[0]),
                     "kind": str(part["kind"].iloc[0]),
                     "dollar_volume": float(part["dollar_volume"].iloc[0]),
                     "mid": mid, "round_trip_bps": median_bps,
                     "tick_floor_bps": floor,
                     "above_the_floor": median_bps / floor if floor else float("nan"),
                     "ticks_wide": float(part["ticks_wide"].median())})
    return pd.DataFrame(rows).sort_values(["band", "round_trip_bps"],
                                          ascending=[False, True]).reset_index(drop=True)


def payable(names):
    """Cost in R at both stop geometries, and a verdict per band.

    The verdict is per HORIZON because that is what the arithmetic says decides
    it. A cost is affordable when it takes less than `affordable_share` of the
    required edge; at the break-even round trip it takes all of it, which is the
    same as having no edge.
    """
    if names is None or names.empty:
        return pd.DataFrame()
    budget = ARENA["required_edge_bps"] * ARENA["affordable_share"]
    keys = ["band", "kind"] if "kind" in names else ["band"]
    rows = []
    for key, part in names.groupby(keys):
        values = _key_values(key)
        median_bps = float(part["round_trip_bps"].median())
        rows.append({
            "band": float(values[0]),
            "kind": (values[1] if len(values) > 1 else STOCK),
            "names": len(part),
            "round_trip_bps": median_bps,
            "cost_r_intraday": median_bps / ARENA["intraday_stop_bps"],
            "cost_r_daily": median_bps / ARENA["daily_stop_bps"],
            "share_of_edge": median_bps / ARENA["required_edge_bps"],
            "payable_intraday": False,          # settled by arithmetic; see below
            # Two thresholds, because they answer two questions: BREAK-EVEN is
            # where cost equals the whole required edge, which is the same as
            # having no edge; AFFORDABLE is a tenth of it, which is the most a
            # cost should be allowed to take.
            "break_even_daily": bool(median_bps <= ARENA["required_edge_bps"]),
            "payable_daily": bool(median_bps <= budget),
        })
    table = pd.DataFrame(rows).sort_values(["band", "kind"], ascending=[False, True]) \
        .reset_index(drop=True)
    # Not a measurement and not a judgement call: on a 36bps stop even the
    # tightest name we have ever measured costs 0.049 R, and the whole gross R
    # interval this project has produced is [-0.019, +0.037]. No band can be
    # payable at that horizon, so the column is False by construction and says so
    # rather than inviting the reader to hope.
    return table


def explains(names):
    """Price against dollar volume, as a predictor of the spread. Pre-registered P5.

    In logs, standardised, so the two coefficients are comparable. The tick
    floor's own signature is a price coefficient near -1: double the price and
    the same penny is half the basis points.
    """
    if names is None or len(names) < 2 + 1:
        return None
    frame = names[(names["mid"] > 0) & (names["dollar_volume"] > 0)
                  & (names["round_trip_bps"] > 0)]
    if len(frame) < 2 + 1:
        return None
    outcome = np.log(frame["round_trip_bps"].to_numpy())
    columns = {"log_price": np.log(frame["mid"].to_numpy()),
               "log_dollar_volume": np.log(frame["dollar_volume"].to_numpy())}
    design = np.column_stack([np.ones(len(frame))]
                             + [(value - value.mean()) / value.std(ddof=0)
                                for value in columns.values()])
    if np.linalg.matrix_rank(design) < design.shape[1]:
        return None
    fitted, *_ = np.linalg.lstsq(design, outcome, rcond=None)
    raw = {}
    for position, (name, value) in enumerate(columns.items(), start=1):
        spread = value.std(ddof=0)
        raw[name] = fitted[position] / spread if spread else float("nan")
    return {"n": len(frame),
            "standardised": {name: float(fitted[position]) for position, name
                             in enumerate(columns, start=1)},
            "per_log_unit": {name: float(value) for name, value in raw.items()},
            # A plain bool, not numpy's: this dict is printed, compared and will
            # one day be written to JSON, and np.True_ is a nuisance in all three.
            "price_explains_more": bool(abs(fitted[1]) > abs(fitted[2]))}


def _report(names, verdict, model, drawn=None):
    budget = ARENA["required_edge_bps"] * ARENA["affordable_share"]
    log.info("=" * 96)
    log.info("IS A THINNER ARENA PAYABLE? — measured, per band of dollar volume")
    log.info("=" * 96)
    log.info(f"The tick floor is set by PRICE, not by liquidity: a penny on a $5 share is "
             f"20bps whatever the depth.")
    log.info(f"Break-even round trip at the daily horizon is {ARENA['required_edge_bps']:.1f}bps "
             f"(task 1's whole required edge); affordable is a tenth of it, {budget:.1f}bps.")
    log.info("")
    if drawn is not None and not drawn.empty:
        mix = drawn["kind"].value_counts().to_dict() if "kind" in drawn else {}
        log.info(f"frame: {len(drawn):,} tradable US equities drawn at random, seed "
                 f"{ARENA['seed']} — no name chosen by hand; composition {mix}")
        log.info(f"warrants, rights and units were dropped: not instruments this system would "
                 f"send an order for, so their spreads describe an arena not on offer. The fund "
                 f"classifier reads the NAME and is PROVISIONAL, which is why every band is "
                 f"split by kind below rather than trusted to it.")
    # The name TEXT beside the kind, because the classifier reads that text and
    # is provisional: printing both is what makes a misclassification visible
    # instead of averaged. It is also how run 2's bug was finally caught -- by
    # recognising "EFA" and "SQQQ" in a column that said "stock".
    described = {}
    if drawn is not None and not drawn.empty and "name" in drawn:
        described = dict(zip(drawn["symbol"], drawn["name"]))
    log.info(f"{'symbol':8} {'kind':>10} {'company / fund name':34} {'band $M/day':>12} "
             f"{'$M/day':>9} {'mid':>9} {'round trip':>11} {'tick floor':>11} "
             f"{'x floor':>8} {'ticks':>6} {'quotes':>7}")
    for row in names.itertuples():
        text = str(described.get(row.symbol, ""))[:34]
        log.info(f"{row.symbol:8} {getattr(row, 'kind', '?'):>10} {text:34} "
                 f"{row.band:>12,.0f} "
                 f"{row.dollar_volume / MILLION:>9,.0f} {row.mid:>9.2f} "
                 f"{row.round_trip_bps:>10.2f}b {row.tick_floor_bps:>10.2f}b "
                 f"{row.above_the_floor:>8.2f} {row.ticks_wide:>6.1f} {row.quotes:>7}")
    log.info("")
    log.info("SPLIT BY INSTRUMENT, because pooling them was the flaw the first run found in "
             "its own sample: a thin FUND's spread is held tight by arbitrage against its "
             "basket and a thin STOCK's is not.")
    log.info(f"{'band $M/day':>12} {'kind':>10} {'names':>6} {'round trip':>11} "
             f"{'cost R, 2h':>11} {'cost R, 1D':>11} {'of the edge':>12}  verdict")
    for row in verdict.itertuples():
        verdicts = "NOT payable at 2h · "
        if not row.break_even_daily:
            verdicts += "NOT payable at 1D either — cost exceeds the WHOLE required edge"
        elif not row.payable_daily:
            verdicts += "breaks even at 1D but is not affordable (over a tenth of the edge)"
        else:
            verdicts += "affordable at 1D"
        log.info(f"{row.band:>12,.0f} {getattr(row, 'kind', '?'):>10} {row.names:>6} "
                 f"{row.round_trip_bps:>10.2f}b {row.cost_r_intraday:>11.3f} "
                 f"{row.cost_r_daily:>11.4f} {100 * row.share_of_edge:>11.1f}%  {verdicts}")
    log.info("")
    log.info("The 2h column is False BY ARITHMETIC, not by measurement: on a 36bps stop even "
             "the tightest name we have ever measured costs 0.049 R, and the whole gross R "
             "interval this project has produced is [-0.019, +0.037].")
    if model is not None:
        standardised = model["standardised"]
        log.info("")
        log.info(f"--- P5: what explains the spread, over {model['n']} measured names")
        for name, value in standardised.items():
            log.info(f"  {name:20} standardised {value:+.3f}   "
                     f"per log unit {model['per_log_unit'][name]:+.3f}")
        log.info(f"  PRICE explains more: {model['price_explains_more']}  "
                 f"(a price coefficient near -1 per log unit is the tick floor's own "
                 f"signature)")
    log.info("")
    log.info("Nothing here changes the live universe. [history].symbols is untouched.")


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--candidates", type=int, default=ARENA["candidates"])
    parser.add_argument("--per-symbol", type=int, default=ARENA["per_symbol_quotes"])
    parser.add_argument("--names-per-band", type=int, default=ARENA["names_per_band"])
    parser.add_argument("--seed", type=int, default=ARENA["seed"])
    parser.add_argument("--read", default=None, metavar="PARQUET",
                        help="describe a measurement already taken, instead of taking one")
    parser.add_argument("--out", default=None)
    arguments = parser.parse_args()
    setup_logging()

    if arguments.read:
        measured = pd.read_parquet(arguments.read)
        good = describe(measured)
        names = per_name(good)
        return _finish(names, measured, arguments, taken=False)

    from alpaca.trading.enums import AssetClass, AssetStatus
    from alpaca.trading.requests import GetAssetsRequest

    from data.account import trading_client
    from data.multi_timeframe import MultiTimeframeDataEngine
    from data.quotes import data_client, quote_at

    log.info("asking the broker for its tradable list")
    # The enums rather than the strings they coerce from: a typo in a string is a
    # silently different request, and this one decides the whole sampling frame.
    assets = trading_client().get_all_assets(
        GetAssetsRequest(asset_class=AssetClass.US_EQUITY, status=AssetStatus.ACTIVE))
    drawn = candidates(assets, arguments.candidates, arguments.seed)
    if drawn.empty:
        log.error("the broker returned no tradable US equities")
        return 1
    log.info(f"{len(drawn):,} candidates drawn at random from the list; "
             f"fetching {ARENA['history_sessions']} sessions of daily bars")

    engine = MultiTimeframeDataEngine()
    bars, errors = engine.fetch_bars_many(list(drawn["symbol"]), "1D",
                                          _calendar_days(ARENA["history_sessions"]),
                                          mode="historical")
    if errors:
        log.info(f"{len(errors):,} of {len(drawn):,} names returned no daily bars; "
                 f"they are absent from the bands rather than assumed about. "
                 f"First few: {sorted(errors)[:5]}")
    readings = typed(banded(liquidity(bars)), drawn)
    if readings.empty:
        log.error("no daily bars came back, so no name could be banded")
        return 1
    log.info(f"{len(readings):,} names with usable daily bars; band counts: "
             + ", ".join(f"${int(band)}M+: {count}" for band, count
                         in readings["band"].value_counts().sort_index(ascending=False).items()))
    log.info("composition of the banded names, which is what the draw samples from: "
             f"{readings['kind'].value_counts().to_dict()}")

    wanted = to_measure(readings, arguments.names_per_band, arguments.seed)
    from data.bar_cache import BarCache, CacheKey
    reference, _ = BarCache().load(CacheKey("SPY", "1D", CONFIG["backtest"]["sweep_feed"],
                                            CONFIG["backtest"]["sweep_adjustment"]))
    if reference is None or reference.empty:
        log.error("no cached SPY daily bars to draw trading days from")
        return 1
    days = sessions_from(reference.index[-ARENA["history_sessions"]:],
                         ARENA["history_sessions"], arguments.seed)
    legs = grid_legs(wanted, days, arguments.per_symbol, arguments.seed)
    log.info(f"{len(wanted)} names to measure, {len(legs):,} quotes to ask for")

    client = data_client()
    started = time.time()
    measured = measure(legs, lambda symbol, when: quote_at(symbol, when, client=client))
    log.info(f"asked for {len(measured):,} quotes in {time.time() - started:,.0f}s")
    good = describe(measured)
    names = per_name(good)
    return _finish(names, measured, arguments, taken=True, drawn=drawn)


def _calendar_days(sessions):
    """Calendar days to ask for, to come back with at least `sessions` of them.

    `fetch_bars_many` counts in calendar days and the readings here count in
    sessions, and a request for 252 calendar days comes back with about 173
    sessions -- a third short, silently. The ratio is the market's own: about
    252 sessions in 365 days, with a margin so a holiday-heavy window still
    clears the bar.
    """
    return int(sessions * DAYS_PER_YEAR / SESSIONS_PER_YEAR * CALENDAR_MARGIN)


def _finish(names, measured, arguments, taken, drawn=None):
    if names.empty:
        log.error("no name could be measured; nothing is concluded")
        return 1
    kinds = sorted(set(names["kind"]))
    if len(kinds) == 1 and len(names) > 1:
        # Run 2's output read exactly like this and I did not notice until I
        # recognised EFA and SQQQ by eye. A split that is not a split now says so.
        log.warning(f"every one of the {len(names)} measured names reads "
                    f"'{kinds[0]}'. If this is a --read of a measurement taken "
                    f"before the kind merge was fixed, the split is NOT a split "
                    f"and the band medians pool instruments again.")
    verdict = payable(names)
    model = explains(names)
    _report(names, verdict, model, drawn)
    if taken:
        stamp = pd.Timestamp.now("UTC").strftime("%Y%m%dT%H%M%SZ")
        where = Path(arguments.out) if arguments.out else \
            project_path(OUT_DIR) / f"arena_sample_{stamp}.parquet"
        where.parent.mkdir(parents=True, exist_ok=True)
        measured.to_parquet(where)
        log.info(f"wrote {len(measured):,} quotes to {where}")
        log.info(f"re-describe it with: python data/arena_sample.py --read {where}")
    return 0


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "arena_sample")
