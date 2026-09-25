"""The market's state in the one shape every brain speaks -- and what it costs to be unsure."""
import json

import pandas as pd
import pytest

import analysis.risk_engine as risk_engine


def _evaluate(*args, **kwargs):
    """These tests vary the regime, not the day. An unknown day type halves the
    size by design, so it is named here to keep that axis still."""
    kwargs.setdefault("day_type", "TREND_UP")
    return risk_engine.evaluate_trade(*args, **kwargs)
import brains.regime as regime
from brains.regime import (_agreement, breadth_factor, calm_factor, coverage_factor,
                           regime_confidence, regime_signal, sector_factor)
from core.config import CONFIG
from core.signal import LONG, NEUTRAL, SHORT, BrainSignal

BRAIN_CONFIG = CONFIG["regime"]["brain"]
SIZE = CONFIG["risk"]["regime_size_multiplier"]
AT = pd.Timestamp("2026-09-22 20:00", tz="UTC")


def reading(score=76.0, above=100.0, members=16, sectors_up=11, vix_state="NORMAL",
            assets=("SPY", "QQQ", "XLK")):
    period = min(CONFIG["breadth"]["ma_periods"])
    sectors = [{"symbol": f"XL{i}", "sector": f"S{i}", "ratio": 105.0 if i < sectors_up else 95.0,
                "momentum": 1.0, "relative_return_pct": 1.0, "phase": "LEADING", "sessions": 200,
                "as_of": "2026-09-22", "rank": i + 1} for i in range(11)]
    return {
        "assets": {symbol: {"bias": "BULLISH", "score": score, "trend": "BULLISH",
                            "momentum": "BULLISH", "volatility_regime": "NORMAL",
                            "complete_bar_timestamp": AT} for symbol in assets},
        "market_score": score, "market_regime": "BULL", "trading_posture": "RISK_ON",
        "market_volatility_regime": "NORMAL", "technology_sector_bias": "BULLISH",
        "vix": 14.0, "vix_observed_on": "2026-09-22", "vix_percentile": 2.0, "vix_state": vix_state,
        f"above_ma{period}_pct": above, "breadth_members": members, "breadth_trend": "STEADY",
        "breadth_universe": "test", "breadth_as_of": "2026-09-22",
        "sectors": sectors, "sector_leaders": ["XL0"], "sector_laggards": ["XL10"],
        "sectors_as_of": "2026-09-22",
        "yield_curve_bps": 25.0, "curve_state": "STEEP",
        "average_correlation": 0.14, "correlation_state": "LOW",
    }


# ---------------------------------------------------------------- the score

def test_the_score_is_the_regimes_own_and_nothing_else():
    assert regime_signal(reading(score=76.0), AT).score == 76.0


@pytest.mark.parametrize("score, above, sectors_up, direction", [
    (76.0, 100.0, 11, LONG), (-76.0, 0.0, 0, SHORT),
])
def test_the_direction_is_the_sign_of_that_score(score, above, sectors_up, direction):
    """With the evidence behind it either way -- a score the instruments deny is withheld."""
    signal = regime_signal(reading(score=score, above=above, sectors_up=sectors_up), AT)
    assert signal.direction == direction and signal.score == score


def test_the_symbol_horizon_and_version_come_from_the_configuration():
    signal = regime_signal(reading(), AT)
    assert signal.symbol == BRAIN_CONFIG["symbol"] and signal.horizon == BRAIN_CONFIG["horizon"]
    assert signal.brain == "regime" and signal.version == regime.VERSION


# ---------------------------------------------------------------- evidence, not shares

@pytest.mark.parametrize("share, score, expected", [
    (1.0, 10.0, 1.0), (0.5, 10.0, 0.0), (0.0, 10.0, -1.0),
    (1.0, -10.0, -1.0), (0.0, -10.0, 1.0), (0.4, 0.0, 0.0),
])
def test_a_share_of_one_half_says_nothing_rather_than_half_confirming(share, score, expected):
    assert _agreement(share, score) == pytest.approx(expected)


def test_breadth_agreeing_with_a_bull_score_is_evidence_for_it():
    assert breadth_factor(reading(score=10.0, above=100.0), 10.0) == pytest.approx(1.0)
    assert breadth_factor(reading(score=10.0, above=0.0), 10.0) == pytest.approx(-1.0)


def test_the_same_breadth_is_evidence_against_a_bear_score():
    assert breadth_factor(reading(score=-10.0, above=100.0), -10.0) == pytest.approx(-1.0)


def test_sectors_leaning_the_same_way_are_evidence_for_the_score():
    assert sector_factor(reading(sectors_up=11), 10.0) == pytest.approx(1.0)
    assert sector_factor(reading(sectors_up=0), 10.0) == pytest.approx(-1.0)


def test_an_instrument_with_nothing_to_say_is_not_evidence():
    assert breadth_factor(reading(members=0), 10.0) is None
    without = reading()
    without["sectors"] = []
    assert sector_factor(without, 10.0) is None


# ---------------------------------------------------------------- the other factors

def test_a_bull_score_in_a_frightened_market_costs():
    assert calm_factor(reading(vix_state="EXTREME"), 10.0) == BRAIN_CONFIG["vix_contradiction"]
    assert calm_factor(reading(vix_state="HIGH"), 10.0) == BRAIN_CONFIG["vix_contradiction"]


def test_a_bear_score_in_a_calm_market_costs_too():
    assert calm_factor(reading(vix_state="LOW"), -10.0) == BRAIN_CONFIG["vix_contradiction"]


def test_a_fear_gauge_that_agrees_costs_nothing():
    assert calm_factor(reading(vix_state="LOW"), 10.0) == 1.0
    assert calm_factor(reading(vix_state="HIGH"), -10.0) == 1.0


def test_no_fear_gauge_at_all_is_missing_evidence_not_agreement():
    assert calm_factor(reading(vix_state="UNKNOWN"), 10.0) is None
    _, factors, _ = regime_confidence(reading(vix_state="UNKNOWN"))
    assert factors["calm"] == BRAIN_CONFIG["missing_evidence"]


def test_coverage_is_the_share_of_the_regimes_own_weight_that_was_analysed():
    assert coverage_factor(reading()) == pytest.approx(1.0)
    assert coverage_factor(reading(assets=("SPY",))) == pytest.approx(0.5)
    assert coverage_factor({"assets": {}}) == 0.0


def test_a_missing_corroborator_costs_through_its_own_factor():
    _, factors, evidence = regime_confidence(reading(members=0))
    assert factors["corroborators"] == pytest.approx(0.5)
    assert evidence["breadth"] is None


# ---------------------------------------------------------------- confidence

def test_everything_agreeing_gives_full_confidence():
    confidence, _, _ = regime_confidence(reading(above=100.0, sectors_up=11, vix_state="LOW"))
    assert confidence == pytest.approx(1.0)


def test_everything_disagreeing_gives_none():
    confidence, _, _ = regime_confidence(reading(above=0.0, sectors_up=0, vix_state="LOW"))
    assert confidence == pytest.approx(0.0)


def test_silence_sits_in_the_middle():
    confidence, _, _ = regime_confidence(reading(above=50.0, sectors_up=5.5, vix_state="LOW"))
    assert 0.4 < confidence < 0.6


def test_confidence_is_not_the_agreement_of_three_tech_heavy_assets():
    """SPY, QQQ and XLK agreeing is the same evidence three times, not three reasons."""
    loud = reading(score=100.0)
    quiet = reading(score=5.0)
    assert regime_confidence(loud)[0] == pytest.approx(regime_confidence(quiet)[0])


# ---------------------------------------------------------------- "I don't know"

def contradicted():
    return reading(above=0.0, sectors_up=0, vix_state="EXTREME")


def test_a_score_the_other_instruments_contradict_is_withheld():
    signal = regime_signal(contradicted(), AT)
    assert signal.abstain and signal.direction == NEUTRAL and signal.score == 0.0
    assert signal.weighted_score == 0.0


def test_the_withheld_read_is_kept_in_a_reason():
    signal = regime_signal(contradicted(), AT)
    withheld = next(r for r in signal.reasons if r.code == "low_confidence")
    assert "+76.0" in withheld.text and f"{BRAIN_CONFIG['min_confidence']:.2f}" in withheld.text


def test_this_brain_uses_its_own_threshold_not_the_technical_one():
    assert BRAIN_CONFIG["min_confidence"] != CONFIG["brains"]["min_confidence"]
    assert 0.0 < BRAIN_CONFIG["min_confidence"] < 1.0


def test_with_no_market_asset_at_all_there_is_no_regime():
    signal = regime_signal({"assets": {}}, AT)
    assert signal.abstain and signal.reason_codes == ("no_regime",) and signal.sources == ()


# ---------------------------------------------------------------- what it says

def test_the_signal_explains_itself_from_every_instrument():
    codes = set(regime_signal(reading(), AT).reason_codes)
    assert {"market_regime", "asset_spy", "asset_qqq", "asset_xlk", "breadth", "sectors",
            "vix", "yield_curve", "correlation", "confidence"} <= codes


def test_the_confidence_reason_separates_the_product_from_the_evidence():
    text = next(r for r in regime_signal(reading(), AT).reasons if r.code == "confidence").text
    assert "coverage" in text and "corroboration" in text
    assert "breadth +1.00" in text and "sectors +1.00" in text


def test_the_signal_names_where_it_looked():
    kinds = {source.kind for source in regime_signal(reading(), AT).sources}
    assert {"bars", "fred", "config"} <= kinds


def test_the_signal_survives_the_record(tmp_path):
    from db import journal
    from db.database import connect, migrate

    connection = connect(":memory:")
    migrate(connection)
    run = journal.start_run(connection, "test", started_at=AT)
    signal = regime_signal(reading(), AT)
    row = connection.execute("SELECT * FROM brain_signals WHERE id = ?",
                             (journal.record_signal(connection, run, signal),)).fetchone()
    assert BrainSignal.from_row(row) == signal
    connection.close()


# ---------------------------------------------------------------- one output

def test_there_is_one_producer_of_the_market_view(monkeypatch):
    """The criterion: the Meta Brain and the Risk Engine read the same thing."""
    monkeypatch.setattr(regime, "analyze_market_regime", lambda at=None: reading())
    signal, view = regime.analyze_regime(AT)
    assert isinstance(signal, BrainSignal)
    assert view["market_regime"] == "BULL" and signal.score == view["market_score"]


# ---------------------------------------------------------------- what the risk engine does with it

def plan():
    return {"action": "LONG", "risk_plan": {"entry": 100.0, "stop_loss": 99.0, "target_1": 101.0,
                                            "target_2": 102.0, "risk_per_share": 1.0,
                                            "reward_risk_target_2": 2.0}}


def account():
    return {"equity": 100_000.0, "daily_realized_pnl": 0.0}


def test_an_abstaining_regime_cuts_the_size():
    """Sizing down on "I don't know" can only lower risk, so it needs no backtest."""
    signal = regime_signal(contradicted(), AT)
    assert signal.abstain
    decision = _evaluate(plan(), "AAPL", account(), market_context=reading(),
                                          regime_signal=signal)
    assert decision["market_size_multiplier"] == SIZE["unknown_regime"]
    assert any("does not know what this market is" in reason for reason in decision["reasons"])


def test_a_regime_the_brain_stands_behind_does_not_cut_it():
    signal = regime_signal(reading(above=100.0, sectors_up=11, vix_state="LOW"), AT)
    assert not signal.abstain
    decision = _evaluate(plan(), "AAPL", account(), market_context=reading(),
                                          regime_signal=signal)
    assert decision["market_size_multiplier"] == 1.0


def test_without_a_signal_the_risk_engine_behaves_exactly_as_before():
    with_none = _evaluate(plan(), "AAPL", account(), market_context=reading())
    assert with_none["market_size_multiplier"] == 1.0
    assert with_none["shares"] > 0
