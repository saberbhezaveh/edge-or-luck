"""Hard portfolio-risk gate for trade plans. It never submits an order.

    python analysis/risk_engine.py            against the real Alpaca paper account
    python analysis/risk_engine.py --demo     against the pretend account in [risk.demo]

Sized against a real book, three of these rules stop being decorative: portfolio
exposure, sector exposure and "you already hold this" can only bite when there
are real positions. A fourth is new here -- an open order in the symbol blocks a
second one, because an unfilled order is a position waiting to happen.
"""

import math
import logging
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.entry_risk import analyze_symbol
from brains.regime import analyze_regime
from core.config import CONFIG
from data.account import snapshot

log = logging.getLogger("analysis.risk_engine")


DEFAULT_RISK_LIMITS = {
    key: CONFIG["risk"][key]
    for key in (
        "risk_per_trade_pct",
        "max_daily_loss_pct",
        "max_position_pct",
        "max_portfolio_exposure_pct",
        "max_sector_exposure_pct",
    )
}
SIZE = CONFIG["risk"]["regime_size_multiplier"]


def _position_value(position):
    return abs(float(position.get("market_value", 0.0)))


def _market_multiplier(action, market_context, sector, regime_signal=None):
    """Return a conservative position-size multiplier from market context.

    When the regime brain abstains, the market state is unknown and the size is
    cut. That rule needs no backtest to justify: sizing down on "I don't know"
    can only lower risk, never raise it.
    """
    if regime_signal is not None and regime_signal.abstain:
        return SIZE["unknown_regime"], (
            f"The regime brain does not know what this market is "
            f"(confidence {regime_signal.confidence:.2f}): size reduced to {SIZE['unknown_regime']:.0%}.")
    if not market_context:
        return 1.0, "No market context supplied; no regime adjustment."
    regime = market_context["market_regime"]
    technology_bias = market_context.get("technology_sector_bias", "UNKNOWN")
    if regime == "HIGH_VOLATILITY":
        return SIZE["high_volatility"], f"High market volatility: position size reduced to {SIZE['high_volatility']:.0%}."
    if action == "LONG" and regime == "BEAR":
        if sector == "Technology" and technology_bias == "BEARISH":
            return SIZE["bear_long_bearish_tech"], f"Bear market and bearish technology sector: LONG size reduced to {SIZE['bear_long_bearish_tech']:.0%}."
        return SIZE["bear_long"], f"Bear market: LONG size reduced to {SIZE['bear_long']:.0%}."
    if action == "SHORT" and regime == "BULL":
        return SIZE["bull_short"], f"Bull market: SHORT size reduced to {SIZE['bull_short']:.0%}."
    if regime == "SIDEWAYS":
        return SIZE["sideways"], f"Sideways market: position size reduced to {SIZE['sideways']:.0%}."
    return 1.0, "Market regime supports normal position sizing."


def evaluate_trade(plan, symbol, account, positions=(), sector="UNKNOWN", limits=None,
                   market_context=None, regime_signal=None, open_orders=()):
    """Approve/reject a plan and return an allowed share quantity.

    ``account`` requires ``equity`` and ``daily_realized_pnl``. Positions use
    ``symbol``, ``market_value`` and optionally ``sector``. All limits can be
    overridden by passing a partial ``limits`` dictionary.
    """
    risk_limits = {**DEFAULT_RISK_LIMITS, **(limits or {})}
    equity = float(account["equity"])
    daily_pnl = float(account.get("daily_realized_pnl", 0.0))
    reasons = []

    if equity <= 0:
        return {"approved": False, "shares": 0, "reasons": ["Account equity must be positive."], "limits": risk_limits}
    if plan["action"] not in {"LONG", "SHORT"} or plan["risk_plan"] is None:
        return {"approved": False, "shares": 0, "reasons": ["No qualified LONG or SHORT trade plan."], "limits": risk_limits}
    if daily_pnl <= -(equity * risk_limits["max_daily_loss_pct"]):
        return {"approved": False, "shares": 0, "reasons": ["Maximum daily loss has been reached."], "limits": risk_limits}
    if account.get("trading_blocked") or account.get("account_blocked"):
        return {"approved": False, "shares": 0, "reasons": ["Trading is blocked on this account."], "limits": risk_limits}
    if any(position.get("symbol", "").upper() == symbol.upper() for position in positions):
        return {"approved": False, "shares": 0, "reasons": [f"An open position already exists in {symbol.upper()}."], "limits": risk_limits}
    # An unfilled order is a position waiting to happen; two of them is a double position.
    if any(order.get("symbol", "").upper() == symbol.upper() for order in open_orders):
        return {"approved": False, "shares": 0, "reasons": [f"An order is already open in {symbol.upper()}."], "limits": risk_limits}

    risk_plan = plan["risk_plan"]
    entry = float(risk_plan["entry"])
    risk_per_share = float(risk_plan["risk_per_share"])
    if entry <= 0 or risk_per_share <= 0:
        return {"approved": False, "shares": 0, "reasons": ["Entry and risk per share must be positive."], "limits": risk_limits}

    total_exposure = sum(_position_value(position) for position in positions)
    sector_exposure = sum(
        _position_value(position) for position in positions
        if position.get("sector", "UNKNOWN") == sector
    )
    max_risk_dollars = equity * risk_limits["risk_per_trade_pct"]
    shares_by_risk = math.floor(max_risk_dollars / risk_per_share)
    shares_by_position = math.floor(equity * risk_limits["max_position_pct"] / entry)
    shares_by_exposure = math.floor(max(0.0, equity * risk_limits["max_portfolio_exposure_pct"] - total_exposure) / entry)
    shares_by_sector = math.floor(max(0.0, equity * risk_limits["max_sector_exposure_pct"] - sector_exposure) / entry)
    base_shares = min(shares_by_risk, shares_by_position, shares_by_exposure, shares_by_sector)
    market_multiplier, market_reason = _market_multiplier(
        plan["action"], market_context, sector, regime_signal
    )
    shares = math.floor(base_shares * market_multiplier)

    if shares <= 0:
        reasons.append("Risk, position, portfolio, or sector exposure limits allow no shares.")
    return {
        "approved": shares > 0,
        "shares": max(0, shares),
        "notional": round(max(0, shares) * entry, 2),
        "max_risk_dollars": round(max_risk_dollars, 2),
        "risk_dollars": round(max(0, shares) * risk_per_share, 2),
        "portfolio_exposure_before": round(total_exposure, 2),
        "sector_exposure_before": round(sector_exposure, 2),
        "market_size_multiplier": market_multiplier,
        "reasons": reasons or ["Approved within all configured risk limits.", market_reason],
        "limits": risk_limits,
    }


def demo_account():
    """The pretend account, kept only for `--demo` and for offline demonstration."""
    demo = CONFIG["risk"]["demo"]
    return ({"equity": demo["equity"], "daily_realized_pnl": 0, "positions": [], "open_orders": []},
            demo["sector"], f"DEMO ${demo['equity']:,.0f}")


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Run the risk gate on today's plan.")
    parser.add_argument("--demo", action="store_true",
                        help="use the pretend account in [risk.demo] instead of the real one")
    arguments = parser.parse_args()

    if arguments.demo:
        account, sector, label = demo_account()
    else:
        # No fallback on purpose: sizing against an imaginary balance is worse
        # than stopping, so a broker that cannot be reached raises here.
        account = snapshot()
        sector = CONFIG["risk"]["demo"]["sector"]
        label = f"PAPER ${account['equity']:,.2f}"

    symbol = CONFIG["general"]["default_symbol"]
    regime_signal, market_context = analyze_regime()
    decision = evaluate_trade(
        analyze_symbol(symbol), symbol, account, positions=account.get("positions", ()),
        sector=sector, market_context=market_context, regime_signal=regime_signal,
        open_orders=account.get("open_orders", ()),
    )
    log.info("=" * 70)
    log.info(f"RISK ENGINE | {symbol} | {label}")
    log.info("=" * 70)
    if not arguments.demo:
        log.info(f"Open positions    : {len(account['positions'])}"
                 + (f" ({', '.join(p['symbol'] for p in account['positions'])})"
                    if account["positions"] else ""))
        log.info(f"Open orders       : {len(account['open_orders'])}")
        log.info(f"Equity change     : ${account['equity_change']:+,.2f} since the previous close")
    log.info(f"Approved          : {decision['approved']}")
    log.info(f"Allowed Shares    : {decision['shares']}")
    log.info(f"Market Adjustment : {decision.get('market_size_multiplier', 1.0):.0%}")
    log.info(f"Regime Brain      : {regime_signal.summary()}")
    for reason in decision["reasons"]:
        log.info(f"Reason            : {reason}")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "risk_engine")
