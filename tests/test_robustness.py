"""The bar rises with how much has been looked at, and the looking is counted.

These exist because of 2026-09-28: fifty-six comparisons, twelve levels over
|t| = 2, four claims carried forward, and every one of them dead three days
later. Nothing there was careless — it was the ordinary arithmetic of looking
at a lot of things at once.
"""
import math

import pytest

import analysis.robustness as robustness
from analysis.robustness import (deflated_sharpe, expected_best_t, record_trial, sensitivity,
                                 sidak_threshold, total_trials, trials, verdict)


@pytest.fixture(autouse=True)
def ledger_in_a_temp_dir(tmp_path, monkeypatch):
    """Never touch the real ledger: a line in it permanently raises the bar."""
    monkeypatch.setattr(robustness, "ledger_path", lambda: tmp_path / "trials.md")


# ---------------------------------------------------------------- the bar

def test_one_look_is_the_ordinary_two_sided_bar():
    assert sidak_threshold(1) == pytest.approx(1.96, abs=0.01)


def test_the_bar_rises_with_every_extra_look():
    bars = [sidak_threshold(k) for k in (1, 5, 20, 56, 200, 1000)]
    assert bars == sorted(bars)
    assert bars[0] < bars[-1]


def test_the_bar_rises_slowly_because_looking_is_not_free_but_not_ruinous():
    # Twenty looks is not twenty times worse than one. It is about half a t.
    assert sidak_threshold(20) - sidak_threshold(1) < 1.5
    assert sidak_threshold(20) > sidak_threshold(1)


def test_luck_alone_is_an_easier_bar_than_the_family_error_rate():
    # The luckiest of k is what an EMPTY search returns; Sidak asks for more.
    for k in (5, 20, 56, 200):
        assert expected_best_t(k) < sidak_threshold(k)


def test_what_luck_gives_also_rises_with_the_looking():
    values = [expected_best_t(k) for k in (2, 10, 100, 1000)]
    assert values == sorted(values)


def test_the_claim_that_died_would_not_have_cleared_the_bar_it_faced():
    """H1 scored |t| = 3.15 after 124 recorded trials. Five years later it was +0.61.

    The guard would have rejected it in advance, which is the whole argument for
    having the guard.
    """
    answer = verdict(3.15, trials_run=124)
    assert answer["sidak_bar"] == pytest.approx(3.53, abs=0.01)
    assert not answer["clears_sidak"]
    assert answer["beats_luck"]            # it was in the gap, and the gap is where things die


def test_a_sign_does_not_help_you(): 
    assert verdict(-4.0, trials_run=5)["clears_sidak"]
    assert verdict(+4.0, trials_run=5)["clears_sidak"]


# ---------------------------------------------------------------- the counting

def test_the_count_is_cumulative_across_searches_not_per_run():
    record_trial("first search", 20)
    record_trial("second search", 36)
    assert total_trials() == 56
    assert len(trials()) == 2


def test_a_search_that_found_nothing_still_counts():
    record_trial("found nothing at all", 40, best=None)
    assert total_trials() == 40
    assert "—" in trials()[0][1]


def test_the_ledger_only_grows():
    record_trial("one", 5)
    first = robustness.ledger_path().read_text()
    record_trial("two", 7)
    assert robustness.ledger_path().read_text().startswith(first)


def test_an_empty_ledger_is_no_trials_rather_than_an_error():
    assert trials() == [] and total_trials() == 0


def test_the_ledger_says_which_code_looked():
    record_trial("with a commit", 5)
    columns = [cell.strip() for cell in trials()[0][1].strip("|").split("|")]
    assert columns[3].startswith(("no-git",)) or len(columns[3]) >= 12


# ---------------------------------------------------------------- deflated Sharpe

def test_more_trials_deflate_the_same_sharpe_further():
    common = dict(sharpe=0.10, observations=1000, spread=0.05)
    few = deflated_sharpe(trials_run=5, **common)
    many = deflated_sharpe(trials_run=500, **common)
    assert few > many


def test_without_the_spread_across_trials_there_is_nothing_to_deflate_by():
    assert deflated_sharpe(0.1, 1000, 10, spread=None) is None
    assert deflated_sharpe(0.1, 1000, 10, spread=0.0) is None


def test_too_few_observations_says_nothing():
    assert deflated_sharpe(0.1, 1, 10, spread=0.05) is None


def test_extreme_non_normality_is_refused_rather_than_answered():
    # The variance term goes negative; the formula has nothing to say.
    assert deflated_sharpe(2.0, 500, 10, spread=0.1, skew=5.0, kurtosis=1.0) is None


def test_a_strong_sharpe_from_one_trial_is_believed_more_than_the_best_of_many():
    alone = deflated_sharpe(0.20, 2000, 1, spread=0.05)
    best_of_many = deflated_sharpe(0.20, 2000, 2000, spread=0.05)
    assert 0 <= best_of_many < alone <= 1


# ---------------------------------------------------------------- spike or plateau

def test_a_plateau_is_recognised_as_one():
    scores = {1: 0.8, 2: 0.9, 3: 1.0, 4: 0.9, 5: 0.7}
    shape = sensitivity(scores)
    assert shape["best_at"] == 3 and not shape["is_spike"]
    assert shape["neighbour_share"] == pytest.approx(0.9)


def test_a_spike_is_recognised_as_one():
    # One setting works and its neighbours do not: what fitting noise looks like.
    scores = {1: 0.05, 2: 0.02, 3: 1.0, 4: 0.01, 5: 0.03}
    shape = sensitivity(scores)
    assert shape["best_at"] == 3 and shape["is_spike"]
    assert shape["plateau_share"] == pytest.approx(1 / 5)


def test_the_best_at_an_edge_is_judged_on_the_one_neighbour_it_has():
    shape = sensitivity({1: 1.0, 2: 0.9, 3: 0.4})
    assert shape["best_at"] == 1 and shape["neighbours"] == pytest.approx(0.9)


def test_too_few_settings_to_have_a_shape():
    assert sensitivity({1: 1.0, 2: 0.5}) is None


def test_an_all_negative_sweep_reports_the_best_without_pretending_to_a_share():
    shape = sensitivity({1: -0.5, 2: -0.1, 3: -0.9})
    assert shape["best_at"] == 2 and shape["plateau_share"] is None
    assert shape["is_spike"] is None
