import pytest

from analysis.directory import weekly as W, weekly_series as WS

S = WS.SERIES["continued"]


def _csv(weeks, jurisdictions=53):
    lines = ["st,rptdate,c1,c2,c3,c8"]
    for week in weeks:
        for i in range(jurisdictions):
            lines.append("S{},{},1,x,5,{}".format(i, week, 100 + i))
    return lines


def test_continued_weeks_are_keyed_by_the_week_they_reflect():
    got = WS.parse_continued(_csv(["2026-12-05", "2026-12-12"]))
    assert got[0][0] == "2026-11-28" and got[1][0] == "2026-12-05"
    assert got[0][1] == sum(100 + i for i in range(53))


def test_a_week_with_missing_jurisdictions_is_dropped():
    got = WS.parse_continued(_csv(["2026-12-05"]) + [l for l in _csv(["2026-12-12"], 50)[1:]])
    assert [g[0] for g in got] == ["2026-11-28"]
    with pytest.raises(WS.Refused):
        WS.parse_continued(["st,rptdate,c3", "a,2026-01-03,5"])


def test_the_check_refuses_a_file_keyed_to_the_wrong_week():
    check = WS.level_check((("2026-12-05", 1658055),), 0.02)
    assert "1658055" in check([["2026-12-05", 1660000]])
    with pytest.raises(WS.Refused):
        check([["2026-12-05", 1716019]])          # the next week's figure: 3.5% off
    with pytest.raises(WS.Refused):
        check([["2026-12-12", 1716019]])


def test_the_spec_and_the_excluded_years():
    assert S.weekday == 5 and S.excluded_years == (2020, 2021) and S.first_evidence_year == 1987
    from datetime import date
    fig = {}
    d = date(1987, 1, 3)
    while d.year <= 2026:
        fig[d] = 1000 + d.timetuple().tm_yday
        d = date.fromordinal(d.toordinal() + 7)
    years = [y for y, _ in W.evidence_years(S, fig, date(2024, 6, 1), 5)]
    assert 2021 not in years and 2020 not in years and years == [2023, 2022, 2019, 2018, 2017]
