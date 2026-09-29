"""The price you would actually pay, and how thin the name is.

    python data/quotes.py [SYMBOL]

A bar tells you what traded; a quote tells you what it would cost you to trade
now. The difference matters most exactly where this system is weakest -- the
first minutes of a session, where the last bar looks ordinary and the book is
half an inch wide.

Liquidity itself comes from daily bars, not from the quote: one day's dollar
volume is a property of the name, while the quote is a property of this
instant. Keeping them apart means a stale quote cannot make a liquid stock
look illiquid.
"""
import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd                                # noqa: E402

from core.timestamps import utc                    # noqa: E402

log = logging.getLogger("data.quotes")


def latest_quote(symbol, client=None):
    """Bid, ask and the spread between them, or None when it cannot be read.

    Returns None rather than raising: a missing quote must be visible to the
    caller as "I do not know", never as a number that happens to look fine.
    """
    try:
        if client is None:
            from alpaca.data.historical import StockHistoricalDataClient

            from data.account import credentials             # the same .env keys

            client = StockHistoricalDataClient(*credentials())
        from alpaca.data.requests import StockLatestQuoteRequest

        answer = client.get_stock_latest_quote(
            StockLatestQuoteRequest(symbol_or_symbols=symbol.upper()))
        quote = answer[symbol.upper()] if isinstance(answer, dict) else answer
        bid, ask = float(quote.bid_price), float(quote.ask_price)
    except Exception as error:                                # noqa: BLE001
        log.warning(f"no quote for {symbol.upper()}: {error}")
        return None
    if ask < bid and bid > 0 and ask > 0:
        # Genuinely wrong: someone would be selling below the best bid.
        log.warning(f"crossed quote for {symbol.upper()}: bid {bid}, ask {ask}")
        return None
    if bid <= 0 or ask <= 0:
        # Not wrong at all. Outside regular hours IEX often carries only one
        # side of the book, and for all but the most liquid names not even
        # that. Calling it nonsense blames the data for the clock.
        log.info(f"{symbol.upper()} has only one side of the book right now "
                 f"(bid {bid:,.2f}, ask {ask:,.2f}) -- no spread to read.")
        return None
    return {"symbol": symbol.upper(), "bid": bid, "ask": ask, "spread": round(ask - bid, 4),
            "mid": round((ask + bid) / 2, 4),
            "as_of": utc(getattr(quote, "timestamp", None)) if getattr(quote, "timestamp", None)
            else None}


def data_client():
    """The historical data client, built from the same .env keys as everything else."""
    from alpaca.data.historical import StockHistoricalDataClient

    from data.account import credentials

    return StockHistoricalDataClient(*credentials())


def quote_at(symbol, when, client=None, lookback_minutes=None, feed=None):
    """The NBBO quote in force at `when`, or None when it cannot be read.

    Asks for the FIRST quote at or after the moment. A window is needed because
    a quote is an EVENT, not a sample, so a request for an instant comes back
    empty; the window is short because a quote five minutes away is already a
    different market.

    It looks FORWARD, not back, and that is the correction of a real mistake.
    Looking back gives the last quote at or before the moment, which is right
    for every bar but one: a 5Min bar is stamped at its open, so at the 09:30
    bar the last quote before the stamp is the final PRE-MARKET quote, taken
    seconds before the opening cross when the book is wide and thin. Measured:
    131 of 158 quotes at the 09:30 bar came back stamped 09:29:59, and that bar
    alone showed a 24-cent median spread against 1 cent everywhere else. The
    first quote at or after the open is the opening market, which is what an
    order placed in that bar would actually have met.

    Returns None rather than raising, for the same reason `latest_quote` does:
    a missing quote must reach the caller as "I do not know".
    """
    from alpaca.common.enums import Sort
    from alpaca.data.requests import StockQuotesRequest

    from core.config import CONFIG
    from data.multi_timeframe import FEEDS

    settings = CONFIG["backtest"]["spread_sample"]
    minutes = settings["lookback_minutes"] if lookback_minutes is None else lookback_minutes
    start = pd.Timestamp(when).tz_convert("UTC") if pd.Timestamp(when).tzinfo else pd.Timestamp(when, tz="UTC")
    end = start + pd.Timedelta(minutes=minutes)
    client = client or data_client()
    try:
        answer = client.get_stock_quotes(StockQuotesRequest(
            symbol_or_symbols=symbol.upper(), start=start.to_pydatetime(),
            end=end.to_pydatetime(), limit=1, sort=Sort.ASC,
            feed=feed or FEEDS[CONFIG["backtest"]["sweep_feed"]]))
    except Exception as error:                                # noqa: BLE001
        log.warning(f"no quote for {symbol.upper()} at {end}: {error}")
        return None
    quotes = (answer.data if hasattr(answer, "data") else answer).get(symbol.upper()) or []
    if not quotes:
        return None
    quote = quotes[0]
    bid, ask = float(quote.bid_price), float(quote.ask_price)
    if bid <= 0 or ask <= 0 or ask < bid:
        return None
    return {"symbol": symbol.upper(), "bid": bid, "ask": ask, "spread": ask - bid,
            "mid": (ask + bid) / 2, "bid_size": float(getattr(quote, "bid_size", 0) or 0),
            "ask_size": float(getattr(quote, "ask_size", 0) or 0),
            "as_of": utc(getattr(quote, "timestamp", None)) if getattr(quote, "timestamp", None)
            else None, "asked_at": start}


def dollar_volume(daily_bars, sessions=None):
    """The MEDIAN of recent daily dollar volume, not the mean.

    One earnings day can triple a mean and make a thin name look tradable for a
    month afterwards. The median asks what a normal day looks like.
    """
    if daily_bars is None or len(daily_bars) == 0:
        return None
    from core.config import CONFIG

    window = daily_bars.tail(sessions or CONFIG["risk"]["liquidity"]["volume_sessions"])
    return float((window["close"] * window["volume"]).median())


_LOOK_IT_UP = object()


def liquidity_reading(symbol, daily_bars=None, quote=_LOOK_IT_UP, client=None, sessions=None):
    """What the liquidity rules read. Anything unavailable is simply absent.

    `quote=None` means "there is no quote, I already looked"; omitting it means
    "go and find one". Without that distinction a caller that had already tried
    and failed would silently make the same network call again.
    """
    reading = {"symbol": symbol.upper()}
    volume = dollar_volume(daily_bars, sessions)
    if volume is not None:
        reading["dollar_volume"] = volume
        reading["price"] = float(daily_bars["close"].iloc[-1])
    quote = latest_quote(symbol, client) if quote is _LOOK_IT_UP else quote
    if quote:
        reading["spread"] = quote["spread"]
        reading["quote_as_of"] = quote["as_of"]
        reading.setdefault("price", quote["mid"])
    return reading


def main():
    from core.logging_setup import setup_logging
    from core.config import CONFIG
    from data.multi_timeframe import MultiTimeframeDataEngine

    parser = argparse.ArgumentParser(description="The current quote and how thin the name is.")
    parser.add_argument("symbols", nargs="*", default=None)
    arguments = parser.parse_args()
    setup_logging()

    symbols = [s.upper() for s in arguments.symbols] or [CONFIG["general"]["default_symbol"]]
    engine = MultiTimeframeDataEngine()
    log.info("=" * 70)
    log.info(f"{'symbol':8}{'bid':>10}{'ask':>10}{'spread':>9}{'bps':>7}{'$ volume/day':>16}")
    log.info("=" * 70)
    for symbol in symbols:
        bars = engine.fetch_bars(symbol, "1D", days=CONFIG["risk"]["liquidity"]["lookback_days"],
                                 mode="historical")
        # One quote per symbol: fetched here and handed to the reading, rather
        # than letting both ask the network the same question.
        quote = latest_quote(symbol)
        reading = liquidity_reading(symbol, bars, quote=quote)
        spread = reading.get("spread")
        price = reading.get("price") or 0.0
        log.info(f"{symbol:8}"
                 + (f"{quote['bid']:>10,.2f}{quote['ask']:>10,.2f}" if quote else f"{'-':>10}{'-':>10}")
                 + (f"{spread:>9,.3f}{1e4 * spread / price:>7,.1f}" if spread and price
                    else f"{'-':>9}{'-':>7}")
                 + (f"{reading['dollar_volume'] / 1e6:>15,.1f}M" if reading.get("dollar_volume")
                    else f"{'-':>16}"))


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "quotes")
