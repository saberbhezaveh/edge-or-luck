import re
from pathlib import Path

from analysis.directory import weekly as W, weekly_series as WS

S = WS.SERIES["diesel"]
DOC = re.sub(r"\s+", " ", Path(S.doc).read_text())


def test_the_doc_agrees_with_the_spec():
    assert "`Y` in (5, 10, 15)" in DOC and S.years == (5, 10, 15)
    assert "`a` in (0.5, 1, 2)" in DOC and S.pseudo == (0.5, 1.0, 2.0)
    assert "Burn-in 1983 to 1999" in DOC and S.burn_in == range(1983, 2000)
    assert "training 2000 to 2014" in DOC and S.train == range(2000, 2015)
    assert "2015 to 2025" in DOC and S.test == range(2015, 2026)
    assert "2000 resamples" in DOC and S.bootstrap == 2000 and "seed 20270101" in DOC and S.seed == 20270101
    assert "at least 30 scored" in DOC and S.fewest_live == 30
    assert WS.DIESEL_URL in DOC and "WDISTUS1" in DOC and "115,001" in DOC and "+1,661" in DOC
    assert "2,308 weeks" in DOC and "among the years 1983 and later" in DOC and S.first_evidence_year == 1983
    assert "never covers" in DOC.lower() and "not a price" in DOC and "Energy Information Administration" in S.credit
    assert "p = (u + a) / (n + 2a)" in DOC.replace("`", "")


def test_the_real_file_matches_what_eia_printed():
    import json
    p = Path(S.data)
    if p.exists():
        weeks = json.loads(p.read_text())["weeks"]
        assert S.check(weeks).startswith("2026-12-18: 115001")


def test_the_first_diesel_forecast_and_its_words():
    from datetime import date
    import json
    fig = W.weeks_of(json.loads(Path(S.data).read_text())["weeks"])
    f = W.forecast(S, fig, [], date(2026, 12, 28))[0]
    assert f["id"] == "diesel-2027-01-08" and f["params"] == {"years": 15, "pseudo": 2.0}
    t = W.Post(S, "forecast", f, 0).texts()["telegram"]
    assert t.startswith("FORECAST \u00b7 US distillate stocks \u00b7 week ending Fri 8 Jan")
    assert "Will US distillate fuel oil stocks (diesel and heating oil; barrels, not a price) be higher" in t


def test_the_real_backtest_is_the_one_in_the_doc():
    import json
    r = json.loads(Path(S.backtest_file).read_text())
    assert r["best"] == [15, 2.0] and r["n_train"] == 782 and r["n_test"] == 574 and r["passes"] is True
    assert (round(r["brier_model"], 4), round(r["brier_b"], 4), round(r["brier_half"], 4)) == (0.2108, 0.2520, 0.25)
    assert (round(r["gap_vs_b"], 4), round(r["ci"][0], 4), round(r["ci"][1], 4)) == (-0.0412, -0.0558, -0.0269)
    assert round(r["hit"], 2) == 0.67 and round(r["base_rate_train"], 3) == 0.519
    for text in ("`Y` = 15, `a` = 2", "0.2108", "0.2520", "-0.0412", "-0.0558 to -0.0269", "67%", "gate is passed"):
        assert text in DOC
    assert W.is_live(S)
