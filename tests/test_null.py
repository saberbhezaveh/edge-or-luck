"""The null benchmark: the document and the constants agree, the generator is
seeded, and the traders are what they say they are."""
import random
from pathlib import Path

from analysis.directory import null, null_plan as plan, polymarket
from engine.pairing import FIFO, pair

DOC = Path(__file__).resolve().parents[1] / "docs" / "preregistration-null-benchmark.md"


def said():
    return " ".join(DOC.read_text(encoding="utf-8").split())


def test_the_document_agrees_with_the_constants():
    text = said()
    assert "before any line of the code it describes" in text
    assert "20261219" in text and plan.SEED == 20261219
    assert "Each kind is 1,000 traders" in text and plan.PER_KIND == 1000
    assert "100, 300 and 1,000 positions" in text and plan.POSITIONS == (100, 300, 1000)
    assert "from 0.05 to 0.95" in text and plan.PRICE == (0.05, 0.95)
    assert "from 0.90 to 0.99" in text and plan.FAVOURITE_PRICE == (0.90, 0.99)
    assert "0.08 above its price" in text and plan.SKILL_EDGE == 0.08
    assert "at most 10%" in text and plan.LARGEST_UPPER == 0.10
    assert "from 5 October 2026" in text and "60 days" in text
    for kind in plan.KINDS:
        assert "`{}`".format(kind) in text


def test_the_same_seed_gives_the_same_traders():
    one = null.trader(random.Random(1), "fair", 20)
    two = null.trader(random.Random(1), "fair", 20)
    assert one == two


def test_every_simulated_date_is_before_today():
    import datetime as dt
    last = plan.START + dt.timedelta(days=plan.SPREAD_DAYS + plan.HOLD_DAYS[1] + 2)
    assert last.date() < dt.date(2026, 12, 18)


def test_a_disposition_trader_leaves_its_losers_open():
    fills = null.trader(random.Random(2), "disposition", 300)
    _, left_open, opened = pair(fills, FIFO)
    assert left_open / opened > 0.10
    told = polymarket.judge(fills)
    assert told.get("left_open_too_much") and told["verdict"] == "not_proven"


def test_both_sides_buys_both_tokens():
    fills = null.trader(random.Random(3), "both_sides", 5)
    assert len({f.symbol for f in fills}) == 10


def test_a_small_run_reports_every_kind_and_the_rule():
    got = null.run(per_kind=30)
    assert set(got["kinds"]) == set(plan.KINDS)
    for one in got["kinds"].values():
        assert one["traders"] == 30 and 0 <= one["low"] <= one["high"] <= 1
    assert isinstance(got["may_publish"], bool)
    assert got["kinds"]["disposition"]["passed"] == 0


def test_wilson_interval():
    low, high = null.wilson(0, 1000)
    assert low == 0.0 and 0.003 < high < 0.005
