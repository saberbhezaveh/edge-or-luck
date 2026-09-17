"""SEC-based fundamental analysis with source URLs for every data request."""

import os
import logging
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data.multi_timeframe import MultiTimeframeDataEngine
from core.config import CONFIG

log = logging.getLogger("analysis.fundamental")

FUND = CONFIG["fundamental"]


SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
# SEC asks automated clients to identify themselves. Set SEC_USER_AGENT in .env
# to an identifiable contact string before using this in production.
load_dotenv(PROJECT_ROOT / ".env")
SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "").strip()


def _sec_headers():
    """SEC rejects anonymous automated requests; require a name and email."""
    if "@" not in SEC_USER_AGENT:
        raise ValueError(
            "SEC_USER_AGENT is missing or has no email. Add a line like "
            '`SEC_USER_AGENT="Your Name you@example.com"` to .env.'
        )
    return {"User-Agent": SEC_USER_AGENT, "Accept-Encoding": "gzip, deflate"}


def _get_json(url):
    response = requests.get(url, headers=_sec_headers(), timeout=30)
    response.raise_for_status()
    return response.json()


def get_cik(symbol):
    """Resolve a U.S. ticker to its SEC CIK number from SEC's official mapping."""
    symbol = symbol.upper()
    tickers = _get_json(SEC_TICKERS_URL)
    for company in tickers.values():
        if company["ticker"].upper() == symbol:
            return int(company["cik_str"])
    raise ValueError(f"SEC CIK not found for {symbol}.")


def _annual_fact(facts, tags):
    """Return latest and preceding FY 10-K values for the first usable XBRL tag."""
    us_gaap = facts.get("facts", {}).get("us-gaap", {})
    for tag in tags:
        fact = us_gaap.get(tag)
        if not fact:
            continue
        units = fact.get("units", {})
        values = next(iter(units.values()), [])
        annual = [
            item for item in values
            if item.get("form") == "10-K" and item.get("fp") == "FY" and "fy" in item
        ]
        by_year = {}
        for item in annual:
            year = item["fy"]
            if year not in by_year or item.get("filed", "") > by_year[year].get("filed", ""):
                by_year[year] = item
        selected = sorted(by_year.values(), key=lambda item: (item["fy"], item.get("filed", "")), reverse=True)
        if selected:
            return {"tag": tag, "latest": selected[0], "previous": selected[1] if len(selected) > 1 else None}
    return {"tag": None, "latest": None, "previous": None}


def _instant_fact(facts, tags):
    """Return the latest annual 10-K balance-sheet value for a concept."""
    value = _annual_fact(facts, tags)["latest"]
    return value


def _value(item):
    return None if item is None else float(item["val"])


def _growth(current, previous):
    if current is None or previous in (None, 0):
        return None
    return (current / previous - 1) * 100


def build_fundamental_analysis(symbol, facts, latest_price):
    """Turn SEC company facts into a transparent fundamental score."""
    revenue = _annual_fact(facts, ("Revenues", "SalesRevenueNet", "RevenueFromContractWithCustomerExcludingAssessedTax"))
    net_income = _annual_fact(facts, ("NetIncomeLoss",))
    eps = _annual_fact(facts, ("EarningsPerShareDiluted",))
    cash = _instant_fact(facts, ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"))
    debt = _instant_fact(facts, ("LongTermDebtAndFinanceLeaseObligationsCurrent", "LongTermDebtCurrent", "LongTermDebtNoncurrent"))
    equity = _instant_fact(facts, ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"))

    revenue_current, revenue_previous = _value(revenue["latest"]), _value(revenue["previous"])
    income_current, income_previous = _value(net_income["latest"]), _value(net_income["previous"])
    eps_current = _value(eps["latest"])
    revenue_growth = _growth(revenue_current, revenue_previous)
    income_growth = _growth(income_current, income_previous)
    debt_value, equity_value = _value(debt), _value(equity)
    debt_to_equity = None if debt_value is None or equity_value in (None, 0) else debt_value / equity_value
    pe_ratio = None if eps_current in (None, 0) or eps_current < 0 else latest_price / eps_current

    score = 0
    if revenue_growth is not None:
        points = FUND["points_revenue"]
        score += points["strong"] if revenue_growth >= FUND["revenue_growth_strong_pct"] else points["positive"] if revenue_growth > 0 else points["negative"]
    if income_current is not None:
        score += FUND["points_net_income"]["profit"] if income_current > 0 else FUND["points_net_income"]["loss"]
    if income_growth is not None:
        score += FUND["points_income_growth"]["positive"] if income_growth > 0 else FUND["points_income_growth"]["negative"]
    if debt_to_equity is not None:
        points, limits = FUND["points_debt"], FUND["debt_to_equity"]
        score += points["low"] if debt_to_equity < limits["low"] else points["medium"] if debt_to_equity < limits["medium"] else points["high"]
    if pe_ratio is not None:
        points, limits = FUND["points_pe"], FUND["pe"]
        score += points["cheap"] if pe_ratio < limits["cheap"] else points["fair"] if pe_ratio < limits["fair"] else points["expensive"]
    score = max(-100, min(100, score))
    bias = "BULLISH" if score >= FUND["bias_threshold"] else "BEARISH" if score <= -FUND["bias_threshold"] else "NEUTRAL"

    cik = get_cik(symbol)
    source_url = SEC_FACTS_URL.format(cik=cik)
    return {
        "symbol": symbol.upper(), "fundamental_score": score, "fundamental_bias": bias,
        "latest_price": round(latest_price, 2), "revenue": revenue_current,
        "revenue_growth_pct": None if revenue_growth is None else round(revenue_growth, 2),
        "net_income": income_current,
        "net_income_growth_pct": None if income_growth is None else round(income_growth, 2),
        "diluted_eps": eps_current, "cash": _value(cash), "debt": debt_value,
        "equity": equity_value,
        "debt_to_equity": None if debt_to_equity is None else round(debt_to_equity, 2),
        "pe_ratio": None if pe_ratio is None else round(pe_ratio, 2),
        "xbrl_tags": {"revenue": revenue["tag"], "net_income": net_income["tag"], "eps": eps["tag"]},
        "sources": {"company_tickers": SEC_TICKERS_URL, "company_facts": source_url},
    }


def analyze_fundamentals(symbol=CONFIG["general"]["default_symbol"]):
    """Fetch official SEC facts and current Alpaca close, then score fundamentals."""
    cik = get_cik(symbol)
    facts = _get_json(SEC_FACTS_URL.format(cik=cik))
    bars = MultiTimeframeDataEngine().fetch_bars(symbol, "1D", days=FUND["price_lookback_days"], mode="historical")
    if bars.empty:
        raise ValueError(f"No current daily price data available for {symbol}.")
    return build_fundamental_analysis(symbol, facts, float(bars["close"].iloc[-1]))


def print_fundamentals(analysis):
    """Print a concise, sourced fundamental summary."""
    log.info("=" * 70)
    log.info(f"FUNDAMENTAL ENGINE | {analysis['symbol']}")
    log.info("=" * 70)
    log.info(f"Fundamental Bias   : {analysis['fundamental_bias']}")
    log.info(f"Fundamental Score  : {analysis['fundamental_score']:+.0f}/100")
    log.info(f"Revenue Growth     : {analysis['revenue_growth_pct']}%")
    log.info(f"Net Income Growth  : {analysis['net_income_growth_pct']}%")
    log.info(f"Diluted EPS        : {analysis['diluted_eps']}")
    log.info(f"Debt / Equity      : {analysis['debt_to_equity']}")
    log.info(f"P/E                : {analysis['pe_ratio']}")
    log.info(f"SEC Facts Source   : {analysis['sources']['company_facts']}")


def main():
    print_fundamentals(analyze_fundamentals(CONFIG["general"]["default_symbol"]))


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "fundamental")
