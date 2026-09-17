"""Market and sector regime assessment using daily Alpaca ETF data."""

import logging
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.mtf_alignment import _clamp, _signed_strength
from analysis.mtf_technical import analyze_timeframe, safe_float
from data.multi_timeframe import MultiTimeframeDataEngine
from core.config import CONFIG

log = logging.getLogger("analysis.market_regime")


REGIME = CONFIG["regime"]
REGIME_ASSETS = dict(REGIME["assets"])


def build_asset_regime(result):
    """Normalize one daily technical analysis to a directional market score."""
    trend = result["trend"]
    momentum = result["momentum"]
    volatility = result["volatility"]
    trend_score = _signed_strength(trend["trend"], trend["trend_strength"])
    momentum_score = _clamp(safe_float(momentum["momentum_score"]))
    score = _clamp(REGIME["trend_weight"] * trend_score + REGIME["momentum_weight"] * momentum_score)
    threshold = REGIME["asset_bias_threshold"]
    bias = "BULLISH" if score >= threshold else "BEARISH" if score <= -threshold else "NEUTRAL"
    return {
        "bias": bias,
        "score": round(score, 2),
        "trend": trend["trend"],
        "momentum": momentum["momentum"],
        "volatility_regime": volatility["volatility_regime"],
        "complete_bar_timestamp": result["complete_bar_timestamp"],
    }


def build_market_regime(asset_regimes):
    """Combine SPY, QQQ and XLK into a market posture for downstream engines."""
    available = {symbol: asset_regimes[symbol] for symbol in REGIME_ASSETS if symbol in asset_regimes}
    if not available:
        raise ValueError("No market-regime assets were analyzed.")
    weight_total = sum(REGIME_ASSETS[symbol] for symbol in available)
    score = sum(available[symbol]["score"] * REGIME_ASSETS[symbol] for symbol in available) / weight_total
    spy_volatility = available.get("SPY", {}).get("volatility_regime", "NORMAL")

    if spy_volatility in REGIME["high_volatility_states"]:
        market_regime = "HIGH_VOLATILITY"
        trading_posture = "DEFENSIVE"
    elif score >= REGIME["bull_bear_threshold"]:
        market_regime = "BULL"
        trading_posture = "RISK_ON"
    elif score <= -REGIME["bull_bear_threshold"]:
        market_regime = "BEAR"
        trading_posture = "DEFENSIVE"
    else:
        market_regime = "SIDEWAYS"
        trading_posture = "SELECTIVE"

    technology_regime = available.get("XLK", {"bias": "UNKNOWN"})["bias"]
    return {
        "assets": available,
        "market_score": round(score, 2),
        "market_regime": market_regime,
        "trading_posture": trading_posture,
        "market_volatility_regime": spy_volatility,
        "technology_sector_bias": technology_regime,
        "data_sources": "Alpaca IEX daily bars: SPY, QQQ, XLK",
    }


def analyze_market_regime():
    """Fetch daily ETF data and calculate the current market regime."""
    engine = MultiTimeframeDataEngine()
    asset_regimes = {}
    for symbol in REGIME_ASSETS:
        data = engine.fetch_bars(symbol, "1D", days=REGIME["lookback_days"], mode="historical")
        result = analyze_timeframe(data)
        if result is not None:
            asset_regimes[symbol] = build_asset_regime(result)
    return build_market_regime(asset_regimes)


def print_market_regime(regime):
    """Print a compact market context report."""
    log.info("=" * 70)
    log.info("MARKET REGIME ENGINE")
    log.info("=" * 70)
    for symbol in REGIME_ASSETS:
        asset = regime["assets"].get(symbol)
        if asset:
            log.info(f"{symbol:4} | {asset['bias']:8} | Score={asset['score']:+.2f} | Vol={asset['volatility_regime']}")
    log.info("-" * 70)
    log.info(f"Market Regime      : {regime['market_regime']}")
    log.info(f"Market Score       : {regime['market_score']:+.2f}/100")
    log.info(f"Trading Posture    : {regime['trading_posture']}")
    log.info(f"SPY Volatility     : {regime['market_volatility_regime']}")
    log.info(f"Technology Sector  : {regime['technology_sector_bias']}")
    log.info(f"Data Sources       : {regime['data_sources']}")


def main():
    print_market_regime(analyze_market_regime())


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "market_regime")
