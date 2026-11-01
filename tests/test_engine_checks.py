"""The nine lines below gate 1, each asked the one question it exists to answer.

Two properties are asserted here more than once, because they are the whole
reason the module is thin:

  * EVERY NUMBER COMES FROM THE MEASURED MACHINERY. The luck floor is
    `expected_best_t`, the bar is `sidak_threshold`, the standard error is
    `cluster_test`'s two-way one. Several tests compare the finding's number to
    the function's own output rather than to a literal, so that a reimplemented
    statistic would fail even if it were nearly right.

  * THE BAR COMES FROM THE SUBMITTER'S VARIANT COUNT, NEVER FROM OUR LEDGER.
    Our 353 trials are the price of our own looking. Charging a stranger for it
    would be a statistical error as well as an unfairness, so one test pins the
    bar to the submitter's number and against ours.
"""
import datetime as dt

import numpy as np
import pytest

from analysis.robustness import expected_best_t, sidak_threshold, total_trials
from analysis.stopping import needed_net_bps
from engine.table import missing
from engine.checks import (measure, a1_sample, a2_self_reported, c1_costs, c2_survives_cost,
                           c3_beats_doing_nothing, c4_clustering, c5_one_name,
                           g2_luck_floor, g3_mirror, inspect, to_frame, _value_column)
from engine.markets.us_equity import USEquityCost
from engine.record import ABSENT, BACKTEST, LIVE, read
from engine.sheet import FAIL, NOT_RUN, NOTE, PASS, STAGE_UNREADABLE, VOID
from engine.gates import VOID_BANNER

MODEL = USEquityCost()
SPREAD = {"spread": 0.01}


def spread_of(trade):
    return dict(SPREAD)


def row(symbol="AAPL", day=12, direction="long", entry=182.40, exit=184.10,
        size=100, stop=180.50):
    return {
        "symbol": symbol,
        "entry_at": "2025-03-{:02d} 10:30".format(day),
        "exit_at": "2025-03-{:02d} 15:45".format(day),
        "direction": direction,
        "entry_price": entry,
        "exit_price": exit,
        "size": size,
        "stop_price": "" if stop is None else stop,
    }


JITTER = (-0.20, 0.35, -0.10, 0.25, -0.30)   # fixed, so every run reads the same


def spread_out(count=24, winner=1.70, **over):
    """Trades across several names and several days, so clustering has something
    to cluster, and with a fixed spread of outcomes, because a column of
    identical numbers has no standard error and no test can be run on it.
    """
    out = []
    for i in range(count):
        moved = winner + JITTER[i % len(JITTER)] * (1 if winner > 0.5 else 0.1)
        out.append(row(symbol="ABCDEF"[i % 6], day=3 + (i % 18),
                       exit=182.40 + moved, **over))
    return out


def record_of(rows, variants_tried=40, provenance=LIVE, **over):
    return read(rows, provenance=provenance, variants_tried=variants_tried, **over)


def frame_of(rows, **over):
    record = record_of(rows, **over)
    return to_frame(record, MODEL, spread_of), record


# --- the frame the measured functions are handed --------------------------


def test_the_frame_carries_gross_cost_and_net_for_every_trade():
    frame, _ = frame_of(spread_out(6))
    assert len(frame) == 6
    assert frame["priced"].all()
    assert list(frame["net"]) == pytest.approx(
        list(frame["gross"] - frame["cost"]))


def test_cost_is_charged_per_share_not_as_a_share_of_notional():
    """The most expensive arithmetic mistake in the research that preceded this."""
    small, _ = frame_of([row(size=100)])
    large, _ = frame_of([row(size=200)])
    assert large["cost"][0] == pytest.approx(2 * small["cost"][0], rel=0.02)


def test_a_short_that_fell_is_a_winner():
    frame, _ = frame_of([row(direction="short", entry=184.10, exit=182.40, stop=186.0)])
    assert frame["direction"][0] == "SHORT"
    assert frame["gross"][0] > 0


def test_a_trade_the_model_cannot_price_is_marked_not_guessed():
    record = record_of(spread_out(6))
    frame = to_frame(record, MODEL, extras_for=None)   # no spread supplied
    assert not any(frame["priced"])
    assert all(missing(value) for value in frame["cost"])
    assert all(missing(value) for value in frame["net_r"])


def test_without_stops_the_value_read_is_basis_points_and_not_r():
    _, record = frame_of(spread_out(6, stop=None))
    assert record.stops == ABSENT
    assert _value_column(record) == "net_bps"


# --- G2: the luck floor ---------------------------------------------------


def test_the_luck_floor_is_the_measured_function_not_a_literal():
    frame, record = frame_of(spread_out())
    found = g2_luck_floor(frame, record, "net_r")
    assert found.measured["luck_floor"] == pytest.approx(expected_best_t(40))


def test_the_luck_floor_follows_the_submitters_variant_count_not_our_ledger():
    """Ours is the price of OUR looking. A stranger does not pay it."""
    frame, record = frame_of(spread_out(), variants_tried=3)
    assert g2_luck_floor(frame, record, "net_r").measured["luck_floor"] == \
        pytest.approx(expected_best_t(3))
    assert expected_best_t(3) != pytest.approx(expected_best_t(total_trials()))


def test_a_record_that_cannot_clear_the_luck_floor_fails_the_gate():
    noisy = []
    for i in range(24):
        noisy.append(row(symbol="ABCDEF"[i % 6], day=3 + (i % 18),
                         exit=182.40 + (1.0 if i % 2 else -1.0)))
    frame, record = frame_of(noisy)
    assert g2_luck_floor(frame, record, "net_r").outcome == FAIL


# --- G3: the mirror, which killed four findings -------------------------


def test_one_side_working_and_the_other_losing_fails_the_mirror():
    rows = []
    for i in range(12):
        rows.append(row(symbol="ABCDEF"[i % 6], day=3 + i,
                        exit=182.40 + 1.70 + JITTER[i % 5]))
    for i in range(12):
        rows.append(row(symbol="ABCDEF"[i % 6], day=3 + i, direction="short",
                        entry=184.10, exit=185.80 + JITTER[i % 5], stop=186.0))
    frame, _ = frame_of(rows)
    found = g3_mirror(frame, "net_r")
    assert found.outcome == FAIL
    assert "market direction" in found.says


def test_both_sides_pointing_the_same_way_passes_the_mirror():
    rows = []
    for i in range(12):
        rows.append(row(symbol="ABCDEF"[i % 6], day=3 + i,
                        exit=182.40 + 1.70 + JITTER[i % 5]))
    for i in range(12):
        rows.append(row(symbol="ABCDEF"[i % 6], day=3 + i, direction="short",
                        entry=184.10, exit=182.40 + JITTER[i % 5], stop=186.0))
    frame, _ = frame_of(rows)
    assert g3_mirror(frame, "net_r").outcome == PASS


def test_a_one_sided_book_cannot_be_mirrored_and_says_so():
    frame, _ = frame_of(spread_out())
    found = g3_mirror(frame, "net_r")
    assert found.outcome == NOT_RUN
    assert "mirror" in found.says


# --- C1 and C2: the cost ------------------------------------------------


def test_c1_reports_what_was_charged_and_what_share_of_the_gross_it_was():
    frame, _ = frame_of(spread_out())
    found = c1_costs(frame, MODEL)
    assert found.outcome == PASS
    assert found.measured["cost_total"] == pytest.approx(float(frame["cost"].sum()))


def test_c1_does_not_pass_when_a_trade_could_not_be_priced():
    record = record_of(spread_out(6))
    found = c1_costs(to_frame(record, MODEL, extras_for=None), MODEL)
    assert found.outcome == NOT_RUN


def test_an_edge_thinner_than_its_cost_fails_c2():
    thin, _ = frame_of(spread_out(winner=0.005))
    found = c2_survives_cost(thin, "net_r")
    assert found.outcome == FAIL
    assert found.measured["net_mean"] < 0


def test_an_edge_that_survives_its_cost_passes_c2():
    fat, _ = frame_of(spread_out(winner=1.70))
    assert c2_survives_cost(fat, "net_r").outcome == PASS


# --- C3: the economic bar -----------------------------------------------


def test_the_economic_bar_runs_without_stops_because_it_was_never_in_r():
    """The correction of 1 November 2026. docs/economic-bar-without-r.md."""
    frame, record = frame_of(spread_out(stop=None))
    found = c3_beats_doing_nothing(frame, record, "net_bps")
    assert found.outcome in (PASS, FAIL)
    assert "basis points" in found.says


def test_taking_the_stops_away_does_not_change_the_economic_bar():
    """THE test of the whole correction: the same trades judged with stops and
    without must get the same economic answer, because the stop was never part
    of the question. If this ever fails, C3 has gone back into R."""
    with_stops, record_a = frame_of(spread_out())
    without, record_b = frame_of(spread_out(stop=None))
    a = c3_beats_doing_nothing(with_stops, record_a, "net_r")
    b = c3_beats_doing_nothing(without, record_b, "net_bps")
    assert a.outcome == b.outcome
    assert a.measured["economic_bar"] == pytest.approx(b.measured["economic_bar"])
    assert a.measured["measured"] == pytest.approx(b.measured["measured"])


def test_the_bar_is_the_measured_function_and_the_measurement_is_money():
    """Both sides pinned to what they claim to be: the bar to stopping's own
    number, and the measurement to basis points of notional."""
    frame, record = frame_of(spread_out())
    found = c3_beats_doing_nothing(frame, record, "net_r")
    test = measure(frame, "net_bps")
    days = len({row["date"] for row in frame.rows})
    assert found.measured["economic_bar"] == pytest.approx(needed_net_bps(test["n"], days))
    assert found.measured["measured"] == pytest.approx(float(frame["net_bps"].mean()))


def test_the_cost_is_charged_once_and_only_on_the_measured_side():
    """Until 1 November 2026 the bar carried + cost_bps while the measurement was
    net of cost, so every record paid its costs twice. A dearer spread must move
    what the record kept and must NOT move the bar."""
    cheap, record = frame_of(spread_out())
    dear = to_frame(record, MODEL, lambda trade: {"spread": 0.40})
    a = c3_beats_doing_nothing(cheap, record, "net_r")
    b = c3_beats_doing_nothing(dear, record, "net_r")
    assert b.measured["measured"] < a.measured["measured"]
    assert b.measured["economic_bar"] == pytest.approx(a.measured["economic_bar"])


def test_the_r_route_asks_a_different_question_when_stops_vary():
    """Why the unit was not merely cosmetic. Dividing each trade by its own stop
    and then averaging weights tight-stopped trades up -- and in this record it
    weights them up by 80%, in the generous direction, which is the direction a
    cost figure is never allowed to move."""
    rows = []
    for i in range(24):
        moved = 1.70 + JITTER[i % len(JITTER)]
        rows.append(row(symbol="ABCDEF"[i % 6], day=3 + (i % 18),
                        exit=182.40 + moved, stop=180.50 if i % 2 else 173.00))
    frame, record = frame_of(rows)
    money = float(frame["net_bps"].mean())
    in_r_route = measure(frame, "net_r")["mean"] * float(frame["stop_bps"].mean())
    assert in_r_route > money * 1.5
    found = c3_beats_doing_nothing(frame, record, "net_r")
    assert found.measured["measured"] == pytest.approx(money)


def test_the_economic_bar_says_whose_caps_it_used():
    frame, record = frame_of(spread_out())
    found = c3_beats_doing_nothing(frame, record, "net_r")
    assert found.outcome in (PASS, FAIL)
    assert "our own position caps" in found.says
    assert found.measured["under_our_caps"] == 1.0


# --- C4: two-way clustering ---------------------------------------------


def test_the_clustered_score_is_the_two_way_one_and_never_the_naive_one():
    frame, record = frame_of(spread_out())
    measured = measure(frame, "net_r")
    found = c4_clustering(frame, record, "net_r")
    assert found.measured["clustered_t"] == pytest.approx(measured["cluster_t"])
    assert found.measured["naive_t"] == pytest.approx(measured["naive_t"])


def test_letting_a_whole_day_move_together_lowers_the_score_not_raises_it():
    """Measured on the research rows the day-clustered error was a third larger
    than the symbol-clustered one, and three of four claims died of it. A record
    whose days move as one must show the same direction here."""
    rows = []
    for d in range(6):
        for symbol in "ABCDEF":
            moved = 2.0 if d % 2 else -1.2
            rows.append(row(symbol=symbol, day=3 + d,
                            exit=182.40 + moved + (0.01 if symbol == "A" else 0.0)))
    frame, record = frame_of(rows)
    found = c4_clustering(frame, record, "net_r")
    assert abs(found.measured["clustered_t"]) < abs(found.measured["naive_t"])
    assert found.outcome == FAIL


def test_the_bar_c4_is_read_against_is_the_submitters_sidak_floor():
    frame, record = frame_of(spread_out(), variants_tried=40)
    found = c4_clustering(frame, record, "net_r")
    assert found.measured["bar"] == pytest.approx(sidak_threshold(40))
    assert found.measured["bar"] != pytest.approx(sidak_threshold(total_trials()))


# --- C5: one name carrying the result ------------------------------------


def test_a_result_carried_by_one_name_from_few_trades_fails_c5():
    rows = [row(symbol="A", day=3 + i, exit=182.40 + 20.0 + JITTER[i % 5])
            for i in range(3)]
    rows += [row(symbol="BCDEF"[i % 5], day=3 + i,
                 exit=182.40 + 0.20 + JITTER[i % 5] * 0.1) for i in range(15)]
    frame, _ = frame_of(rows)
    found = c5_one_name(frame, "net_r")
    assert found.outcome == FAIL
    assert found.measured["top_symbol_share_pct"] > 50
    assert found.measured["top_symbol_trades_pct"] < 50


def test_a_result_spread_evenly_across_names_passes_c5():
    frame, _ = frame_of(spread_out())
    assert c5_one_name(frame, "net_r").outcome == PASS


def test_c5_has_nothing_to_say_about_a_single_name():
    frame, _ = frame_of([row(day=3 + i, exit=182.40 + 1.70 + JITTER[i % 5])
                         for i in range(6)])
    assert c5_one_name(frame, "net_r").outcome == NOT_RUN


# --- A1 and A2: the advisories ------------------------------------------


def test_a1_reports_how_many_trades_would_settle_an_effect_of_this_size():
    frame, record = frame_of(spread_out())
    found = a1_sample(frame, record, "net_r")
    assert found.outcome in (NOTE, FAIL)
    assert found.measured["trades_have"] == 24
    assert found.measured["trades_needed"] >= 1


def test_a1_says_when_nobody_could_tell_skill_from_luck_at_this_size():
    """A shortage of data is a property of the sample, never evidence about the
    edge -- so the sentence names both of us, not the submitter alone."""
    rows = [row(symbol="ABCDEF"[i % 6], day=3 + (i % 9),
                exit=182.40 + 0.05 + (3.0 if i % 2 else -2.9)) for i in range(12)]
    frame, record = frame_of(rows)
    found = a1_sample(frame, record, "net_r")
    assert found.outcome == FAIL
    assert found.measured["trades_needed"] > 4 * found.measured["trades_have"]
    assert "not us, and not the submitter" in found.says


def test_a1_declares_when_it_had_to_measure_in_basis_points():
    frame, record = frame_of(spread_out(stop=None))
    found = a1_sample(frame, record, "net_bps")
    assert "basis points" in found.says
    assert "not in R" in found.says


def test_a2_is_always_a_note_and_shows_what_a_bigger_count_would_cost():
    found = a2_self_reported(record_of(spread_out()))
    assert found.outcome == NOTE
    assert found.measured["bar_at_five_times"] > sidak_threshold(40)
    assert "cannot check that number" in found.says


# --- the whole sheet -----------------------------------------------------


def test_a_line_that_could_not_be_read_is_not_reported_as_falling_short():
    """A one-sided book cannot be mirrored. That is a gap in the file, and the
    sheet is not entitled to turn it into a statement about the record."""
    sheet = inspect(record_of(spread_out()), MODEL, spread_of)
    assert sheet.by_code("G3").outcome == NOT_RUN
    assert sheet.verdict == "not_proven"
    assert sheet.stage == STAGE_UNREADABLE
    assert not sheet.gradeable


def test_a_live_record_gets_all_ten_lines_in_order():
    sheet = inspect(record_of(spread_out()), MODEL, spread_of)
    assert [f.code for f in sheet.findings] == [
        "G1", "G2", "G3", "C1", "C2", "C3", "C4", "C5", "A1", "A2"]
    assert sheet.market == "us_equity"
    assert sheet.trade_count == 24
    assert sheet.symbol_count == 6


def test_the_sheets_bar_and_score_are_in_the_same_unit():
    sheet = inspect(record_of(spread_out()), MODEL, spread_of)
    assert sheet.bar == pytest.approx(sidak_threshold(40))
    assert sheet.measured_t == pytest.approx(
        abs(measure(to_frame(record_of(spread_out()), MODEL, spread_of),
                    "net_r")["cluster_t"]))
    assert sheet.share_of_bar == pytest.approx(sheet.measured_t / sheet.bar)


def test_a_backtest_is_voided_before_anything_is_measured():
    """A figure printed beside the word void gets quoted without the word."""
    sheet = inspect(record_of(spread_out(), provenance=BACKTEST), MODEL, spread_of)
    assert sheet.verdict == VOID
    assert len(sheet.findings) == 1
    assert sheet.measured_t is None and sheet.bar is None
    assert VOID_BANNER in sheet.findings[0].says


def test_nothing_in_the_sheet_is_a_score_out_of_a_hundred():
    sheet = inspect(record_of(spread_out()), MODEL, spread_of)
    assert not hasattr(sheet, "score")
    assert sheet.share_of_bar is None or isinstance(sheet.share_of_bar, float)
