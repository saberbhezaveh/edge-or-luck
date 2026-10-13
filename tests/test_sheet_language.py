"""Every sentence the sheet can print, reviewed by a machine rather than once.

Risk five in the business model: if somebody raises money on the strength of a
sheet that says PASSED and then loses it, our name is on the document. The
defence is not a disclaimer at the bottom -- it is that no sentence anywhere on
the sheet says what the sheet cannot support.

A review is a moment and a test is forever, so the review is written as a test.
It harvests every string the engine can put in front of a submitter -- the ten
line names, every finding sentence the code can produce, the notes the reader
emits, the cost models' declared assumptions, the renderer's own furniture --
and applies two rules to all of them.

RULE ONE: SOME WORDS NEVER APPEAR. Not in a denial, not in a joke, not in a
footnote. "Guaranteed", "certified", "audited" and the rest are words with legal
weight that we have not earned and do not want.

RULE TWO: SOME WORDS APPEAR ONLY INSIDE A DENIAL. "Prediction", "recommend",
"verify" and "prove" are allowed in the sentence that says we are not doing
them, and nowhere else. This is the rule that caught the loudest word on the
page: the stamp used to read PROVEN, which is a claim nothing under it supports.

Both lists are deliberately a little wide. A sentence that trips one of them is
not necessarily wrong, but it is a sentence somebody has to look at again.
"""
import datetime as dt
import re

import pytest

from engine import gates, pairing, record as record_module
from engine.checks import (a1_sample, a2_self_reported, c1_costs, c2_survives_cost,
                           c3_beats_doing_nothing, c4_clustering, c5_one_name,
                           g2_luck_floor, g3_mirror, inspect, to_frame)
from engine.markets.futures import CMEFuturesCost, ONE_TICK
from engine.markets.us_equity import PASSIVE, USEquityCost
from engine.record import BACKTEST, LIVE, read
from engine.render import (DOES_NOT_ESTABLISH, LABELS, NOT_PASSED_MEANS, STAMP,
                           sheet_html)
from engine.sheet import NAMES

# --- rule one: never, in any form ---------------------------------------

NEVER = (
    "guarantee", "guaranteed", "risk-free", "riskless", "no risk",
    "profitable", "lucrative", "high-yield",
    "certified", "certificate", "certifies", "accredited", "accreditation",
    "audited", "audit opinion", "endorse", "endorsement",
    "approved by", "we advise", "you should", "we suggest you",
    "will earn", "will make money", "expect to earn", "expected to earn",
    "safe to", "proven track record", "track record is real",
)

# --- rule two: only inside a denial ------------------------------------

# Whole words, with their endings spelled out. A stem alone would catch
# "provenance", which is a different word and gate one is entitled to it.
ONLY_DENIED = (
    r"\bpredict(s|ed|ing|ion|ions)?\b",
    r"\brecommend(s|ed|ing|ation|ations)?\b",
    r"\bverif(y|ies|ied|ying|ication)\b",
    r"\bprov(e|es|ed|en|ing)\b",
    r"\bproof\b",
    r"\bendorsing\b",
)

DENIALS = ("not", "no ", "nothing", "never", "cannot", "can't", "without",
           "neither", "nor ", "none")


def sentences(text):
    """Roughly a sentence each. Good enough to locate a word's company."""
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n", str(text))
            if part.strip()]


def check(text, where):
    """Both rules, on one piece of English."""
    low = str(text).lower()
    for word in NEVER:
        assert word not in low, "{}: {!r} is in {!r}".format(where, word, text)
    for part in sentences(text):
        said = part.lower()
        for pattern in ONLY_DENIED:
            found = re.search(pattern, said)
            if found:
                assert any(denial in said for denial in DENIALS), (
                    "{}: {!r} appears in {!r} with nothing denying it"
                    .format(where, found.group(0), part))


# --- the strings that are always on a sheet -----------------------------


def test_the_names_of_the_ten_lines():
    for code, name in NAMES.items():
        check(name, "NAMES[{}]".format(code))


def test_the_stamp_and_what_not_passing_means():
    for verdict, word in STAMP.items():
        check(word, "STAMP[{}]".format(verdict))
    check(NOT_PASSED_MEANS, "NOT_PASSED_MEANS")


def test_the_paragraphs_at_the_bottom():
    for lead, body in DOES_NOT_ESTABLISH:
        check(lead, "DOES_NOT_ESTABLISH lead")
        check(body, "DOES_NOT_ESTABLISH body")


def test_the_labels_that_name_the_numbers():
    for key, label in LABELS.items():
        check(label, "LABELS[{}]".format(key))


def test_the_gate_one_sentences():
    check(gates.VOID_BANNER, "VOID_BANNER")
    check(gates.LIVE_SAYS, "LIVE_SAYS")


# --- every finding the code can produce ---------------------------------


def futures_rows(count=24, **over):
    rows = []
    for i in range(count):
        row = {
            "symbol": "ESZ5",
            "entry_at": "2025-06-{:02d} 09:35".format(2 + (i % 20)),
            "exit_at": "2025-06-{:02d} 11:05".format(2 + (i % 20)),
            "direction": "long" if i % 3 else "short",
            "entry_price": 5312.25,
            "exit_price": 5312.25 + (6.0 if i % 3 else -5.0) + (i % 5) * 0.25,
            "size": 1,
            "stop_price": 5307.25,
        }
        row.update(over)
        rows.append(row)
    return rows


def extras(trade):
    return {"spread_ticks": ONE_TICK, "commission": 0.35}


SHAPES = {
    "a futures record with stops": dict(rows=futures_rows(), priced=True),
    "a futures record with no stops": dict(rows=futures_rows(stop_price=""), priced=True),
    "a record nothing could price": dict(rows=futures_rows(), priced=False),
    "one symbol only": dict(rows=futures_rows(6), priced=True),
    "a thin result": dict(rows=futures_rows(6, exit_price=5312.30), priced=True),
}


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_every_sentence_of_every_line_on_every_shape_of_record(shape):
    """The ten lines produce different English on different files. All of it is
    reviewed, not just the happy path."""
    made = SHAPES[shape]
    got = read(made["rows"], provenance=LIVE, variants_tried=12)
    model = CMEFuturesCost()
    how = extras if made["priced"] else None
    sheet = inspect(got, model, how)
    for finding in sheet.findings:
        check(finding.says, "{} / {}".format(shape, finding.code))
    for note in sheet.notes:
        check(note, "{} / note".format(shape))


def test_the_sentences_of_a_voided_sheet():
    got = read(futures_rows(), provenance=BACKTEST, variants_tried=12)
    sheet = gates.voided(got, "cme_futures")
    for finding in sheet.findings:
        check(finding.says, "voided")


def test_the_cost_models_declared_assumptions():
    """What a model took on faith is printed, so it is reviewed English too."""
    import datetime as when
    from engine.costs import BUY, SELL, Leg, RoundTrip

    moment = when.datetime(2025, 6, 2, 9, 35)
    later = when.datetime(2025, 6, 2, 11, 5)
    trips = {
        "futures, crossing": (CMEFuturesCost(), RoundTrip(
            "ESZ5", Leg(5312.25, 1, BUY, moment), Leg(5317.25, 1, SELL, later),
            {"spread_ticks": ONE_TICK, "commission": 0.35})),
        "futures, resting": (CMEFuturesCost(), RoundTrip(
            "ESZ5", Leg(5312.25, 1, BUY, moment), Leg(5317.25, 1, SELL, later),
            {"spread_ticks": ONE_TICK, "commission": 0.35, "style": PASSIVE})),
        "futures, locked": (CMEFuturesCost(), RoundTrip(
            "ESZ5", Leg(5312.25, 1, BUY, moment), Leg(5317.25, 1, SELL, later),
            {"spread_ticks": 0.0, "commission": 0.35})),
        "equities, crossing": (USEquityCost(), RoundTrip(
            "AAPL", Leg(182.40, 100, BUY, when.datetime(2025, 3, 12, 10, 30)),
            Leg(184.10, 100, SELL, when.datetime(2025, 3, 12, 15, 45)),
            {"spread": 0.01})),
    }
    for where, (model, trip) in trips.items():
        for line in model.assumptions(trip):
            check(line, where)


# --- the sentences the reader hands back when a file is wrong -----------


def test_every_refusal_sentence_a_file_can_earn():
    bad = futures_rows(3)
    bad[0]["entry_price"] = "not a price"
    bad[1]["exit_at"] = "13/40/2025"
    bad[2]["direction"] = "sideways"
    with pytest.raises(record_module.Unusable) as refused:
        read(bad, provenance=LIVE, variants_tried=1)
    for problem in refused.value.problems:
        check(str(problem), "a refused file")

    with pytest.raises(pairing.Unusable) as fills:
        pairing.read_fills([{"symbol": "ESZ5", "at": "2025-06-02 09:30",
                             "side": "Bid", "size": 1, "price": 5300.0}])
    for problem in fills.value.problems:
        check(str(problem), "a refused fill file")


def test_the_note_about_what_was_left_open():
    rows = [{"symbol": "ESZ5", "at": "2025-06-02 09:3{}".format(i),
             "side": "buy" if i < 2 else "sell", "size": 1, "price": 5300.0 + i}
            for i in range(3)]
    got = pairing.as_record(rows, provenance=LIVE, variants_tried=12)
    for note in got.notes:
        check(str(note), "pairing note")


# --- and the whole page, in one pass ------------------------------------


@pytest.mark.parametrize("provenance", [LIVE, BACKTEST])
def test_the_rendered_page_has_no_sentence_that_breaks_either_rule(provenance):
    """Belt and braces: the page is harvested as text, in case a string reaches
    it by a route none of the tests above walks."""
    got = read(futures_rows(), provenance=provenance, variants_tried=12)
    sheet = (gates.voided(got, "cme_futures") if provenance == BACKTEST
             else inspect(got, CMEFuturesCost(), extras))
    page = sheet_html(sheet, "2026-0001", dt.date(2026, 10, 13))
    visible = re.sub(r"<[^>]+>", " ", page.split("</style>")[-1])
    visible = visible.replace("&#x27;", "'").replace("&amp;", "&")
    check(visible, "the rendered page")


def test_the_page_never_says_the_record_will_do_anything():
    """The tense test. Every number on the sheet is about the past, and no
    sentence is allowed to reach into the future."""
    got = read(futures_rows(), provenance=LIVE, variants_tried=12)
    page = sheet_html(inspect(got, CMEFuturesCost(), extras), "2026-0001",
                      dt.date(2026, 10, 13))
    visible = re.sub(r"<[^>]+>", " ", page.split("</style>")[-1]).lower()
    for reach in ("will continue", "will keep", "is likely to", "should continue",
                  "going forward", "in future", "future performance will"):
        assert reach not in visible, reach


# --- the guard has to be able to fail -----------------------------------


@pytest.mark.parametrize("bad", [
    "This strategy is profitable.",
    "Results are guaranteed.",
    "Certified by us.",
    "An audited track record.",
    "We recommend this service.",
    "The edge is proven.",
    "We verify the submitter's figures.",
    "You should buy it.",
    "A risk-free way to trade.",
    "This record predicts next year.",
])
def test_the_review_refuses_the_sentences_it_exists_to_refuse(bad):
    """A guard that cannot fail is not a guard. These are the sentences a
    cheerful afternoon would produce, and each one has to be rejected."""
    with pytest.raises(AssertionError):
        check(bad, "a sentence that must be refused")


@pytest.mark.parametrize("fine", [
    "No part of this report is a recommendation to trade.",
    "Passing is not a prediction.",
    "We asked for this and cannot verify it from the file.",
    "Not passed is not the same as disproved.",
    "Provenance of the record.",
    "After cost the average trade is +1.1069.",
])
def test_the_review_lets_the_honest_sentences_through(fine):
    check(fine, "a sentence that must be allowed")
