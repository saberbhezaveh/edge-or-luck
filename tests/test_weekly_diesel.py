from analysis.directory import weekly as W, weekly_series as WS

S = WS.SERIES["diesel"]


def test_diesel_is_the_eia_distillate_file_and_not_live_until_its_backtest_passes(capsys):
    assert S.key == "diesel" and S.fetch is not None and WS.DIESEL_URL.endswith("WDISTUS1w.xls")
    assert S.weekday == 4 and S.credit == "Data: U.S. Energy Information Administration."
    if not W.is_live(S):
        assert W.run_live(S) == 0 and "nothing is forecast" in capsys.readouterr().out
        assert W.run_post(S) == 0
