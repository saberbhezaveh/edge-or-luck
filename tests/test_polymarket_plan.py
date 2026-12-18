"""The Polymarket source's plan: the document and the constants agree."""
from pathlib import Path

from analysis.directory import polymarket_plan as plan
from engine.markets import prediction

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = ROOT / "docs" / "preregistration-directory-polymarket.md"


def said() -> str:
    return " ".join(DOCUMENT.read_text(encoding="utf-8").split())


def test_the_document_says_it_came_first():
    text = said()
    assert "before any line of the code it describes" in text
    assert "before one byte of data was fetched for it" in text


def test_the_document_agrees_with_the_constants():
    text = said()
    assert plan.SOURCE == "polymarket" and "Polymarket" in text
    assert "Ten minutes of the venue's own trade feed" in text
    assert plan.WINDOW_MINUTES == 10
    assert "The first {} distinct wallets".format(plan.ADDRESSES_TAKEN) in text
    assert plan.ADDRESSES_TAKEN == 25
    assert "from {} days before".format(plan.HISTORY_DAYS) in text
    assert "never from before 1 October 2026" in text
    assert plan.HISTORY_NOT_BEFORE == prediction.TABLE_IN_FORCE_FROM
    assert "Fewer than {} trades is not a record".format(plan.FEWEST_FILLS) in text
    assert "more than {:,} trades".format(plan.MOST_FILLS) in text
    assert "Weekly, Wednesdays at 00:00 UTC" in text
    assert plan.CADENCE == "weekly, Wednesdays at 00:00 UTC"
    assert "No leaderboard" in text
    assert "taken as zero" in text
    assert prediction.POLYMARKET_RATES[plan.PRICED_AS] == 0.0


def test_the_lines_that_are_not_crossed_are_written():
    text = said()
    assert "A profile is never read into anything" in text
    assert "No address appears in any file, page or post" in text
    assert "No watch list yet" in text


def test_the_document_carries_its_amendments():
    text = said()
    assert "more than 100,000 trades" in text and plan.MOST_FILLS == 100_000
    assert "more than a tenth of the volume it opened" in text
    assert "preregistration-null-benchmark.md" in text
