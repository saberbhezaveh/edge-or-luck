import re
from pathlib import Path

import pytest

from analysis.directory import weekly as W, weekly_series as WS

S = WS.SERIES["continued"]
DOC = re.sub(r"\s+", " ", Path(S.doc).read_text())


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


def test_the_doc_agrees_with_the_spec():
    assert "`Y` in (5, 10, 15)" in DOC and S.years == (5, 10, 15)
    assert "`a` in (0.5, 1, 2)" in DOC and S.pseudo == (0.5, 1.0, 2.0)
    assert "Burn-in 1987 to 1999" in DOC and S.burn_in == range(1987, 2000)
    assert "training 2000 to 2014" in DOC and S.train == range(2000, 2015)
    assert "2015 to 2025" in DOC and S.test == range(2015, 2026)
    assert "2000 resamples" in DOC and S.bootstrap == 2000 and "seed 20270102" in DOC and S.seed == 20270102
    assert "at least 30 scored" in DOC and S.fewest_live == 30
    assert "2020 and 2021 are **kept in the test**" in DOC and "2020 and 2021 are left out as evidence" in DOC.replace("**", "")
    assert S.excluded_years == (2020, 2021) and "among the years 1987 and later" in DOC and S.first_evidence_year == 1987
    assert "1,658,055" in DOC and "2,100 weeks" in DOC and "1,634,644" in DOC
    assert "never covers" in DOC.lower() and "Department of Labor" in S.credit
    assert "p = (u + a) / (n + 2a)" in DOC.replace("`", "")


def test_the_real_file_matches_what_dol_printed():
    import json
    p = Path(S.data)
    if p.exists():
        weeks = json.loads(p.read_text())["weeks"]
        assert "1634644" in S.check(weeks)


def test_the_real_backtest_is_the_one_in_the_doc():
    import json
    r = json.loads(Path(S.backtest_file).read_text())
    assert r["best"] == [15, 0.5] and r["n_train"] == 783 and r["n_test"] == 574 and r["passes"] is True
    assert (round(r["brier_model"], 4), round(r["brier_b"], 4), round(r["brier_half"], 4)) == (0.1487, 0.2349, 0.25)
    assert (round(r["gap_vs_b"], 4), round(r["ci"][0], 4), round(r["ci"][1], 4)) == (-0.0861, -0.1027, -0.0695)
    assert round(r["hit"], 2) == 0.79 and round(r["base_rate_train"], 3) == 0.39
    for text in ("`Y` = 15, `a` = 0.5", "0.1487", "0.2349", "-0.0861", "-0.1027 to -0.0695", "79%", "gate is passed"):
        assert text in DOC
    assert W.is_live(S)


def test_the_title_never_runs_into_the_pill_even_in_the_wider_runner_font(tmp_path):
    import matplotlib
    from analysis.directory import charts
    f = {"id": "continued-2027-01-02", "week_end": "2027-01-02", "made_at": "2026-12-28T17:46:36Z", "p_higher": 0.96875,
         "evidence": [15, 15], "past": [], "params": {"years": 15, "pseudo": 0.5}, "result": None}
    with matplotlib.rc_context({"font.family": "DejaVu Sans"}):
        seen = {}
        real = charts._save
        def spy(fig, target):
            width = fig.get_figwidth() * fig.dpi
            seen["right"] = fig.texts[0].get_window_extent(fig.canvas.get_renderer()).x1 / width
            real(fig, target)
        charts_save, charts._save = charts._save, spy
        try:
            W.draw(S, f, tmp_path / "c.png")
        finally:
            charts._save = charts_save
    assert seen["right"] <= 0.74


def test_fit_shrinks_a_text_that_would_run_off_the_picture():
    from analysis.directory import charts
    plt = charts._plt()
    fig = plt.figure(figsize=(6, 3), dpi=100)
    t = fig.text(0.04, 0.5, "A rather long title " * 2, size=30)
    charts.fit(fig, t)
    assert t.get_size() < 30
    assert t.get_window_extent(fig.canvas.get_renderer()).x1 / 600 <= 0.97
    plt.close(fig)
