"""Check the Alpaca Paper account connection: prints status, cash and portfolio value."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import os
from dotenv import load_dotenv

from core.logging_setup import setup_logging

log = setup_logging("check_alpaca")
from alpaca.trading.client import TradingClient

load_dotenv()

api_key = os.getenv("ALPACA_API_KEY")
secret_key = os.getenv("ALPACA_SECRET_KEY")

client = TradingClient(
    api_key,
    secret_key,
    paper=True
)

account = client.get_account()

log.info("Connected to Alpaca!")
log.info(f"Account status: {account.status}")
log.info(f"Cash: {account.cash}")
log.info(f"Portfolio value: {account.portfolio_value}")
