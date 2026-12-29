import datetime as dt

from analysis.directory import recent, run


def _t(h):
    return dt.datetime(2027, 1, 3, h, 0, tzinfo=dt.timezone.utc)


def test_a_run_of_the_last_hours_counts_and_an_older_one_does_not():
    assert recent.within(["2027-01-03T14:00:00+00:00"], _t(18)) == "2027-01-03T14:00:00+00:00"
    assert recent.within(["2027-01-02T14:00:00+00:00"], _t(18)) is None            # 28 hours ago
    assert recent.within(["2027-01-10T14:00:00+00:00"], _t(18)) is None            # in the future
    assert recent.within([None, ""], _t(18)) is None
    assert recent.within(["2027-01-03T13:00:00Z", "2027-01-03T15:00:00Z"], _t(18)) == "2027-01-03T15:00:00Z"


def test_a_rerun_never_records_a_second_window_of_the_same_source(capsys):
    runs = [{"source": "hyperliquid", "opened_at": "2027-01-03T14:00:05+00:00"},
            {"source": "polymarket", "opened_at": "2026-12-30T14:00:05+00:00"}]
    got = run.not_again(("hyperliquid", "polymarket", "hip3"), runs, _t(15))
    assert got == ("polymarket", "hip3")                 # only the one recorded this morning is skipped
    assert "hyperliquid: already recorded" in capsys.readouterr().out


def test_the_week_of_the_calibration_is_not_counted_twice(monkeypatch, capsys):
    from analysis.directory import calib, calib_run
    now = dt.datetime.now(dt.timezone.utc)
    state = {"window_end": now.isoformat(), "weeks": [{"opened_at": (now - dt.timedelta(hours=2)).isoformat()}]}
    monkeypatch.setattr(calib, "load", lambda: state)
    monkeypatch.setattr(calib, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("counted again")))
    assert calib_run.main([]) == 0
    assert "not counted again" in capsys.readouterr().out
