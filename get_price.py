import os
from dotenv import load_dotenv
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

print("AAPL latest price:", trade.price)
print("Trade time:", trade.timestamp)
