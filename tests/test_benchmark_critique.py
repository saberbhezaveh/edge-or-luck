"""The pre-registration of path T, read by its own tests. `mza`.

The pattern `pra` and `p7b` set: the document is the authority, the module is
the document in code, and these tests read the document and compare. A constant
that drifts from the text fails here rather than quietly becoming the rule.
"""
from pathlib import Path

import pytest

from analysis.benchmark_critique import plan
from analysis.robustness import expected_best_t, sidak_threshold

DOC = Path(__file__).resolve().parents[1] / "docs" / \
    "preregistration-benchmark-critique.md"
#: Compared against one long line with the emphasis marks taken out, because a
#: clause that matters must not be able to hide behind a line break or a pair of
#: asterisks.
TEXT = " ".join(DOC.read_text(encoding="utf-8").replace("*", "").split())


def test_the_document_exists_and_is_dated():
    assert "2 November 2026" in TEXT
    assert "before a line of the code" in TEXT


def test_the_window_and_the_word_list_are_the_documents():
    assert plan.FROM_DATE in TEXT and plan.TO_DATE in TEXT
    for word in plan.COST_WORDS:
        assert word in TEXT, "the committed word list is the document's"
    assert "so it cannot be tuned later" in TEXT


def test_the_claims_are_ranked_by_the_largest_advantage_against_our_own_interest():
    """The rule that matters. Taking the weakest papers would be the same sin
    we are measuring."""
    assert plan.CLAIMS_TAKEN == 3
    assert "SIZE OF THE REPORTED ADVANTAGE, descending" in TEXT
    assert "hardest for our thesis" in TEXT
    assert "searching until the answer comes out the way we wanted" in TEXT


def test_an_uncomputable_claim_is_never_replaced():
    assert "not replaced" in TEXT
    assert "Substituting a paper after looking at it is selection." in TEXT


def test_every_uncertainty_goes_the_paper_s_way_and_the_list_is_fixed():
    for one in plan.IN_THEIR_FAVOUR:
        assert one in TEXT
    assert "If the claim survives that, it survives." in TEXT
    assert "not a courtesy" in TEXT


def test_turnover_may_only_come_from_where_the_document_says():
    assert plan.TURNOVER_FROM[0] in TEXT
    assert plan.TURNOVER_FROM[1] in TEXT
    assert "UNCOMPUTABLE" in TEXT


def test_the_three_outcomes_are_the_documents_and_the_arithmetic_matches():
    for name in (plan.ERASED, plan.SURVIVES, plan.UNDETERMINED):
        assert name in TEXT
    assert 'Not "probably erased"' in TEXT
    # The rule of section 4, as arithmetic, both ways round.
    assert plan.outcome(advantage=2.0, cost_low=2.1, cost_high=9.0) == plan.ERASED
    assert plan.outcome(advantage=2.0, cost_low=0.1, cost_high=1.9) == plan.SURVIVES
    assert plan.outcome(advantage=2.0, cost_low=0.1, cost_high=9.0) == plan.UNDETERMINED
    # The boundaries are not open on both sides: equality is undetermined, not
    # the kinder of the two, and not the harsher one either.
    assert plan.outcome(2.0, 2.0, 2.0) == plan.UNDETERMINED


def test_the_luck_floor_comes_from_their_trial_count_and_never_from_our_ledger():
    assert "their own trial count" in TEXT
    assert "never from our ledger" in TEXT
    assert "sidak_threshold" in TEXT and "expected_best_t" in TEXT
    # And they are the research's own functions, not retyped for this.
    assert sidak_threshold(39) > sidak_threshold(3)
    assert expected_best_t(39) > expected_best_t(3)


def test_what_would_mean_we_are_wrong_is_in_the_document_before_the_numbers():
    assert "What would mean we are wrong" in TEXT
    assert "false for that claim" in TEXT
    assert "refuted us rather than anybody else" in TEXT
    assert "the omission did not matter to those headlines" in TEXT
    assert "not a licence to go looking" in TEXT


def test_no_fact_about_a_paper_may_come_from_a_summary():
    """The clause that came from how this one started: the landscape was
    surveyed with a web reader, so the document forbids using any of it."""
    assert "not one fact about any paper from that survey may be used as a fact" \
        in TEXT.lower()
    assert "quoted verbatim with its section" in TEXT
    assert "Versions." in TEXT and "Appendices." in TEXT
    assert "a different paper rather than a correction" in TEXT


def test_it_says_what_it_is_not_before_it_says_what_it_is():
    """An exposé is the thing this would turn into on its own."""
    assert TEXT.index("What this is NOT") < TEXT.index("The question")
    assert "not our discovery and will not be presented as a discovery" in TEXT
    assert "criticism of arithmetic, never of people" in TEXT
    assert "re-price the figures they published" in TEXT


def test_the_result_is_published_whichever_way_it_comes_out():
    assert "whichever way it comes out" in TEXT
    assert "so it can be redone against us" in TEXT
    assert "the same place with the same prominence" in TEXT


def test_nothing_in_the_plan_measures_anything_yet():
    """`mza` is a document. A plan module that had started doing the work would
    mean the pre-registration was written beside the result."""
    import inspect
    source = inspect.getsource(plan)
    for name in ("requests", "urlopen", "arxiv.org", "def fetch", "def measure"):
        assert name not in source
