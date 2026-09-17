"""LEGACY: first Alpaca latest-trade example. Kept for reference only."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import os
from dotenv import load_dotenv

from core.logging_setup import setup_logging

log = setup_logging("legacy.get_price")
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockLatestTradeRequest

load_dotenv()

api_key = os.getenv("ALPACA_API_KEY")
secret_key = os.getenv("ALPACA_SECRET_KEY")

client = StockHistoricalDataClient(
    api_key,
    secret_key
)

request = StockLatestTradeRequest(
    symbol_or_symbols="AAPL"
)

trades = client.get_stock_latest_trade(request)

trade = trades["AAPL"]

log.info(f"AAPL latest price: {trade.price}")
log.info(f"Trade time: {trade.timestamp}")
