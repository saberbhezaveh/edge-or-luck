import os
from dotenv import load_dotenv

from core.logging_setup import setup_logging

log = setup_logging("get_price")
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
