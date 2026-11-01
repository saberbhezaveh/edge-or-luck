"""The limit written down in docs/transferability-limit.md, pinned.

Nothing here measures anything. It pins the sentences a later session will be
tempted to soften -- that the calibration result does not license a threshold
in any market, and that the reason futures cannot be calibrated is structural
rather than a matter of waiting.
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "transferability-limit.md"
RESULT = ROOT / "docs" / "pbc-result.json"
TEXT = DOC.read_text()


def test_the_document_exists_and_names_every_market_the_sheet_targets():
    for market in ("futures", "equities", "forex", "crypto", "Polymarket"):
        assert market in TEXT, market


def test_it_refuses_the_result_as_support_for_any_threshold():
    assert "may not be cited, in any market, as support for" in TEXT
    # and says so about the venue it was run on too, not only the others
    assert "including the one it was run on" in TEXT


def test_it_says_the_futures_question_has_no_route_not_merely_no_answer_yet():
    assert "we do not have a way to calibrate them in any horizon we can" in TEXT
    assert "no public per-account trade record" in TEXT


def test_it_keeps_the_two_things_that_do_transfer_separate_from_the_thresholds():
    assert "That is a software result, not a" in TEXT
    assert "C3 and G3 cannot run" in TEXT
    # ... and the dated correction that takes half of it back, which is not
    # deletable: C3 never needed a stop, so the lesson stands on G3 alone.
    assert "CORRECTION, 1 November 2026" in TEXT
    assert "survives on G3 alone" in TEXT
    assert "not reproducible from the" in TEXT


@pytest.mark.parametrize("quoted,key", [
    ("−2,190 bps", "lift"),
    ("[−5,102, +407]", None),
])
def test_the_numbers_quoted_are_the_frozen_ones(quoted, key):
    assert quoted in TEXT
    told = json.loads(RESULT.read_text())
    assert round(told["lift"]) == -2190
    assert [round(x) for x in told["interval"]] == [-5102, 407]


def test_the_scaling_table_is_labelled_provisional_and_says_why():
    assert "PROVISIONAL" in TEXT
    assert "one look and used it" in TEXT
    assert "No record was re-read and the" in TEXT


def test_the_half_width_quoted_follows_from_the_frozen_interval():
    told = json.loads(RESULT.read_text())
    low, high = told["interval"]
    assert round(high - low) == 5509, "the width the document quotes"
    assert round((high - low) / 2) == 2754, "the half-width the document quotes"
    for want, factor in ((2190, 1.6), (1000, 7.6), (500, 30)):
        scale = ((high - low) / 2 / want) ** 2
        assert round(scale, 1) == factor or round(scale) == factor, (want, scale)
