"""Many records in one call. docs/batch-decision.md is the decisions.

The test that matters most is the first one. A batch of fills is one table, and
pairing is what turns fills into trades; if the table is not split by applicant
first, one person's buy is closed by another person's sell and BOTH records get
round trips nobody made. It is the kind of bug that produces plausible numbers,
so it is tested against the measurement, not against the grouping function.
"""
import datetime as dt

import pytest

from engine import batch
from engine.batch import FILLS, ROUND_TRIP, Outcome, counts, grouped, inspect_many
from engine.record import LIVE

DAY = dt.datetime(2025, 6, 2, 9, 30)


def fill(minute, side, price, who, size=1, symbol="ESZ5", **extra):
    row = {"who": who, "symbol": symbol, "at": DAY + dt.timedelta(minutes=minute),
           "side": side, "size": size, "price": price}
    row.update(extra)
    return row


def closed_row(day, who, exit=5306.0, symbol="ESZ5", stop=5295.0):
    return {"who": who, "symbol": symbol,
            "entry_at": "2025-06-{:02d} 10:30".format(day),
            "exit_at": "2025-06-{:02d} 15:45".format(day),
            "direction": "long", "entry_price": 5300.0, "exit_price": exit,
            "size": 1, "stop_price": stop}


def two_applicants():
    """Interleaved in time, same instrument, opposite sides. Pooled, FIFO has
    plenty to close across the two; split, neither can touch the other."""
    return [fill(0, "buy", 5300.0, "A"), fill(30, "sell", 5320.0, "B"),
            fill(60, "sell", 5310.0, "A"), fill(90, "buy", 5290.0, "B")]


# --- the one that matters -------------------------------------------------


def test_one_applicants_fills_can_never_close_anothers():
    rows = two_applicants()
    told = {one.record_id: one for one in
            inspect_many(rows, "who", variants_tried=1, kind=FILLS,
                         market="cme_futures", commission=0.35)}
    assert sorted(told) == ["A", "B"]
    for key in ("A", "B"):
        alone = [{n: v for n, v in row.items() if n != "who"}
                 for row in rows if row["who"] == key]
        on_its_own = batch.measure_rows(alone, LIVE, 1, "cme_futures", 0.35, FILLS)
        assert told[key].sheet.trade_count == on_its_own.sheet.trade_count
        assert told[key].sheet.verdict == on_its_own.sheet.verdict
        assert told[key].sheet.trade_count == 1, "one round trip each, not two"

    # And the test can fire: hand the same four fills over as ONE record and
    # the pairing is different, which is exactly the damage grouping prevents.
    pooled = [{n: v for n, v in row.items() if n != "who"} for row in rows]
    assert batch.measure_rows(pooled, LIVE, 1, "cme_futures", 0.35,
                              FILLS).sheet.trade_count == 2


# --- isolation ------------------------------------------------------------


def test_a_record_nobody_can_read_does_not_stop_the_others():
    rows = ([closed_row(3, "A"), closed_row(4, "A")]
            + [{"who": "B", "symbol": "ESZ5"}]          # nothing else at all
            + [closed_row(5, "C"), closed_row(6, "C")])
    told = {one.record_id: one for one in
            inspect_many(rows, "who", variants_tried=1, market="cme_futures", commission=0.35)}
    assert told["A"].read and told["C"].read
    assert not told["B"].read
    assert told["B"].refused and not told["B"].broke
    assert counts(list(told.values())) == {"records": 3, "read": 2,
                                           "refused": 1, "broke": 0}


def test_a_crash_of_ours_is_named_as_ours_and_is_not_a_refusal(monkeypatch):
    """A bug of ours is not a message to a stranger -- and in a batch it is
    worse, because a crash blamed on an applicant is a verdict we never made."""
    real = batch.measure_rows

    def sometimes(rows, provenance, variants, *args, **kw):
        if any(row.get("exit_price") == 9999.0 for row in rows):
            raise ZeroDivisionError("a bug of ours")
        return real(rows, provenance, variants, *args, **kw)

    monkeypatch.setattr(batch, "measure_rows", sometimes)
    rows = [closed_row(3, "A"), closed_row(4, "A"),
            closed_row(5, "B", exit=9999.0),
            closed_row(6, "C"), closed_row(7, "C")]
    told = {one.record_id: one for one in
            inspect_many(rows, "who", variants_tried=1, market="cme_futures", commission=0.35)}
    assert told["A"].read and told["C"].read
    assert told["B"].broke.startswith("ZeroDivisionError")
    assert told["B"].refused == (), "ours is not counted with theirs"
    assert counts(list(told.values()))["broke"] == 1


# --- the bar --------------------------------------------------------------


def test_the_variant_count_is_never_defaulted():
    rows = [closed_row(3, "A"), closed_row(4, "A")]
    with pytest.raises(ValueError, match="no default"):
        inspect_many(rows, "who", market="cme_futures", commission=0.35)
    with pytest.raises(ValueError, match="no default"):
        inspect_many(rows, "who", variants_tried=1, variants_column="tried",
                     market="cme_futures", commission=0.35)


def test_a_count_per_record_comes_from_the_column_and_sets_that_records_bar():
    rows = [dict(closed_row(3, "A"), tried=1), dict(closed_row(4, "A"), tried=1),
            dict(closed_row(3, "B"), tried=200), dict(closed_row(4, "B"), tried=200)]
    told = {one.record_id: one for one in
            inspect_many(rows, "who", variants_column="tried", market="cme_futures", commission=0.35)}
    assert told["A"].variants_tried == 1 and told["B"].variants_tried == 200
    assert "1" in told["A"].sheet.by_code("A2").says
    assert "200" in told["B"].sheet.by_code("A2").says


def test_a_count_that_disagrees_inside_one_record_is_that_records_refusal():
    rows = [dict(closed_row(3, "A"), tried=1), dict(closed_row(4, "A"), tried=9),
            dict(closed_row(3, "B"), tried=4), dict(closed_row(4, "B"), tried=4)]
    told = {one.record_id: one for one in
            inspect_many(rows, "who", variants_column="tried", market="cme_futures", commission=0.35)}
    assert told["B"].read, "one record's bad column is not the batch's problem"
    assert not told["A"].read
    assert "more than one value" in told["A"].refused[0]


# --- the table ------------------------------------------------------------


def test_a_row_that_belongs_to_nobody_is_the_calls_problem_not_a_records():
    rows = [closed_row(3, "A"), {"symbol": "ESZ5"}]
    with pytest.raises(ValueError, match="belongs to no record"):
        inspect_many(rows, "who", variants_tried=1, market="cme_futures", commission=0.35)


def test_the_id_is_the_callers_key_and_never_reaches_the_engine():
    out = grouped([closed_row(3, "A"), closed_row(4, "B")], "who")
    assert [key for key, _ in out] == ["A", "B"]
    assert all("who" not in row for _, mine in out for row in mine)


def test_records_come_back_in_the_order_they_first_appear():
    rows = [closed_row(3, "C"), closed_row(3, "A"), closed_row(4, "C"),
            closed_row(4, "A"), closed_row(5, "B"), closed_row(6, "B")]
    assert [one.record_id for one in
            inspect_many(rows, "who", variants_tried=1,
                         market="cme_futures", commission=0.35)] == ["C", "A", "B"]


def test_who_applied_first_changes_nothing_about_anybody_else():
    """A batch that carried state between records would answer differently for
    the same applicant depending on the company they arrived in."""
    first = [closed_row(3, "A"), closed_row(4, "A"), closed_row(5, "B"),
             closed_row(6, "B"), closed_row(7, "B")]
    second = list(reversed(first))
    one = {x.record_id: x for x in inspect_many(first, "who", variants_tried=4,
                                                market="cme_futures", commission=0.35)}
    two = {x.record_id: x for x in inspect_many(second, "who", variants_tried=4,
                                                market="cme_futures", commission=0.35)}
    for key in one:
        assert [(f.code, f.outcome, f.says) for f in one[key].sheet.findings] == \
               [(f.code, f.outcome, f.says) for f in two[key].sheet.findings]


def test_the_batch_only_counts_and_does_not_rank():
    """Section 5 of the decisions: a sorted list of 500 verdicts is a 500-trial
    search by the firm, and the bar on each sheet was built for the applicant's
    search. Nothing here may quietly become that report."""
    assert not hasattr(batch, "best")
    assert not hasattr(batch, "rank")
    assert set(counts([Outcome("A", 1)])) == {"records", "read", "refused", "broke"}


def test_an_unknown_market_is_the_calls_mistake_once_not_everybodys():
    with pytest.raises(ValueError, match="this batch knows"):
        inspect_many([closed_row(3, "A")], "who", variants_tried=1,
                     market="tulips")


def test_a_batch_of_many_records_comes_back_as_many_records():
    """Not a performance test -- the timings are measured in the decisions, and
    500 evaluation accounts is about 22 seconds. This only holds the shape:
    every record in, every record out, under its own id, none merged."""
    rows = []
    for i in range(30):
        who = "acct-{:03d}".format(i)
        for day in range(3, 3 + 6):
            rows.append(closed_row(day, who, exit=5300.0 + (day % 4) + i * 0.25))
    told = inspect_many(rows, "who", variants_tried=1,
                        market="cme_futures", commission=0.35)
    assert len(told) == 30
    assert len({one.record_id for one in told}) == 30
    assert counts(told)["read"] == 30
    assert {one.sheet.trade_count for one in told} == {6}
