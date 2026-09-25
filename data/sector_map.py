"""Which sector a symbol belongs to, from a file rather than from a default.

    python data/sector_map.py [SYMBOLS]

Until now every position came back labelled "Technology" because that was the
demo account's one setting, so the 25% sector cap either never bound or put
every holding in one bucket. The second is worse than the first: it looks like
it is working.

The map is a checked-in CSV, not a lookup. Alpaca does not publish a sector;
SEC publishes SIC codes, which are a different and older taxonomy from the
GICS scheme our sector ETFs track, and silently mixing the two would put a
stock in a bucket its own sector ETF is not in. A file we maintain is the
honest version of a fact we cannot fetch. It has to be replaced by something
automatic before phase 16 widens the universe to hundreds of names.

**A symbol that is not in the file has no sector, and no sector means no
trade.** That is not caution about the market, it is caution about ourselves:
an unmapped symbol means the file is out of date, which is an operational
mistake and should be loud. A test asserts the whole configured universe is
mapped, so the refusal can only fire on something genuinely new.
"""
import argparse
import csv
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG                        # noqa: E402

log = logging.getLogger("data.sector_map")

SECTOR_FILE = PROJECT_ROOT / "data" / "sectors.csv"
BROAD_MARKET = "BROAD_MARKET"
KINDS = ("stock", "sector_etf", "broad_etf")
_CACHE = {}


def sector_names():
    """The names a sector may have: the eleven ETFs' own, plus BROAD_MARKET."""
    return set(CONFIG["sectors"]["etfs"].values()) | {BROAD_MARKET}


def load(path=None):
    """The whole map, {SYMBOL: row}. Cached per file."""
    path = Path(path) if path else SECTOR_FILE
    key = str(path)
    if key in _CACHE:
        return _CACHE[key]
    rows = {}
    with path.open() as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    for row in csv.DictReader(lines):
        symbol = row["symbol"].strip().upper()
        if symbol in rows:
            raise ValueError(f"{path.name} lists {symbol} twice; a symbol has one sector")
        if row["kind"] not in KINDS:
            raise ValueError(f"{symbol}: kind must be one of {KINDS}, not {row['kind']!r}")
        if row["sector"] not in sector_names():
            raise ValueError(
                f"{symbol}: '{row['sector']}' is not one of the sector names in "
                f"[sectors.etfs]; a second spelling splits a risk bucket in half")
        rows[symbol] = {**row, "symbol": symbol}
    _CACHE[key] = rows
    return rows


def sector_of(symbol, path=None, default=None):
    """The sector, or `default` when the symbol is not in the file."""
    row = load(path).get(str(symbol).strip().upper())
    return row["sector"] if row else default


def kind_of(symbol, path=None, default=None):
    row = load(path).get(str(symbol).strip().upper())
    return row["kind"] if row else default


def unmapped(symbols, path=None):
    """Which of these symbols the file does not know about."""
    known = load(path)
    return sorted({str(s).strip().upper() for s in symbols} - set(known))


def configured_universe():
    """Every symbol the config expects this system to be able to trade or read."""
    symbols = set(CONFIG["history"]["symbols"]) | set(CONFIG["breadth"]["symbols"])
    symbols |= set(CONFIG["sectors"]["etfs"])
    symbols |= set(CONFIG["regime"]["assets"])
    return sorted(symbols)


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="The sector of each symbol.")
    parser.add_argument("symbols", nargs="*")
    arguments = parser.parse_args()
    setup_logging()

    rows = load()
    symbols = [s.upper() for s in arguments.symbols] or sorted(rows)
    log.info("=" * 70)
    log.info(f"SECTOR MAP | {len(rows)} symbols | {SECTOR_FILE.name}")
    log.info("=" * 70)
    for symbol in symbols:
        row = rows.get(symbol)
        log.info(f"{symbol:8}" + (f"{row['sector']:26}{row['kind']:12}{row['as_of']}" if row
                                  else "NOT IN THE MAP -- no sector, so no trade"))
    missing = unmapped(configured_universe())
    if missing:
        log.warning(f"configured universe symbols with no sector: {missing}")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "sector_map")
