"""The technical brain answers in the contract, and says nothing it cannot support."""
import pandas as pd
import pytest

import brains.technical as technical
from analysis.entry_risk import build_entry_risk_plan
from analysis.mtf_alignment import build_mtf_alignment
from analysis.mtf_technical import analyze_timeframes
from core.config import CONFIG
from core.signal import LONG, NEUTRAL, SHORT, BrainSignal, Reason, SignalError, horizon_for
from db import journal
from db.database import connect, migrate
from tests.conftest import load_bars

AT = pd.Timestamp("2026-09-23 20:00", tz="UTC")
USED = ["1D", "1H", "5Min"]


@pytest.fixture
def results():
    data = {"1D": load_bars("bars_1d_uptrend.csv"),
            "1H": load_bars("bars_1h_rth.csv"),
            "5Min": load_bars("bars_5min_rth.csv")}
    return analyze_timeframes(data, USED)


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


def alignment(score=55.0, confidence_score=62.0, bias="BULLISH"):
    return {
        "MTF_Alignment_Score": score, "confidence_score": confidence_score, "confidence": "MODERATE",
        "alignment": f"MODERATE {bias} ALIGNMENT", "agreement": 0.78, "conflict_ratio": 0.05,
        "volume_confirmation": 0.5, "weight_used": 1.0, "conflict_level": "LOW",
        "pullback_risk": "LOW", "reversal_risk": "LOW",
        "HTF_Bias": bias, "HTF_Bias_Score": score, "Intermediate_Bias": bias,
        "Intermediate_Bias_Score": score, "Execution_Bias": bias, "Execution_Bias_Score": score,
        "timeframes": {"5Min": {"bias": bias, "bias_score": score, "volume_confirmation": 0.5,
                                "complete_bar_timestamp": AT - pd.Timedelta(minutes=5)}},
    }


# ---------------------------------------------------------------- the criterion

def test_the_technical_brain_returns_a_brain_signal(results):
    signal = technical.technical_signal("AAPL", results, created_at=AT)
    assert isinstance(signal, BrainSignal)
    assert (signal.brain, signal.symbol, signal.version) == ("technical", "AAPL", technical.VERSION)


# ------------------------------------------- the score is the MTF score, unchanged

def test_the_score_is_the_mtf_alignment_score_and_nothing_else(results):
    """No second formula is layered on weights that have never been validated."""
    mtf = build_mtf_alignment(results)
    assert technical.technical_signal("AAPL", results, created_at=AT).score == mtf["MTF_Alignment_Score"]


@pytest.mark.parametrize("score, direction", [(55.0, LONG), (-55.0, SHORT), (0.0, NEUTRAL)])
def test_the_direction_follows_the_score(score, direction):
    bias = "BULLISH" if score > 0 else "BEARISH" if score < 0 else "NEUTRAL"
    signal = technical.signal_from_alignment("AAPL", alignment(score=score, bias=bias), AT, AT)
    assert signal.direction == direction


def test_confidence_is_the_brains_own_not_the_mtf_confidence_score():
    """The MTF confidence mixes |score| in; this brain keeps strength and certainty apart."""
    loud = technical.signal_from_alignment("AAPL", alignment(confidence_score=95.0), AT, AT)
    quiet = technical.signal_from_alignment("AAPL", alignment(confidence_score=5.0), AT, AT)
    assert loud.confidence == quiet.confidence


def test_a_bearish_read_can_actually_argue_for_a_short():
    """The phase-2 bug was a score that could never go negative. It can."""
    signal = technical.signal_from_alignment("AAPL", alignment(score=-72.0, bias="BEARISH"), AT, AT)
    assert signal.direction == SHORT and signal.is_actionable and signal.weighted_score < 0


# ---------------------------------------------------------------- horizon

def test_the_horizon_follows_the_holding_limit_rather_than_being_written_down(monkeypatch):
    monkeypatch.setattr(technical, "horizon_minutes", lambda: 120)
    assert technical.signal_from_alignment("AAPL", alignment(), AT, AT).horizon == "intraday"
    monkeypatch.setattr(technical, "horizon_minutes", lambda: 120 * 40)
    assert technical.signal_from_alignment("AAPL", alignment(), AT, AT).horizon == "20d"


def test_todays_holding_limit_is_an_intraday_horizon():
    assert horizon_for(journal.horizon_minutes()) == "intraday"
    assert CONFIG["backtest"]["max_holding_bars"] * 5 <= CONFIG["volatility"]["bars_per_session"]["1Min"]


# ---------------------------------------------------------------- why, and where from

def test_every_analysed_timeframe_gets_its_own_reason_and_source(results):
    signal = technical.technical_signal("AAPL", results, created_at=AT)
    for timeframe in USED:
        assert f"bias_{timeframe.lower()}" in signal.reason_codes
    assert {source.ref for source in signal.sources} >= {f"AAPL {timeframe} bars" for timeframe in USED}
    assert any(source.kind == "config" for source in signal.sources)


def test_the_structural_reasons_are_always_there(results):
    codes = technical.technical_signal("AAPL", results, created_at=AT).reason_codes
    assert {"mtf_alignment", "htf_bias", "intermediate_bias", "execution_bias",
            "volume_confirmation"} <= set(codes)


def test_conflict_and_risk_are_reported_only_when_they_are_not_low():
    quiet = technical.signal_from_alignment("AAPL", alignment(), AT, AT)
    assert {"conflict", "reversal_risk", "pullback_risk"}.isdisjoint(quiet.reason_codes)

    noisy = alignment()
    noisy.update(conflict_level="HIGH", reversal_risk="HIGH", pullback_risk="ELEVATED")
    codes = technical.signal_from_alignment("AAPL", noisy, AT, AT).reason_codes
    assert {"conflict", "reversal_risk", "pullback_risk"} <= set(codes)


def test_a_source_is_dated_when_its_bar_closed_not_when_it_opened(results):
    """A 5Min bar stamped 19:55 was only complete at 20:00 -- the later moment is the honest one."""
    signal = technical.technical_signal("AAPL", results, created_at=AT)
    five_min = next(source for source in signal.sources if source.ref.endswith("5Min bars"))
    opened = results["5Min"]["complete_bar_timestamp"]
    assert five_min.as_of == opened + pd.Timedelta(minutes=5)
    assert all(source.as_of is None or source.as_of <= signal.created_at for source in signal.sources)


def test_data_as_of_is_the_newest_bar_behind_the_signal(results):
    signal = technical.technical_signal("AAPL", results, created_at=AT)
    assert signal.data_as_of == max(source.as_of for source in signal.sources if source.as_of is not None)
    assert signal.data_as_of <= signal.created_at


# ---------------------------------------------------------------- not knowing

def test_with_nothing_to_read_the_brain_says_so_instead_of_guessing():
    signal = technical.technical_signal("AAPL", {"1D": None, "5Min": None}, created_at=AT)
    assert signal.abstain and signal.direction == NEUTRAL and signal.score == 0.0
    assert signal.weighted_score == 0.0 and not signal.is_actionable
    assert signal.reason_codes == ("no_analysis",)


def test_an_abstention_still_has_a_horizon_and_a_version():
    signal = technical.abstain("AAPL", Reason(code="no_analysis", text="Nothing to read."), AT)
    assert signal.horizon == horizon_for(journal.horizon_minutes()) and signal.version == technical.VERSION


def test_a_partial_alignment_is_refused_rather_than_half_explained():
    with pytest.raises(SignalError, match="not a complete MTF alignment"):
        technical.signal_from_alignment("AAPL", {"MTF_Alignment_Score": 55.0, "confidence_score": 62.0}, AT, AT)


# ---------------------------------------------------------------- the two ways in

def test_the_plan_and_the_results_produce_the_same_signal(results):
    plan = build_entry_risk_plan(results)
    assert technical.signal_from_plan("AAPL", plan, created_at=AT) == \
           technical.technical_signal("AAPL", results, created_at=AT)


def test_a_real_signal_survives_the_record(db, results):
    run = journal.start_run(db, "test", started_at=AT)
    signal = technical.technical_signal("AAPL", results, created_at=AT)
    row = db.execute("SELECT * FROM brain_signals WHERE id = ?",
                     (journal.record_signal(db, run, signal),)).fetchone()
    assert BrainSignal.from_row(row) == signal


def test_logging_a_decision_also_records_what_the_brain_said(db, results, monkeypatch, tmp_path):
    import analysis.signal_logger as signal_logger

    # The fixture bars are from July; judged from today, during a session, they
    # would be stale enough to abstain. Judge them from their own moment.
    plan = build_entry_risk_plan(results)
    monkeypatch.setattr(technical, "now", lambda: plan["data_as_of"] + pd.Timedelta(minutes=1))
    monkeypatch.setattr(signal_logger, "DEFAULT_LOG_PATH", tmp_path / "signals.csv")
    run = journal.start_run(db, "test", started_at=AT)
    decision_id, _, _ = signal_logger.record_and_log(db, run, "AAPL", plan)
    row = db.execute("SELECT * FROM brain_signals WHERE decision_id = ?", (decision_id,)).fetchone()
    assert row is not None and row["brain"] == "technical"
    assert BrainSignal.from_row(row).score == build_mtf_alignment(results)["MTF_Alignment_Score"]
