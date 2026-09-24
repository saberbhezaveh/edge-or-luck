"""Market and sector regime assessment using daily Alpaca ETF data."""

import logging
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.mtf_alignment import _clamp
from analysis.mtf_technical import analyze_timeframe, safe_float
from core.config import CONFIG
from core.timestamps import now
from data import fred
from data.multi_timeframe import MultiTimeframeDataEngine

log = logging.getLogger("analysis.market_regime")


REGIME = CONFIG["regime"]
REGIME_ASSETS = dict(REGIME["assets"])
VIX = REGIME["vix"]
UNKNOWN = "UNKNOWN"


def build_asset_regime(result):
    """Normalize one daily technical analysis to a directional market score."""
    trend = result["trend"]
    momentum = result["momentum"]
    volatility = result["volatility"]
    trend_score = _clamp(safe_float(trend["trend_strength"]))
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


def ordinal(number):
    """1st, 2nd, 3rd, 4th ... 11th, 12th, 13th."""
    number = int(round(number))
    suffix = "th" if 10 <= number % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def vix_state(percentile):
    """Where this reading sits in its own year, named the way [volatility] names one."""
    if percentile is None:
        return UNKNOWN
    thresholds = VIX["thresholds"]
    if percentile >= thresholds["extreme"]:
        return "EXTREME"
    if percentile >= thresholds["high"]:
        return "HIGH"
    if percentile <= thresholds["low"]:
        return "LOW"
    return "NORMAL"


def build_vix(series, at=None):
    """The market's own fear reading as it stood at `at`, and where it sits in its year.

    Reported, not acted on. The regime label still comes from what SPY, QQQ and
    XLK are doing; letting VIX move that label is a change to live decisions
    and has no evidence behind it yet (phases 5 and 7). What it does do is let
    a report say the two disagree.
    """
    at = now() if at is None else at
    if series is None or len(series) == 0:
        return {"vix": None, "vix_observed_on": None, "vix_percentile": None, "vix_state": UNKNOWN}
    latest = fred.as_of(series, at)
    if latest is None:
        return {"vix": None, "vix_observed_on": None, "vix_percentile": None, "vix_state": UNKNOWN}
    percentile = fred.percentile(series, at, VIX["percentile_sessions"])
    return {
        "vix": round(latest["value"], 2),
        "vix_observed_on": latest["observed_on"],
        "vix_percentile": percentile,
        "vix_state": vix_state(percentile),
    }


def build_market_regime(asset_regimes, vix=None):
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

    technology_regime = available.get("XLK", {"bias": UNKNOWN})["bias"]
    vix = vix if vix is not None else build_vix(None)
    sources = "Alpaca IEX daily bars: SPY, QQQ, XLK"
    if vix["vix"] is not None:
        sources += f"; FRED {VIX['series']} (close of {vix['vix_observed_on']})"
    return {
        "assets": available,
        "market_score": round(score, 2),
        "market_regime": market_regime,
        "trading_posture": trading_posture,
        "market_volatility_regime": spy_volatility,
        "technology_sector_bias": technology_regime,
        **vix,
        "data_sources": sources,
    }


def load_vix(at=None):
    """The VIX series from the cache or FRED; a missing one is reported, not fatal."""
    try:
        series = fred.series(VIX["series"], VIX["cache_file"], max_age_days=VIX["max_age_days"])
    except Exception as error:
        log.warning("No %s reading available: %s", VIX["series"], error)
        return build_vix(None, at)
    return build_vix(series, at)


def analyze_market_regime(at=None):
    """Fetch daily ETF data and calculate the current market regime."""
    engine = MultiTimeframeDataEngine()
    asset_regimes = {}
    for symbol in REGIME_ASSETS:
        data = engine.fetch_bars(symbol, "1D", days=REGIME["lookback_days"], mode="historical")
        result = analyze_timeframe(data, "1D", daily=data)
        if result is not None:
            asset_regimes[symbol] = build_asset_regime(result)
    return build_market_regime(asset_regimes, load_vix(at))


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
    if regime.get("vix") is None:
        log.info("VIX                : unavailable")
    else:
        log.info(f"VIX                : {regime['vix']:.2f} "
                 f"({regime['vix_state']}, {ordinal(regime['vix_percentile'])} percentile of "
                 f"{VIX['percentile_sessions']} sessions, close of {regime['vix_observed_on']})")
    log.info(f"Technology Sector  : {regime['technology_sector_bias']}")
    log.info(f"Data Sources       : {regime['data_sources']}")


def main():
    print_market_regime(analyze_market_regime())


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "market_regime")
