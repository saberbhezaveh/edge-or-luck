"""Market and sector regime assessment using daily Alpaca ETF data."""

import logging
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.mtf_alignment import _clamp
from analysis.mtf_technical import analyze_timeframe, safe_float
from analysis.breadth import analyze_breadth, build_breadth
from analysis.correlation import analyze_correlation, build_correlation, print_correlation
from analysis.intermarket import analyze_intermarket, build_intermarket, print_intermarket
from analysis.sectors import analyze_sectors, build_sector_rotation
from core.config import CONFIG
from core.text import ordinal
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


def build_market_regime(asset_regimes, vix=None, sectors=None, breadth=None, intermarket=None,
                        correlation=None):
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
    sectors = sectors if sectors is not None else build_sector_rotation([])
    sources = "Alpaca IEX daily bars: SPY, QQQ, XLK"
    if vix["vix"] is not None:
        sources += f"; FRED {VIX['series']} (close of {vix['vix_observed_on']})"
    if sectors["sectors"]:
        sources += f"; {len(sectors['sectors'])} sector ETFs against SPY (close of {sectors['sectors_as_of']})"
    correlation = correlation if correlation is not None else build_correlation({})
    if correlation["average_correlation"] is not None:
        sources += (f"; correlation of {len(correlation['correlation_symbols'])} names over "
                    f"{correlation['correlation_window_sessions']} sessions")
    intermarket = intermarket if intermarket is not None else build_intermarket({})
    named = [name for name, item in intermarket["intermarket"].items() if item["value"] is not None]
    if named:
        sources += f"; intermarket: {', '.join(named)}"
    breadth = breadth if breadth is not None else build_breadth({})
    if breadth["breadth_members"]:
        sources += (f"; breadth over {breadth['breadth_members']} members of "
                    f"{breadth['breadth_universe']} (close of {breadth['breadth_as_of']})")
    return {
        "assets": available,
        "market_score": round(score, 2),
        "market_regime": market_regime,
        "trading_posture": trading_posture,
        "market_volatility_regime": spy_volatility,
        "technology_sector_bias": technology_regime,
        **vix,
        **sectors,
        **breadth,
        **intermarket,
        **correlation,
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


def load_sectors(at=None, engine=None):
    """The sector ranking; a failure is reported, not fatal to the regime."""
    try:
        return analyze_sectors(at, engine)
    except Exception as error:
        log.warning("No sector ranking available: %s", error)
        return build_sector_rotation([])


def load_breadth(at=None, engine=None):
    """How many names are doing well; a failure is reported, not fatal."""
    try:
        return analyze_breadth(at, engine)
    except Exception as error:
        log.warning("No breadth reading available: %s", error)
        return build_breadth({})


def load_intermarket(at=None, engine=None):
    """Rates, the dollar and commodities; a failure is reported, not fatal."""
    try:
        return analyze_intermarket(at, engine)
    except Exception as error:
        log.warning("No intermarket reading available: %s", error)
        return build_intermarket({})


def load_correlation(at=None, engine=None):
    """How much the universe is really one trade; a failure is reported, not fatal."""
    try:
        return analyze_correlation(at, engine)
    except Exception as error:
        log.warning("No correlation reading available: %s", error)
        return build_correlation({})


def analyze_market_regime(at=None):
    """Fetch daily ETF data and calculate the current market regime."""
    engine = MultiTimeframeDataEngine()
    asset_regimes = {}
    for symbol in REGIME_ASSETS:
        data = engine.fetch_bars(symbol, "1D", days=REGIME["lookback_days"], mode="historical")
        result = analyze_timeframe(data, "1D", daily=data)
        if result is not None:
            asset_regimes[symbol] = build_asset_regime(result)
    return build_market_regime(asset_regimes, load_vix(at), load_sectors(at, engine),
                               load_breadth(at, engine), load_intermarket(at, engine),
                               load_correlation(at, engine))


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
    if regime.get("average_correlation") is not None:
        print_correlation(regime)
    if any(item["value"] is not None for item in regime.get("intermarket", {}).values()):
        print_intermarket(regime)
    if regime.get("breadth_members"):
        shortest = min(CONFIG["breadth"]["ma_periods"])
        longest = max(CONFIG["breadth"]["ma_periods"])
        log.info(f"Breadth            : {regime[f'above_ma{shortest}_pct']:.1f}% above MA{shortest}, "
                 f"{regime[f'above_ma{longest}_pct']:.1f}% above MA{longest} "
                 f"({regime['breadth_members']} members of {regime['breadth_universe']})")
        log.info(f"Advance / Decline  : {regime['advancers']} up, {regime['decliners']} down; "
                 f"breadth is {regime['breadth_trend']}")
    else:
        log.info("Breadth            : unavailable")
    if regime.get("sectors"):
        log.info(f"Sector Leaders     : {', '.join(regime['sector_leaders'])}")
        log.info(f"Sector Laggards    : {', '.join(regime['sector_laggards'])}")
        for item in regime["sectors"]:
            momentum = " n/a" if item["momentum"] is None else f"{item['momentum']:+.2f}"
            log.info(f"  {item['rank']:2}. {item['symbol']:4} {item['sector']:22} "
                     f"ratio {item['ratio']:6.2f}  1M {momentum:>6}  {item['phase']}")
    else:
        log.info("Sectors            : unavailable")
    log.info(f"Data Sources       : {regime['data_sources']}")


def main():
    from db.database import open_database
    from db.journal import record_regime, recording

    from analysis.intraday_regime import analyze_intraday_regime, print_intraday_regime
    from db.journal import record_intraday_regime

    regime = analyze_market_regime()
    print_market_regime(regime)
    day = analyze_intraday_regime(members=CONFIG["breadth"]["symbols"])
    print_intraday_regime(day)
    connection = open_database()
    with recording(connection, "scan", notes="market_regime") as run_id:
        rows = record_regime(connection, run_id, regime)
        record_intraday_regime(connection, run_id, day)
    log.info("Recorded %d regime rows (market, names, sectors) plus the shape of the day.", rows)


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "market_regime")
