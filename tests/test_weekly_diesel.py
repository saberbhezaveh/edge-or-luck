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


def test_diesel_is_not_live_until_its_backtest_passes(capsys):
    if not W.is_live(S):
        assert W.run_live(S) == 0 and "nothing is forecast" in capsys.readouterr().out
        assert W.run_post(S) == 0
