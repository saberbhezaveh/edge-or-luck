"""Scan many symbols at once: batched data download, technical analysis and entry plan.

    python analysis/universe_scan.py                     # the [history] universe
    python analysis/universe_scan.py --symbols AAPL MSFT NVDA

Nothing is traded. Symbols whose data fails a quality check are listed as
DATA ERROR and skipped; the rest are still analyzed.
"""
import argparse
import logging
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG
from core.decide import decide, why_not

log = logging.getLogger("analysis.universe_scan")


def scan(engine, symbols, mode="live"):
    """Returns (rows, seconds, requests). One row per symbol, strongest setups first."""
    started = time.monotonic()
    requests_before = getattr(engine, "request_count", 0)
    data, errors = engine.get_all_timeframes_many(symbols, mode=mode)
    rows = []
    for symbol in [s.upper() for s in symbols]:
        if symbol in errors:
            rows.append({"symbol": symbol, "action": "DATA ERROR", "score": None, "confidence": "",
                         "alignment": "", "reason": str(errors[symbol])[:160]})
            continue
        try:
            plan = decide(data[symbol])
            if plan is None:
                # Named, not skipped: a symbol that could not be judged must not
                # read as one that was judged and found uninteresting.
                missing = ", ".join(why_not(data[symbol])) or "every timeframe"
                rows.append({"symbol": symbol, "action": "NO DECISION", "score": None,
                             "confidence": "", "alignment": "",
                             "reason": f"no complete bar on {missing}"})
                continue
            alignment = plan["mtf"]
            rows.append({"symbol": symbol, "action": plan["action"], "score": alignment["MTF_Alignment_Score"],
                         "confidence": alignment["confidence"], "alignment": alignment["alignment"],
                         "reason": plan["reasons"][0]})
        except Exception as error:
            rows.append({"symbol": symbol, "action": "ANALYSIS ERROR", "score": None, "confidence": "",
                         "alignment": "", "reason": str(error)[:160]})
    rows.sort(key=lambda row: -abs(row["score"]) if row["score"] is not None else 1)
    return rows, time.monotonic() - started, getattr(engine, "request_count", 0) - requests_before


def main():
    from data.multi_timeframe import MultiTimeframeDataEngine

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--symbols", nargs="+", default=list(CONFIG["history"]["symbols"]))
    parser.add_argument("--mode", choices=("live", "historical"), default="live")
    args = parser.parse_args()

    rows, seconds, requests = scan(MultiTimeframeDataEngine(), args.symbols, args.mode)
    log.info("=" * 96)
    log.info(f"UNIVERSE SCAN | {len(rows)} symbols | {seconds:.1f}s | {requests} Alpaca requests | {args.mode}")
    log.info("=" * 96)
    log.info(f"{'Symbol':7}| {'Action':14}| {'MTF':>7} | {'Conf':9}| Reason")
    log.info("-" * 96)
    for row in rows:
        score = f"{row['score']:+.1f}" if row["score"] is not None else "-"
        log.info(f"{row['symbol']:7}| {row['action']:14}| {score:>7} | {row['confidence']:9}| {row['reason']}")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "universe_scan")
