"""What the broker will actually let you do with a symbol.

    python data/assets.py [SYMBOLS]

A stock can be shortable in principle and impossible to borrow this morning.
`shortable` is a property of the listing; `easy_to_borrow` is a property of
today, and it is the one that decides whether a short order is accepted. Both
come from the broker, because the broker is what rejects the order -- no amount
of reasoning about the security answers the question.

A failure returns None rather than a permissive default: "I could not ask" must
never be stored as "yes, go ahead".
"""
import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

log = logging.getLogger("data.assets")
_CACHE = {}


def asset_row(symbol, client=None, use_cache=True):
    """The broker's view of one symbol, or None when it could not be read.

    Cached for the life of the process: `easy_to_borrow` changes daily rather
    than by the minute, and a run is minutes long. It is NOT cached across
    runs, because a borrow list that is a day old is worse than no answer.
    """
    symbol = symbol.upper()
    if use_cache and symbol in _CACHE:
        return _CACHE[symbol]
    try:
        from data.account import trading_client

        asset = (client or trading_client()).get_asset(symbol)
        row = {"symbol": symbol,
               "tradable": bool(getattr(asset, "tradable", False)),
               "shortable": bool(getattr(asset, "shortable", False)),
               "easy_to_borrow": bool(getattr(asset, "easy_to_borrow", False)),
               "marginable": bool(getattr(asset, "marginable", False)),
               "fractionable": bool(getattr(asset, "fractionable", False))}
    except Exception as error:                          # noqa: BLE001
        log.warning(f"could not read the broker's view of {symbol}: {error}")
        return None
    if use_cache:
        _CACHE[symbol] = row
    return row


def main():
    from core.config import CONFIG
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="What the broker allows per symbol.")
    parser.add_argument("symbols", nargs="*")
    arguments = parser.parse_args()
    setup_logging()

    symbols = [s.upper() for s in arguments.symbols] or [CONFIG["general"]["default_symbol"]]
    log.info("=" * 70)
    log.info(f"{'symbol':8}{'tradable':>10}{'shortable':>11}{'borrowable':>12}{'marginable':>12}")
    log.info("=" * 70)
    for symbol in symbols:
        row = asset_row(symbol)
        if row is None:
            log.warning(f"{symbol:8} could not be read")
            continue
        log.info(f"{symbol:8}{str(row['tradable']):>10}{str(row['shortable']):>11}"
                 f"{str(row['easy_to_borrow']):>12}{str(row['marginable']):>12}")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "assets")
