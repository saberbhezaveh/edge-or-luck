"""The contract every brain speaks in: enforced, not described.

The point of these tests is that an incoherent signal cannot be built, and
that what the contract allows is exactly what the `brain_signals` table
allows -- checked by putting real signals through the real schema.
"""
import json
import sqlite3

import pandas as pd
import pytest

from core import timestamps
from core.config import CONFIG
from core.signal import LONG, NEUTRAL, SHORT, BrainSignal, Reason, SignalError, Source
from db import journal
from db.database import connect, migrate

BAR = pd.Timestamp("2026-09-15 19:55", tz="UTC")       # a complete 5Min bar
MADE = pd.Timestamp("2026-09-15 19:56", tz="UTC")      # the moment the brain answered


def signal(**changes):
    fields = dict(
        brain="technical", symbol="AAPL", score=42.0, confidence=0.61, horizon="intraday",
        version="technical/1.0", data_as_of=BAR, created_at=MADE,
        reasons=[("htf_aligned", "Daily and 1H are both bullish.")],
        sources=[Source(kind="bars", ref="AAPL 5Min bars", as_of=BAR)],
    )
    fields.update(changes)
    return BrainSignal(**fields)


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


@pytest.fixture
def run(db):
    return journal.start_run(db, "test", started_at=MADE)


# ---------------------------------------------------------------- the shape

def test_a_signal_carries_every_field_the_contract_names():
    s = signal()
    assert (s.brain, s.symbol, s.direction, s.score, s.confidence) == ("technical", "AAPL", LONG, 42.0, 0.61)
    assert (s.horizon, s.version, s.abstain) == ("intraday", "technical/1.0", False)
    assert s.data_as_of == BAR and s.created_at == MADE
    assert s.reason_codes == ("htf_aligned",)
    assert s.sources[0].kind == "bars"


def test_a_signal_cannot_be_edited_after_it_is_made():
    with pytest.raises(Exception):
        signal().score = 90.0


def test_a_changed_copy_is_validated_again():
    with pytest.raises(SignalError, match="sign of the score"):
        signal().replace(score=-10.0)
    assert signal().replace(score=-10.0, direction=SHORT).direction == SHORT


def test_brain_and_symbol_are_normalised():
    s = signal(brain="Technical", symbol="aapl")
    assert (s.brain, s.symbol) == ("technical", "AAPL")


def test_a_brain_name_must_be_an_identifier():
    with pytest.raises(SignalError, match="identifier"):
        signal(brain="my brain!")


# ------------------------------------------------- direction is the sign of score

@pytest.mark.parametrize("score, direction", [(42.0, LONG), (-42.0, SHORT), (0.0, NEUTRAL)])
def test_direction_is_derived_from_the_score(score, direction):
    assert signal(score=score, sources=[("bars", "x")]).direction == direction


def test_a_direction_that_disagrees_with_the_score_is_refused():
    with pytest.raises(SignalError, match="direction is the sign of the score"):
        signal(score=42.0, direction=SHORT)
    with pytest.raises(SignalError, match="direction is the sign of the score"):
        signal(score=0.0, direction=LONG)


def test_a_direction_that_agrees_is_accepted():
    assert signal(score=-42.0, direction="short").direction == SHORT


def test_a_weak_view_is_a_direction_with_low_confidence_not_a_neutral():
    weak = signal(score=3.0, confidence=0.05)
    assert weak.direction == LONG and weak.is_actionable
    assert weak.weighted_score == pytest.approx(0.15)


# ---------------------------------------------------------------- abstaining

def test_an_abstention_has_no_score_no_direction_and_no_weight():
    s = BrainSignal.abstained(brain="news", symbol="AAPL", horizon="1d", version="news/0.1",
                              reasons=[("no_feed", "No news source is connected yet.")],
                              data_as_of=BAR, created_at=MADE, confidence=0.2)
    assert (s.score, s.direction, s.abstain) == (0.0, NEUTRAL, True)
    assert s.is_actionable is False
    assert s.weighted_score == 0.0            # "I don't know" never pulls the Meta Brain


def test_an_abstention_may_still_report_the_confidence_that_caused_it():
    assert BrainSignal.abstained(brain="news", symbol="AAPL", horizon="1d", version="v1",
                                 reasons=[("thin", "Too few articles.")], data_as_of=BAR,
                                 created_at=MADE, confidence=0.18).confidence == 0.18


def test_a_brain_cannot_abstain_and_still_score():
    with pytest.raises(SignalError, match="carries no weight"):
        signal(score=42.0, abstain=True)


def test_neutral_without_abstain_is_a_different_answer_from_abstain():
    no_edge = signal(score=0.0)
    assert no_edge.direction == NEUTRAL and no_edge.abstain is False and not no_edge.is_actionable


# ---------------------------------------------------------------- ranges

@pytest.mark.parametrize("score", [100.1, -100.1])
def test_a_score_outside_the_scale_is_refused(score):
    with pytest.raises(SignalError, match="between"):
        signal(score=score)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), None, "42", True])
def test_a_score_that_is_not_a_finite_number_is_refused(bad):
    with pytest.raises(SignalError, match="number"):
        signal(score=bad)


@pytest.mark.parametrize("confidence", [-0.01, 1.01, float("nan")])
def test_confidence_must_be_a_share_between_zero_and_one(confidence):
    with pytest.raises(SignalError):
        signal(confidence=confidence)


def test_the_edges_of_both_scales_are_allowed():
    assert signal(score=100.0, confidence=1.0).score == 100.0
    assert signal(score=-100.0, confidence=0.0).direction == SHORT


# ---------------------------------------------------------------- horizon

def test_the_horizon_must_come_from_the_shared_vocabulary():
    with pytest.raises(SignalError, match="brains..horizons"):
        signal(horizon="one week")


@pytest.mark.parametrize("horizon", CONFIG["brains"]["horizons"])
def test_every_configured_horizon_is_accepted(horizon):
    assert signal(horizon=horizon).horizon == horizon


# ---------------------------------------------------------------- reasons and sources

def test_every_signal_must_say_why():
    with pytest.raises(SignalError, match="gave no reason"):
        signal(reasons=[])


def test_an_abstention_must_say_why_too():
    with pytest.raises(SignalError, match="gave no reason"):
        BrainSignal.abstained(brain="news", symbol="AAPL", horizon="1d", version="v1",
                              reasons=[], data_as_of=BAR, created_at=MADE)


def test_a_view_without_a_source_is_refused_but_an_abstention_may_have_none():
    with pytest.raises(SignalError, match="no source"):
        signal(sources=[])
    assert BrainSignal.abstained(brain="news", symbol="AAPL", horizon="1d", version="v1",
                                 reasons=[("no_data", "Nothing to read.")],
                                 data_as_of=BAR, created_at=MADE).sources == ()


def test_reasons_and_sources_accept_pairs_and_mappings():
    s = signal(reasons=[{"code": "rsi", "text": "RSI is rising."}, ("ema", "Price is above EMA200.")],
               sources=[{"kind": "bars", "ref": "AAPL 1D bars", "as_of": BAR}, ("config", "config.toml")])
    assert s.reason_codes == ("rsi", "ema")
    assert [source.kind for source in s.sources] == ["bars", "config"]
    assert s.sources[1].as_of is None


def test_a_reason_needs_both_a_code_and_a_text():
    with pytest.raises(SignalError, match="needs both"):
        signal(reasons=[{"code": "rsi"}])
    with pytest.raises(SignalError, match="non-empty"):
        signal(reasons=[("rsi", "   ")])


def test_an_unknown_field_on_a_reason_or_source_is_refused():
    with pytest.raises(SignalError, match="does not define"):
        signal(reasons=[{"code": "rsi", "text": "up", "weight": 3}])
    with pytest.raises(SignalError, match="does not define"):
        signal(sources=[{"kind": "bars", "ref": "x", "url": "y"}])


# ---------------------------------------------------------------- time

def test_a_signal_cannot_be_built_on_data_that_did_not_exist_yet():
    with pytest.raises(SignalError, match="did not exist yet"):
        signal(data_as_of=MADE + pd.Timedelta(minutes=1))


def test_a_source_cannot_be_dated_after_the_signal():
    with pytest.raises(SignalError, match="after the signal"):
        signal(sources=[Source(kind="news", ref="headline", as_of=MADE + pd.Timedelta(seconds=1))])


@pytest.mark.parametrize("field", ["created_at", "data_as_of"])
def test_a_naive_timestamp_is_refused(field):
    with pytest.raises(SignalError, match="naive"):
        signal(**{field: pd.Timestamp("2026-09-15 19:55")})


def test_data_as_of_may_equal_the_moment_the_signal_was_made():
    assert signal(data_as_of=MADE).data_as_of == MADE


def test_created_at_defaults_to_now():
    before = timestamps.now()
    s = signal(created_at=None, data_as_of=BAR)
    assert before <= s.created_at <= timestamps.now()


def test_the_journal_and_the_brains_agree_on_what_a_timestamp_looks_like():
    for value in (BAR, MADE, pd.Timestamp("2026-01-02 09:30", tz="America/New_York")):
        written = signal(created_at=value, data_as_of=value,
                         sources=[Source(kind="bars", ref="x", as_of=value)]).as_dict()
        assert journal.utc(value) == timestamps.utc(value) == written["created_at"]
        assert BrainSignal.from_row(written).created_at == pd.Timestamp(value).tz_convert("UTC")


# ---------------------------------------------------------------- the record

def test_a_signal_survives_the_round_trip_through_the_real_schema(db, run):
    original = signal(reasons=[("htf_aligned", "Daily and 1H are both bullish."),
                               ("rvol", "Volume is 1.8x its time-of-day baseline.")])
    signal_id = journal.record_signal(db, run, original)
    row = db.execute("SELECT * FROM brain_signals WHERE id = ?", (signal_id,)).fetchone()
    assert BrainSignal.from_row(row) == original
    assert row["run_id"] == run and row["decision_id"] is None
    assert json.loads(row["reasons"])[1]["code"] == "rvol"


def test_an_abstention_survives_the_round_trip_too(db, run):
    original = BrainSignal.abstained(brain="regime", symbol="SPY", horizon="1d", version="regime/0.1",
                                     reasons=[("no_percentile", "Not enough bars for a percentile yet.")],
                                     data_as_of=BAR, created_at=MADE, confidence=0.3)
    row = db.execute("SELECT * FROM brain_signals WHERE id = ?",
                     (journal.record_signal(db, run, original),)).fetchone()
    assert BrainSignal.from_row(row) == original
    assert row["abstain"] == 1 and row["direction"] == NEUTRAL


def test_a_signal_can_be_tied_to_the_decision_it_fed(db, run):
    decision = db.execute(
        "INSERT INTO decisions (run_id, symbol, decided_at, action) VALUES (?, ?, ?, ?)",
        (run, "AAPL", journal.utc(MADE), "WAIT")).lastrowid
    signal_id = journal.record_signal(db, run, signal(), decision_id=decision)
    assert db.execute("SELECT decision_id FROM brain_signals WHERE id = ?",
                      (signal_id,)).fetchone()["decision_id"] == decision


def test_the_record_refuses_anything_that_is_not_a_signal(db, run):
    with pytest.raises(journal.JournalError, match="must be a BrainSignal"):
        journal.record_signal(db, run, {"brain": "technical", "score": 42.0})


def test_the_table_enforces_the_same_rules_as_the_contract(db, run):
    """What the contract refuses, the schema refuses too -- they cannot drift apart."""
    row = signal().to_row(run)
    for change, rule in [({"abstain": 1}, "an abstention with a direction"),
                         ({"score": 140.0}, "a score off the scale"),
                         ({"confidence": 1.4}, "a confidence above one"),
                         ({"direction": "UP"}, "a direction the schema does not know"),
                         ({"data_as_of": journal.utc(MADE + pd.Timedelta(hours=1))}, "data from the future"),
                         ({"reasons": "not json"}, "reasons that are not a JSON array")]:
        attempt = {**row, **change}
        columns = ", ".join(attempt)
        placeholders = ", ".join(f":{column}" for column in attempt)
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(f"INSERT INTO brain_signals ({columns}) VALUES ({placeholders})", attempt)


def test_a_signal_is_written_as_plain_json_types():
    plain = signal().as_dict()
    assert json.loads(json.dumps(plain)) == plain
    assert plain["created_at"] == "2026-09-15T19:56:00.000Z"
    assert plain["sources"][0]["as_of"] == "2026-09-15T19:55:00.000Z"


def test_the_summary_line_reads_like_an_answer():
    assert signal().summary() == "technical AAPL LONG +42.0 (confidence 0.61, intraday)"
    assert BrainSignal.abstained(brain="macro", symbol="SPY", horizon="20d", version="v1",
                                 reasons=[("no_fred", "FRED is not connected.")], data_as_of=BAR,
                                 created_at=MADE).summary().startswith("macro SPY ABSTAIN")
