"""The pre-registration, and the code that is not allowed to drift from it.

`pra`. The document is `docs/preregistration-real-record.md`; the constants
are `analysis/real_record/plan.py`; this reads both and fails if they
disagree. `tests/test_session_boundary.py` does the same job for `p0b`, for
the same reason.

The point of writing the plan down before fetching anything is that the
selection rule cannot then be adjusted to what the data turned out to be. A
test is how that promise survives the next person who finds the rule
inconvenient.
"""
import re
from pathlib import Path

from analysis.real_record.plan import (ADDRESSES_TAKEN, COIN, FEWEST_FILLS,
                                       FROM_COMMIT, FUNDING_RULE, HISTORY_DAYS,
                                       MISSED, NAMED, NOT_DONE, RECORDS_WANTED,
                                       VENUE, WINDOW_MINUTES, WINDOW_STARTS)

ROOT = Path(__file__).resolve().parents[1]
PREREGISTERED = ROOT / "docs" / "preregistration-real-record.md"


def said():
    """The document on one line. It is wrapped for reading and these tests
    are about its words, not about where the lines happen to break."""
    text = PREREGISTERED.read_text(encoding="utf-8")
    text = re.sub(r"^> ?", "", text, flags=re.M)      # the block quotes
    return " ".join(text.split())


def test_the_document_exists_and_says_it_came_first():
    text = said()
    assert "before any line of the code it describes" in text
    assert "before one byte of anybody's trading data was fetched" in text


def test_the_venue_and_the_coin_are_the_ones_in_the_document():
    text = said()
    assert VENUE.lower() in text.lower()
    assert "**{}**".format(COIN) in text


def test_every_number_in_the_code_is_a_number_in_the_document():
    text = said()
    for number, what in ((WINDOW_MINUTES, "ten minutes"),
                         (HISTORY_DAYS, "180 days")):
        assert what in text, what
    assert "first {}".format(ADDRESSES_TAKEN) in text, ADDRESSES_TAKEN
    assert "at least {} fills".format(FEWEST_FILLS) in text, FEWEST_FILLS
    assert "first {}".format(RECORDS_WANTED) in text, RECORDS_WANTED
    assert WINDOW_MINUTES == 10 and HISTORY_DAYS == 180


def test_the_window_in_the_code_is_the_window_in_the_document():
    """The one constant that is allowed to move, and only for one reason. It
    moves with `FROM_COMMIT`, and the document has to say the same instant --
    otherwise "we did not choose the window" is a claim with nothing behind
    it."""
    text = said()
    assert WINDOW_STARTS.strftime("%Y-%m-%d %H:%M:%S UTC") in text, WINDOW_STARTS
    assert FROM_COMMIT in text, FROM_COMMIT
    assert WINDOW_STARTS.tzinfo is not None, "a naive instant is not an instant"


def test_a_missed_window_is_counted_and_the_count_is_in_the_document():
    """A rule that costs a day each time is a rule somebody will want to
    relax. How many days it has already cost is the argument against."""
    text = said()
    assert MISSED >= 0
    if MISSED:
        assert "miss number" in text.lower(), (
            "a miss is recorded in the document, not only in a constant")
        assert "not moved to the next convenient midnight" in text


def test_the_funding_rule_is_quoted_from_the_document_word_for_word():
    """The decision this task forces. A rule paraphrased in code is a rule
    that will be paraphrased again."""
    assert " ".join(FUNDING_RULE.split()) in said().replace("**", "")


def test_the_funding_rule_is_named_beside_the_other_two_choices_of_ours():
    assert NAMED == "funding attribution"
    assert "funding-attribution`-sensitive" in said()
    # And it is held to the same consequence as the pairing rule and the
    # session boundary: a verdict that moves with it gets no grade.
    assert "gets no grade" in said()


def test_the_selection_cannot_have_been_chosen_for_what_it_contains():
    text = said()
    assert "in the future at the moment of writing" in text
    assert "A leaderboard would select winners" in text
    assert "does not select for profit" in text


def test_the_bias_that_remains_is_declared_rather_than_hidden():
    assert "The declared bias" in said()
    assert "selects for activity" in said()


def test_the_line_that_is_not_crossed_is_in_the_code_as_well():
    text = said().replace("**", "")
    for clause in ("No signed report is issued for any address",
                   "No document or commit of ours attaches a verdict to an "
                   "address", "never per address"):
        assert clause in text, clause
    assert "signed report is issued for any address" in NOT_DONE
    assert "count across the whole set" in NOT_DONE


def test_the_data_is_looked_at_once():
    text = said()
    assert "fetched once" in text.replace("**", "")
    assert "We do not choose another window because this one was inconvenient" in text


def test_working_first_time_is_not_the_outcome_being_hoped_for():
    """The sentence that keeps this honest: a first attempt at real data that
    finds no fault is more likely to mean the checks are weak."""
    text = said()
    assert "more likely to mean our checks are weak" in " ".join(text.split())


def test_it_says_what_it_does_not_validate():
    text = said()
    assert "`p2b` stays open" in text
    assert "says nothing about the futures model" in text
