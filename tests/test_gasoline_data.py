import pytest

from analysis.directory import gasoline_data as D, gasoline_plan as P


def test_check_names_both_weeks_and_refuses_a_wrong_file():
    ok = D.check([[P.CHECK_PREVIOUS_WEEK, 226323], [P.CHECK_WEEK, 227200]])
    assert "change +877 (EIA said +877)" in ok
    with pytest.raises(D.Refused):
        D.check([[P.CHECK_PREVIOUS_WEEK, 226323], [P.CHECK_WEEK, 3655]])
    with pytest.raises(D.Refused):
        D.check([[P.CHECK_PREVIOUS_WEEK, 226000], [P.CHECK_WEEK, 227200]])
    with pytest.raises(D.Refused):
        D.check([[P.CHECK_WEEK, 227200]])


def test_it_is_the_eia_gasoline_file():
    assert P.SOURCE.endswith("WGTSTUS1w.xls") and "Energy Information Administration" in P.CREDIT


def test_save_and_load(tmp_path):
    p = str(tmp_path / "g.json")
    D.save([["2000-01-07", 1]], p)
    assert D.load(p) == [["2000-01-07", 1]]
