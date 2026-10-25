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

RULE THREE: NO SENTENCE BLAMES THE READER OR TALKS DOWN TO THEM. Task `p5d`.
The positioning of this product is not "we will tell you your idea is rubbish";
it is "find out what your record can carry before you spend three more years
finding out the expensive way". The number is the same either way -- the tone
is not, and the tone decides who is willing to read the sheet at all. So the
sentences may not call anybody an amateur, may not tell them what they
obviously should have known, and may not pity them. Where a shortcoming is
ours -- our bar, our assumption, our pairing rule -- the sentence says so.

All three lists are deliberately a little wide. A sentence that trips one of
them is not necessarily wrong, but it is a sentence somebody has to look at
again.
"""
import datetime as dt
import re
from pathlib import Path

import pytest

from engine import gates, pairing, record as record_module
from engine.checks import (a1_sample, a2_self_reported, c1_costs, c2_survives_cost,
                           c3_beats_doing_nothing, c4_clustering, c5_one_name,
                           g2_luck_floor, g3_mirror, inspect, to_frame)
from engine.markets.crypto import CryptoPerpetualCost, CryptoSpotCost
from engine.markets.futures import CMEFuturesCost, ONE_TICK
from engine.markets.us_equity import PASSIVE, USEquityCost
from engine.record import BACKTEST, LIVE, read
from engine.render import (DOES_NOT_ESTABLISH, LABELS, NOT_PASSED_MEANS, STAMP,
                           sheet_html)
from engine.sheet import NAMES

ROOT = Path(__file__).resolve().parents[1]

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

# --- rule three: nobody is being told off ------------------------------
#
# Word-bounded, because "lying" is inside "applying" and "underlying" and
# neither of those is an accusation. Deliberately absent: "worthless", which is
# what an expired option is and not what a person is.

BLAMING = (
    r"\byou failed\b", r"\byour fault\b", r"\byour mistake\b", r"\byour error\b",
    r"\byou are wrong\b", r"\byou'?re wrong\b", r"\byou got it wrong\b",
    r"\byou (clearly|obviously|evidently)\b",
    r"\bfooling yourself\b", r"\bkidding yourself\b",
    r"\bdelusion(al)?\b", r"\bdeluded\b",
    r"\byou (do not|don'?t) understand\b", r"\byou misunderstand\b",
    r"\bdo your homework\b", r"\blearn the basics\b", r"\byou need to learn\b",
    r"\bobviously\b", r"\bsimply\b", r"\bof course\b",
    r"\b(amateur|amateurish|novice|beginner|clueless)\b",
    r"\b(cheat|cheats|cheating|cheated)\b",
    r"\b(lie|lied|lies|liar|lying)\b",
    r"\bdishonest(ly|y)?\b", r"\bfraud(ulent)?\b",
    r"\b(useless|pointless|hopeless)\b", r"\bnonsense\b",
    r"\b(garbage|rubbish)\b",
    r"\b(sadly|unfortunately)\b",
    r"\bwe (warned|told) you\b", r"\btold you so\b",
    r"\bgamblers?\b",
    r"\bstop wasting\b", r"\bwaste of (time|money)\b",
    r"\b(don'?t|do not) bother\b", r"\bgive up\b",
)


def sentences(text):
    """Roughly a sentence each. Good enough to locate a word's company."""
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n", str(text))
            if part.strip()]


def check(text, where):
    """All three rules, on one piece of English."""
    low = str(text).lower()
    for word in NEVER:
        assert word not in low, "{}: {!r} is in {!r}".format(where, word, text)
    for pattern in BLAMING:
        found = re.search(pattern, low)
        assert not found, "{}: {!r} is in {!r}".format(where, found.group(0), text)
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
        "a perpetual, crossing": (CryptoPerpetualCost(), RoundTrip(
            "BTCUSDT", Leg(60000.0, 0.5, BUY, moment),
            Leg(61000.0, 0.5, SELL, later),
            {"fees_paid": 36.3, "funding_paid": 42.0, "spread_bps": 1.0})),
        "a perpetual, resting": (CryptoPerpetualCost(), RoundTrip(
            "BTCUSDT", Leg(60000.0, 0.5, BUY, moment),
            Leg(61000.0, 0.5, SELL, later),
            {"fees_paid": 36.3, "funding_paid": 42.0, "spread_bps": 1.0,
             "style": "passive"})),
        "a perpetual, locked": (CryptoSpotCost(), RoundTrip(
            "BTCUSDT", Leg(60000.0, 0.5, BUY, moment),
            Leg(61000.0, 0.5, SELL, later),
            {"fees_paid": 36.3, "spread_bps": 0.0})),
    }
    for where, (model, trip) in trips.items():
        for line in model.assumptions(trip):
            check(line, where)


# --- the sentences the reader hands back when a file is wrong -----------


def test_the_two_sentences_about_a_day_we_chose():
    """`p7b`. One of them tells a submitter their verdict rests on a line we
    drew, which is as close as this product comes to bad news about its own
    method -- so it is reviewed like everything else."""
    from engine.sessions import SAYS, SENSITIVE_SAYS

    check(SAYS, "sessions.SAYS")
    check(SENSITIVE_SAYS, "sessions.SENSITIVE_SAYS")
    assert "ours and not yours" in SENSITIVE_SAYS, "the fault is ours and is named"


def test_the_sentences_a_crypto_record_can_be_refused_with():
    """The three things this market will not invent."""
    from engine.costs import BUY, SELL, Leg, MissingInput, RoundTrip
    import datetime as when

    trip = RoundTrip("BTCUSDT",
                     Leg(60000.0, 0.5, BUY, when.datetime(2025, 6, 2, 9, 35)),
                     Leg(61000.0, 0.5, SELL, when.datetime(2025, 6, 5, 11, 5)), {})
    for leave_out in ({"fees_paid": 1.0, "spread_bps": 1.0},
                      {"funding_paid": 1.0, "spread_bps": 1.0},
                      {"fees_paid": 1.0, "funding_paid": 1.0}):
        bare = RoundTrip(trip.symbol, trip.entry, trip.exit, leave_out)
        try:
            CryptoPerpetualCost().round_trip(bare)
        except MissingInput as refused:
            check(str(refused), "a crypto refusal")
        else:
            raise AssertionError("it priced a trip it was missing an input for")
    bad = RoundTrip("BTCUSD_PERP", trip.entry, trip.exit, {})
    try:
        CryptoPerpetualCost().round_trip(bad)
    except MissingInput as refused:
        check(str(refused), "an inverse contract")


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


PAGES = ("index.html", "door-one.html")


def visible_text(path):
    """What a reader sees on one of the two pages, with the code taken out.

    The two sentences the pages do NOT carry -- PRIVACY and WHAT_THIS_IS -- come
    out of the engine at run time and are reviewed above as engine strings.
    """
    page = (ROOT / "web" / path).read_text()
    page = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S)
    page = re.sub(r"<[^>]+>", " ", page)
    return (page.replace("&amp;", "&").replace("&#x27;", "'")
                .replace("&mdash;", "--"))


@pytest.mark.parametrize("path", PAGES)
def test_every_sentence_the_two_pages_carry_themselves(path):
    """`p5d`: the review used to stop at the sheet. The page is where somebody
    decides whether to hand us a record at all, so its own English -- the
    headline, the six questions, the button, every status line -- goes through
    the same three rules."""
    check(visible_text(path), path)


@pytest.mark.parametrize("path", PAGES)
def test_the_pages_say_what_this_is_for_and_take_the_words_from_the_engine(path):
    """One copy of the positioning, like one copy of the promise. A page that
    carried its own wording could soften it and the tests would not know."""
    page = (ROOT / "web" / path).read_text()
    assert 'id="what"' in page
    assert "from engine.browser import WHAT_THIS_IS" in page


def test_the_promise_that_goes_with_a_signed_report_is_reviewed_too():
    """`p6a` added a second promise, a smaller one, because the signed path
    sends the record. A smaller promise is exactly the kind that gets written
    in a hurry, so it goes through the same three rules."""
    from server.promise import WHEN_SIGNED

    check(WHEN_SIGNED, "WHEN_SIGNED")
    low = WHEN_SIGNED.lower()
    assert "your record is sent to us" in low, "it says the thing it costs"
    assert "sends nothing" in low, "and what the free path still does"


def test_the_sentence_a_broken_chain_gets():
    """`p6d`. A renewal whose earlier trades no longer match is the one place
    in this product where it is tempting to imply somebody is cheating. The
    honest reading is usually a broker restating a fill, and we keep no copy
    to tell them apart, so the sentence says neither."""
    from server.issue import DID_NOT_CONTINUE

    check(DID_NOT_CONTINUE.format("2026-AAAA-BBBB-CCCC"), "DID_NOT_CONTINUE")


def test_the_sentences_the_gate_refuses_with():
    """`p6c1`. A refusal about money is the easiest place in a product to be
    unpleasant, and these are read by somebody who has just failed to get
    something they may have paid for."""
    from server import app as server_app

    for name in ("NO_TOKEN", "NOT_A_TOKEN", "SPENT", "OURS"):
        check(getattr(server_app, name), "server.app.{}".format(name))
    assert "free report" in server_app.NO_TOKEN, (
        "it names the thing that costs nothing rather than only the thing "
        "that does")


def test_every_sentence_on_the_public_verification_page(monkeypatch):
    """`p6b`. This page is read by somebody who was handed a report by a
    stranger and has no reason to believe anybody. Every sentence on it goes
    through the same three rules as the sheet it wraps."""
    import datetime as dt

    from server import page as pages
    from server.issue import issue
    from server.keys import key_from_hex

    from server.promise import WHAT_THE_SIGNATURE_COVERS

    for name in ("CHECKS_OUT", "DOES_NOT_CHECK_OUT", "HOW", "HISTORY",
                 "SUPERSEDED", "NEWEST"):
        check(getattr(pages, name), "server.page.{}".format(name))
    check(WHAT_THE_SIGNATURE_COVERS, "WHAT_THE_SIGNATURE_COVERS")
    low = WHAT_THE_SIGNATURE_COVERS.lower()
    assert "your record" not in low, "this one is read by somebody with no record"
    assert "measured by us" in low, "and it says the thing that makes it worth anything"
    for verdict, said in pages.UNDER.items():
        check(said, "server.page.UNDER[{}]".format(verdict))

    made = issue(futures_rows(), provenance=LIVE, variants_tried=5,
                 key=key_from_hex("22" * 32), commission=0.35,
                 issued=dt.date(2026, 10, 24))
    held = {"payload": made.payload, "signature": made.signature,
            "public_key": made.public_key}
    for name, rendered in (("the form", pages.ask_for_a_number()),
                           ("not found", pages.not_found("2026-ZZZZ-ZZZZ-ZZZZ")),
                           ("a tampered report", pages.tampered("2026-AAAA-BBBB-CCCC")),
                           ("a report", pages.report(held, "http://here"))):
        visible = re.sub(r"<(script|style|pre)\b.*?</\1>", " ", rendered, flags=re.S)
        visible = re.sub(r"<[^>]+>", " ", visible)
        check(visible.replace("&#x27;", "'").replace("&amp;", "&"), name)


def test_what_this_is_draws_the_line_it_exists_to_draw():
    from engine.browser import WHAT_THIS_IS

    check(WHAT_THIS_IS, "WHAT_THIS_IS")
    low = WHAT_THIS_IS.lower()
    assert "not a judgement of your trading" in low
    assert "not big enough yet" in low, "not passing is usually a size, not an idea"
    assert "told apart from luck" in low, "and it says what it does measure"
    # It is on BOTH doors, and door one has no record in front of it. The first
    # draft said "what this record shows", which was false on half the product
    # -- and only looked false once the page was rendered and read.
    assert "this record" not in low


@pytest.mark.parametrize("path,other", [("index.html", "door-one.html"),
                                        ("door-one.html", "index.html")])
def test_each_door_points_at_the_other_one(path, other):
    """Somebody with no record who lands on the upload form, and somebody with
    a record who lands on the six questions, are both in the wrong place. A
    product that leaves them there is positioned at nobody."""
    assert other in (ROOT / "web" / path).read_text()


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
    "You clearly do not understand what a backtest is.",
    "This is an amateur record.",
    "Unfortunately there is nothing here.",
    "Simply subtract the costs and try again.",
    "The submitter is lying about the variant count.",
    "Of course the spread is most of the cost.",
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
    "The bar is ours, and the measured number is printed beside it.",
    "We could not read that as a date.",
    "A record that does not pass is far more often one that is not big "
    "enough yet than one with a bad idea behind it.",
    "An option that expired worthless settles at nothing.",
    "The rule we applied was first in, first out.",
])
def test_the_review_lets_the_honest_sentences_through(fine):
    check(fine, "a sentence that must be allowed")
