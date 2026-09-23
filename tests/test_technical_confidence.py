"""Confidence, and the "I don't know" it makes possible.

Confidence here answers a different question from the score. The score says
how strongly the evidence leans; confidence says how much of the evidence
there was, how much of it agreed, how fresh it was, and whether the timeframes
contradicted each other. Below [brains].min_confidence the brain names no side
at all -- an abstention costs nothing, a weak direction costs a trade.
"""
import pandas as pd
import pytest

import brains.technical as technical
from core.config import CONFIG
from core.signal import NEUTRAL
from data.market_calendar import get_calendar

BRAINS = CONFIG["brains"]
OPEN = pd.Timestamp("2026-09-16 14:00", tz="UTC")       # 10:00 ET, mid-session
CLOSED = pd.Timestamp("2026-09-16 23:00", tz="UTC")     # after the close


def alignment(score=55.0, agreement=0.9, conflict=0.0, weight=1.0, volume=1.0,
              reversal="LOW", pullback="LOW", bias="BULLISH", bar=None):
    return {
        "MTF_Alignment_Score": score, "confidence_score": 62.0, "confidence": "MODERATE",
        "alignment": f"MODERATE {bias} ALIGNMENT", "agreement": agreement, "conflict_ratio": conflict,
        "volume_confirmation": volume, "weight_used": weight, "conflict_level": "LOW",
        "pullback_risk": pullback, "reversal_risk": reversal,
        "HTF_Bias": bias, "HTF_Bias_Score": score, "Intermediate_Bias": bias,
        "Intermediate_Bias_Score": score, "Execution_Bias": bias, "Execution_Bias_Score": score,
        "timeframes": {"5Min": {"bias": bias, "bias_score": score, "volume_confirmation": volume,
                                "complete_bar_timestamp": bar or (OPEN - pd.Timedelta(minutes=5))}},
    }


def confidence(**changes):
    at = changes.pop("at", CLOSED)
    as_of = changes.pop("as_of", at)
    return technical.technical_confidence(alignment(**changes), as_of, at)


# ---------------------------------------------------------------- what it is not

def test_confidence_does_not_depend_on_the_score():
    """Strength is the score. Certainty is a different question."""
    weak, _ = confidence(score=3.0)
    strong, _ = confidence(score=95.0)
    assert weak == strong


def test_confidence_does_not_use_the_mtf_confidence_score():
    high = alignment()
    high["confidence_score"] = 95.0
    low = alignment()
    low["confidence_score"] = 5.0
    assert technical.technical_confidence(high, CLOSED, CLOSED)[0] == \
           technical.technical_confidence(low, CLOSED, CLOSED)[0]


# ---------------------------------------------------------------- what it is

def test_more_of_the_weight_agreeing_means_more_confidence():
    assert confidence(agreement=1.0)[0] > confidence(agreement=0.6)[0]


def test_weight_leaning_the_other_way_is_subtracted_not_averaged():
    plain, factors = confidence(agreement=0.8, conflict=0.0)
    against, opposed = confidence(agreement=0.8, conflict=0.3)
    assert opposed["net_agreement"] == pytest.approx(0.5)
    assert against < plain


def test_conflict_that_outweighs_agreement_leaves_nothing():
    assert confidence(agreement=0.3, conflict=0.6)[1]["net_agreement"] == 0.0


def test_evidence_that_was_not_there_cannot_make_the_brain_sure():
    full, _ = confidence(weight=1.0)
    half, factors = confidence(weight=0.5)
    assert factors["coverage"] == 0.5 and half == pytest.approx(full / 2)


def test_volume_confirmation_trims_confidence_but_only_a_little():
    confirmed, _ = confidence(volume=1.0)
    silent, factors = confidence(volume=0.0)
    assert factors["volume"] == pytest.approx(1 - BRAINS["volume_weight"])
    assert silent == pytest.approx(confirmed * (1 - BRAINS["volume_weight"]))


# ---------------------------------------------------------------- structure

def test_a_high_reversal_risk_costs_what_the_config_says():
    penalty = BRAINS["structure_penalty"]
    assert confidence(reversal="HIGH")[1]["structure"] == pytest.approx(penalty["high_reversal"])
    assert confidence(pullback="ELEVATED")[1]["structure"] == pytest.approx(penalty["elevated_pullback"])
    assert confidence(reversal="HIGH", pullback="HIGH")[1]["structure"] == pytest.approx(
        penalty["high_reversal"] * penalty["elevated_pullback"])


# ---------------------------------------------------------------- freshness

def test_between_sessions_the_age_of_the_last_bar_costs_nothing():
    """After the close, the last bar of the day IS the newest thing there is."""
    stale = CLOSED - pd.Timedelta(hours=7)
    assert confidence(at=CLOSED, as_of=stale)[1]["freshness"] == 1.0


def test_during_the_session_a_bar_older_than_the_limit_costs_proportionally():
    limit = CONFIG["validation"]["stale_after_minutes"]["5Min"]
    fresh = confidence(at=OPEN, as_of=OPEN - pd.Timedelta(minutes=limit))
    late = confidence(at=OPEN, as_of=OPEN - pd.Timedelta(minutes=2 * limit))
    assert fresh[1]["freshness"] == 1.0
    assert late[1]["freshness"] == pytest.approx(0.5)


def test_the_limit_comes_from_the_fastest_timeframe_that_was_read():
    align = alignment()
    align["timeframes"]["1Min"] = dict(align["timeframes"]["5Min"])
    limit = CONFIG["validation"]["stale_after_minutes"]["1Min"]
    _, factors = technical.technical_confidence(align, OPEN - pd.Timedelta(minutes=2 * limit), OPEN)
    assert factors["freshness"] == pytest.approx(0.5)


def test_no_data_at_all_means_no_confidence():
    assert technical.technical_confidence(alignment(), None, OPEN)[0] == 0.0


def test_the_market_calendar_decides_whether_age_matters():
    calendar = get_calendar()
    assert calendar.is_open(OPEN) and not calendar.is_open(CLOSED)


# ---------------------------------------------------------------- the range

@pytest.mark.parametrize("changes", [
    {}, {"agreement": 0.0}, {"agreement": 1.0, "conflict": 1.0}, {"weight": 0.01},
    {"volume": 0.0, "reversal": "HIGH", "pullback": "HIGH", "agreement": 1.0},
])
def test_confidence_always_lands_between_zero_and_one(changes):
    value, _ = confidence(**changes)
    assert 0.0 <= value <= 1.0


# ---------------------------------------------------------------- "I don't know"

def test_on_ambiguous_evidence_the_brain_abstains_instead_of_naming_a_side():
    """The criterion for this task: no direction, not a weak one."""
    signal = technical.signal_from_alignment(
        "AAPL", alignment(score=18.0, agreement=0.35, conflict=0.15), CLOSED, CLOSED)
    assert signal.abstain and signal.direction == NEUTRAL and signal.score == 0.0
    assert signal.weighted_score == 0.0 and not signal.is_actionable


def test_the_withheld_read_is_kept_in_a_reason_so_nothing_is_lost():
    signal = technical.signal_from_alignment(
        "AAPL", alignment(score=18.0, agreement=0.35, conflict=0.15), CLOSED, CLOSED)
    withheld = next(reason for reason in signal.reasons if reason.code == "low_confidence")
    assert "+18.0" in withheld.text and "LONG" in withheld.text
    assert f"{BRAINS['min_confidence']:.2f}" in withheld.text


def test_an_abstention_still_reports_the_confidence_that_caused_it_and_its_sources():
    signal = technical.signal_from_alignment(
        "AAPL", alignment(score=18.0, agreement=0.35, conflict=0.15), CLOSED, CLOSED)
    assert 0.0 < signal.confidence < BRAINS["min_confidence"]
    assert signal.sources and "confidence" in signal.reason_codes


def test_with_enough_agreement_the_brain_does_name_a_side():
    signal = technical.signal_from_alignment("AAPL", alignment(score=18.0, agreement=0.95), CLOSED, CLOSED)
    assert not signal.abstain and signal.is_actionable and signal.score == 18.0


def test_the_threshold_is_the_only_thing_that_decides(monkeypatch):
    align = alignment(score=55.0, agreement=0.95)
    monkeypatch.setattr(technical, "BRAINS", {**BRAINS, "min_confidence": 0.99})
    assert technical.signal_from_alignment("AAPL", align, CLOSED, CLOSED).abstain
    monkeypatch.setattr(technical, "BRAINS", {**BRAINS, "min_confidence": 0.0})
    assert not technical.signal_from_alignment("AAPL", align, CLOSED, CLOSED).abstain


def test_the_confidence_reason_names_the_weakest_factor():
    signal = technical.signal_from_alignment("AAPL", alignment(weight=0.2, agreement=0.95), CLOSED, CLOSED)
    reason = next(r for r in signal.reasons if r.code == "confidence")
    assert "the weakest is coverage" in reason.text
