"""Which parts of the market are being bought, and which are being left.

    python analysis/sectors.py

Eleven SPDR sector ETFs, each measured **against the market it is part of**,
never on its own. Absolute return says almost nothing here: in a selloff the
sector that falls least is the one being bought, and in a rally the sector that
rises least is the one being sold. So everything below is a ratio to SPY.

Two numbers per sector, the pair a Relative Rotation Graph is built from:

  ratio      where the sector's strength against SPY sits compared with its own
             recent average, as a percentage. 100 means "exactly as strong
             against SPY as it has been this quarter"; 103 means noticeably
             stronger.
  momentum   how many points of that ratio it has gained or lost over the last
             month. A sector can be strong and fading, or weak and turning.

Together they name the phase of the rotation -- leading, weakening, lagging,
improving -- which is the thing "sector rotation" actually refers to: money
moving around the market, not a single sector going up.

Nothing here decides anything yet. The ranking is reported with the regime so
that later work (and phase 7) can ask whether trading with the leaders, or
against the laggards, was worth anything.
"""
import logging
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG  # noqa: E402
from core.timestamps import now  # noqa: E402
from data.multi_timeframe import MultiTimeframeDataEngine, bar_completed_at  # noqa: E402

log = logging.getLogger("analysis.sectors")

SECTORS = CONFIG["sectors"]
ETFS = dict(SECTORS["etfs"])
BENCHMARK = SECTORS["benchmark"]
BASELINE = 100.0                    # "as strong as its own recent average"

LEADING, WEAKENING, LAGGING, IMPROVING = "LEADING", "WEAKENING", "LAGGING", "IMPROVING"


def closed(frame, at):
    """Only the daily bars that were complete at `at`."""
    if frame is None or frame.empty:
        return None
    at = pd.Timestamp(at)
    ends = bar_completed_at(frame.index, "1D")
    usable = frame[pd.DatetimeIndex(ends).notna() & (pd.DatetimeIndex(ends) <= at)]
    return None if usable.empty else usable["close"]


def phase(ratio, momentum):
    """The quadrant this sector is in: strong or weak, and getting better or worse."""
    if ratio is None or momentum is None:
        return None
    if ratio >= BASELINE:
        return LEADING if momentum >= 0 else WEAKENING
    return IMPROVING if momentum >= 0 else LAGGING


def relative_strength(sector_closes, benchmark_closes):
    """The ratio, its month-over-month change, and the plain excess return.

    Returns None when there is not enough shared history to say anything.
    """
    pair = pd.concat([sector_closes.rename("sector"), benchmark_closes.rename("benchmark")],
                     axis=1, join="inner").dropna()
    if len(pair) < SECTORS["min_sessions"]:
        return None

    strength = pair["sector"] / pair["benchmark"]
    average = strength.rolling(SECTORS["ratio_sessions"], min_periods=SECTORS["ratio_sessions"]).mean()
    ratio = BASELINE * strength / average
    if pd.isna(ratio.iloc[-1]):
        return None

    step = SECTORS["momentum_sessions"]
    momentum = None if len(ratio) <= step or pd.isna(ratio.iloc[-1 - step]) \
        else float(ratio.iloc[-1] - ratio.iloc[-1 - step])

    window = SECTORS["relative_return_sessions"]
    excess = None
    if len(pair) > window:
        sector_return = pair["sector"].iloc[-1] / pair["sector"].iloc[-1 - window] - 1
        market_return = pair["benchmark"].iloc[-1] / pair["benchmark"].iloc[-1 - window] - 1
        excess = float(BASELINE * (sector_return - market_return))

    return {
        "ratio": round(float(ratio.iloc[-1]), 2),
        "momentum": None if momentum is None else round(momentum, 2),
        "relative_return_pct": None if excess is None else round(excess, 2),
        "phase": phase(float(ratio.iloc[-1]), momentum),
        "sessions": len(pair),
        "as_of": pair.index[-1].tz_convert("America/New_York").date().isoformat(),
    }


def rank_sectors(closes_by_symbol, benchmark_closes):
    """Every sector that can be measured, strongest first."""
    ranked = []
    for symbol, name in ETFS.items():
        closes = closes_by_symbol.get(symbol)
        strength = None if closes is None else relative_strength(closes, benchmark_closes)
        if strength is None:
            log.debug("%s has too little shared history to rank", symbol)
            continue
        ranked.append({"symbol": symbol, "sector": name, **strength})
    ranked.sort(key=lambda item: item["ratio"], reverse=True)
    for position, item in enumerate(ranked, start=1):
        item["rank"] = position
    return ranked


def build_sector_rotation(ranked):
    """The ranking, plus the names at each end of it."""
    count = SECTORS["leaders"]
    return {
        "sectors": ranked,
        "sector_leaders": [item["symbol"] for item in ranked[:count]],
        "sector_laggards": [item["symbol"] for item in ranked[-count:][::-1]] if ranked else [],
        "sectors_as_of": None if not ranked else max(item["as_of"] for item in ranked),
    }


def analyze_sectors(at=None, engine=None):
    """Fetch daily bars for the eleven ETFs and the benchmark, then rank them."""
    at = now() if at is None else at
    engine = engine or MultiTimeframeDataEngine()
    symbols = [BENCHMARK, *ETFS]
    bars, errors = engine.fetch_bars_many(symbols, "1D", days=SECTORS["lookback_days"], mode="historical")
    for symbol, error in errors.items():
        log.warning("No sector data for %s: %s", symbol, error)

    benchmark = closed(bars.get(BENCHMARK), at)
    if benchmark is None:
        log.warning("No %s history; sectors cannot be ranked against anything", BENCHMARK)
        return build_sector_rotation([])
    closes = {symbol: closed(bars.get(symbol), at) for symbol in ETFS}
    return build_sector_rotation(rank_sectors(closes, benchmark))


def print_sectors(rotation):
    log.info("=" * 70)
    log.info(f"SECTOR ROTATION | against {BENCHMARK}")
    log.info("=" * 70)
    if not rotation["sectors"]:
        log.info("No sector could be ranked.")
        return
    log.info("  # | ETF  | Sector                 | Ratio | 1M chg | vs SPY | Phase")
    log.info("-" * 70)
    for item in rotation["sectors"]:
        momentum = "   n/a" if item["momentum"] is None else f"{item['momentum']:+6.2f}"
        excess = "   n/a" if item["relative_return_pct"] is None else f"{item['relative_return_pct']:+6.2f}%"
        log.info(f"{item['rank']:3} | {item['symbol']:4} | {item['sector']:22} | "
                 f"{item['ratio']:6.2f} | {momentum} | {excess} | {item['phase']}")
    log.info("-" * 70)
    log.info(f"Leaders  : {', '.join(rotation['sector_leaders'])}")
    log.info(f"Laggards : {', '.join(rotation['sector_laggards'])}")


def main():
    print_sectors(analyze_sectors())


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "sectors")
