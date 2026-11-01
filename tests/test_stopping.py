"""The stopping rule, which is code so that it cannot be reinterpreted.

The test that matters most is `test_a_result_below_luck_is_nothing_however_good_it_looks`:
a form can have an agreeing mirror and a healthy positive net and still be what an
EMPTY search of k looks returns. That is the case the rule exists for, and it had
already arrived before the rule was written.

The second is `test_a_power_gap_never_continues`. A gap is a property of the
SAMPLE, not evidence of an effect, and the whole risk at this stage is reading
"our test was too weak" as "there is probably something there".
"""
import pytest

from analysis import stopping
from analysis.robustness import expected_best_t, sidak_threshold
from analysis.stopping import (ALIVE, NOTED, NOTHING, economic_threshold, needed_net_bps,
                               evidence, power_gap, should_stop, state)

TRIALS = 353
BAR = sidak_threshold(TRIALS)
LUCK = expected_best_t(TRIALS)


def row(**over):
    base = {"form": "X", "t_two_way": 0.0, "t_symbol": 0.0, "beta": False,
            "net_bps": 1.0, "r": 0.01, "required": 0.10,
            "sd_outcome_bps": 100.0, "e_abs_z": 0.6, "cost_bps": 2.0,
            "n": 10_000, "days": 1_000}
    base.update(over)
    return base


# --- the evidence axis -------------------------------------------------------

def test_a_result_below_luck_is_nothing_however_good_it_looks():
    """Candidate 2 form D: mirror agreeing, net +3.02bp, and |t| 1.39 against a
    luck floor of 2.946. Not "short of the bar" -- short of what nothing returns."""
    assert LUCK > 2.9
    assert evidence(1.39, 1.39, True, 3.02, TRIALS) == NOTHING
    assert evidence(-1.39, -1.39, True, 99.0, TRIALS) == NOTHING


def test_between_luck_and_the_bar_is_noted_and_never_more():
    middle = (LUCK + BAR) / 2
    assert evidence(middle, middle, True, 5.0, TRIALS) == NOTED


def test_alive_needs_all_four_conditions():
    """Each is blind to what the others catch, so none of them alone is enough."""
    good = dict(two_way_t=BAR + 0.1, symbol_t=BAR + 0.1, mirror_agrees=True,
                net_bps=5.0, trials=TRIALS)
    assert evidence(**good) == ALIVE
    for broken in ({"symbol_t": BAR - 0.5},      # one name carrying the aggregate
                   {"mirror_agrees": False},     # beta wearing a label
                   {"net_bps": -0.1}):           # real, significant, worth nothing
        assert evidence(**{**good, **broken}) == NOTED, broken


def test_a_missing_t_is_nothing_not_a_pass():
    assert evidence(None, None, True, 5.0, TRIALS) == NOTHING


def test_searching_more_raises_the_bar_for_whatever_is_left():
    """Which is itself an argument for stopping: every extra look makes the
    survivors harder to prove, so a search that finds nothing is not free."""
    assert sidak_threshold(1_000) > sidak_threshold(TRIALS)
    assert expected_best_t(1_000) > expected_best_t(TRIALS)


# --- the economic threshold, which is derived and not chosen -----------------

def test_the_economic_floor_is_the_benchmark_gate_G2_already_uses():
    from core.config import CONFIG
    assert CONFIG["stopping"]["benchmark_annual_return"] == pytest.approx(0.0429)
    # +19.8% over 4.3 years, which is the row phase 7 called the verdict.
    assert (1.198) ** (1 / 4.3) - 1 == pytest.approx(0.0429, abs=5e-5)


def test_the_firing_rate_is_read_off_the_form_not_assumed():
    assert stopping.signals_per_day(32_930, 1_063) == pytest.approx(30.98, abs=0.01)
    assert stopping.signals_per_day(10_995, 1_045) == pytest.approx(10.52, abs=0.01)
    assert stopping.signals_per_day(10, 0) == 0.0


def test_a_cheaper_form_has_a_lower_economic_threshold():
    dear = economic_threshold(85.0, 10.0, 32_930, 1_063)
    cheap = economic_threshold(85.0, 1.0, 32_930, 1_063)
    assert cheap < dear


def test_a_form_that_never_fires_has_no_economic_threshold():
    import math
    assert math.isnan(economic_threshold(85.0, 2.0, 0, 1_000))
    assert math.isnan(economic_threshold(0.0, 2.0, 10_000, 1_000))


# --- the power axis ----------------------------------------------------------

def test_no_gap_when_the_statistical_bar_is_the_easier_one():
    """The comfortable case, and candidate 1's: anything affordable was provable."""
    assert power_gap(required_r=0.10, economic_r=0.18, days_held=355) is None


def test_a_gap_is_measured_in_sessions_and_says_whether_it_closes():
    gap = power_gap(required_r=0.1002, economic_r=0.0893, days_held=1_063,
                    obtainable=2_608)
    assert gap["closable"] is True
    assert gap["sessions_needed"] == pytest.approx(1_063 * (0.1002 / 0.0893) ** 2)
    wide = power_gap(required_r=0.1525, economic_r=0.0609, days_held=1_045,
                     obtainable=2_608)
    assert wide["closable"] is False
    assert wide["short_by"] > 2


def test_a_closable_gap_is_not_a_validated_candidate():
    """The reading this module exists to prevent. Candidate 2 form A's gap closes
    with obtainable history, and its OBSERVED estimate is 0.42x the economic
    threshold -- so closing it would change nothing about this candidate."""
    one = state(row(t_two_way=-1.41, t_symbol=-1.0, net_bps=-1.17, r=-0.0372,
                    required=0.1002, sd_outcome_bps=146.1, e_abs_z=0.582,
                    cost_bps=3.33, n=32_930, days=1_063), TRIALS)
    assert one["evidence"] == NOTHING
    assert one["gap"] is not None and one["gap"]["closable"] is True
    assert one["observed_r"] < one["gap"]["worth_having_from"]


# --- the decision ------------------------------------------------------------

def test_a_power_gap_never_continues():
    gapped = state(row(t_two_way=-1.39, r=-0.0557, required=0.1525,
                       sd_outcome_bps=169.6, e_abs_z=0.734, cost_bps=3.33,
                       n=10_995, days=1_045), TRIALS)
    stop, why = should_stop([gapped])
    assert stop is True
    assert "POWER GAP" in why and "not a reason to keep looking" in why


def test_one_alive_form_continues_and_opens_the_seal_once():
    alive = state(row(t_two_way=BAR + 0.5, t_symbol=BAR + 0.5, net_bps=4.0,
                      beta=False), TRIALS)
    assert alive["evidence"] == ALIVE
    stop, why = should_stop([alive])
    assert stop is False
    assert "ONCE" in why


def test_nothing_alive_means_stop():
    dead = [state(row(t_two_way=0.8, t_symbol=0.5, net_bps=-2.8), TRIALS),
            state(row(t_two_way=1.39, t_symbol=1.0, net_bps=3.02), TRIALS)]
    stop, why = should_stop(dead)
    assert stop is True
    assert "nothing to continue on" in why


# --- the binding bar, which I had backwards --------------------------------

def test_the_binding_bar_is_the_harder_of_the_two_whichever_it_is():
    """I labelled "no power gap" as comfortable and "a gap" as the problem, then
    called the no-gap forms dead on paper and the gapped ones alive. BOTH cases
    contain effects that are provable and worth having -- everything at or above
    this bar. The gap says only which bar binds and whether there is a blind spot
    under it."""
    assert stopping.binding_bar(0.1423, 0.1836) == pytest.approx(0.1836)
    assert stopping.binding_bar(0.2256, 0.1247) == pytest.approx(0.2256)
    assert stopping.binding_bar(None, 0.1) is None


def test_dead_on_paper_compares_the_binding_bar_with_what_anyone_has_measured():
    """Candidate 3, every form: the smallest worthwhile provable effect is 1.75x
    to 2.8x the nearest published effect in its family."""
    verdict = stopping.dead_on_paper(0.1423, 0.1836, published_r=0.1049)
    assert verdict["dead"] is True
    assert verdict["times_published"] == pytest.approx(1.75, abs=0.01)
    # And a candidate whose bar sits under the published magnitude is not dead.
    assert stopping.dead_on_paper(0.1195, 0.0800, published_r=0.1265)["dead"] is False


def test_no_published_anchor_is_not_the_same_as_dead():
    """Candidate 2 had no comparable published magnitude and was tested anyway:
    an unanchored hypothesis is unjudged, not refuted."""
    assert stopping.dead_on_paper(0.1002, 0.0893, published_r=None) is None


def test_the_binding_bar_changes_no_verdict_already_reached():
    """Added AFTER candidates 1 and 2 were judged, so it has to be shown not to
    move them. It is a definition over two numbers that were already there, and
    the evidence axis does not consult it at all."""
    for one in (row(t_two_way=0.80, t_symbol=0.5, net_bps=-2.79, required=0.1197),
                row(t_two_way=-1.39, t_symbol=-1.0, net_bps=3.02, required=0.1525)):
        before = evidence(one["t_two_way"], one["t_symbol"], one["beta"] is False,
                          one["net_bps"], TRIALS)
        assert before == NOTHING
        assert state(one, TRIALS)["evidence"] == NOTHING


def test_splitting_the_bar_in_two_did_not_change_its_value():
    """The 1 November 2026 split: analysis/ still compares a GROSS R against a
    bar that carries the cost, and that is right here. The engine uses the bps
    half instead. See docs/economic-bar-without-r.md."""
    per_r, cost, n, days = 85.0, 10.0, 32_930, 1_063
    assert economic_threshold(per_r, cost, n, days) == pytest.approx(
        (needed_net_bps(n, days) + cost) / per_r)


def test_what_a_trade_must_keep_does_not_depend_on_any_stop():
    """needed_net_bps takes no stop and cannot be made to take one."""
    import math
    assert needed_net_bps(32_930, 1_063) > 0
    assert math.isnan(needed_net_bps(0, 1_000))
