"""The engine must say what the three hand-written series say: the gasoline Spec is held against gasoline_*."""
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from analysis.directory import gasoline as GM, gasoline_live as GL, gasoline_post as GP, gasoline_plan as GPL
from analysis.directory import links, weekly as W, weekly_series as WS
from tests.test_gasoline import _fig

GAS = W.Spec(
    key="gasoline", name="Gasoline stocks", noun="US total gasoline stocks", short_noun="US gasoline stocks",
    calendar="the driving season, refinery maintenance, the switch of fuel blends", market="the gasoline market",
    hub_text="", fetch=lambda: [], check=lambda w: "", weekday=4, unit_long="million barrels", unit_short="M bbl",
    scale=1000.0, credit=GPL.CREDIT, seed=GPL.SEED)

REAL = Path("data/econ/gasoline.json")


def _rows():
    return [[d.isoformat(), v] for d, v in _fig().items()]


def test_the_engine_files_are_named_from_the_key():
    assert GAS.doc == GPL.DOC and GAS.data == GPL.DATA and GAS.backtest_file == GPL.BACKTEST and GAS.store == GPL.STORE
    assert GAS.page_dir == GPL.PAGE_DIR and GAS.index == GPL.INDEX


def test_the_model_is_the_same_as_the_hand_written_one():
    assert W.backtest(GAS, _rows()) == GM.backtest(_rows())


@pytest.mark.skipif(not REAL.exists(), reason="the real gasoline file is not here")
def test_the_real_gasoline_backtest_is_reproduced():
    rows = json.loads(REAL.read_text())["weeks"]
    assert W.backtest(GAS, rows) == json.loads(Path(GPL.BACKTEST).read_text())


def test_forecast_and_score_are_the_same():
    fig = dict(_fig(1990, 2026))
    today = date(2026, 12, 28)
    now = datetime(2027, 1, 4, 14, 0, tzinfo=timezone.utc)
    a = W.forecast(GAS, fig, [], today, now)
    b = GL.forecast(fig, [], today, now)
    assert a[0]["p_higher"] == b[0]["p_higher"] and a[0]["id"] == b[0]["id"] and a[0]["past"] == b[0]["past"]
    assert W.next_target(GAS, date(2026, 12, 28)) == date(2027, 1, 8)
    assert W.next_target(GAS, date(2027, 1, 4)) == date(2027, 1, 15)
    f1, f2 = dict(a[0]), dict(b[0])
    fig2 = dict(fig)
    fig2[date(2027, 1, 8)] = fig2[date(2027, 1, 1)] + 5 if date(2027, 1, 1) in fig2 else 2000
    fig2[date(2027, 1, 1)] = fig2.get(date(2027, 1, 1), 1900)
    W.score(GAS, fig2, [f1])
    GL.score(fig2, [f2])
    assert f1["result"] == f2["result"]


def test_the_words_are_the_same_as_the_hand_written_ones():
    f = {"id": "gasoline-2027-01-08", "week_end": "2027-01-08", "made_at": "2027-01-04T14:00:00Z", "p_higher": 0.89474,
         "evidence": [15, 15], "past": [], "params": {"years": 15, "pseudo": 2.0}, "result": None}
    where = GP.page_url(f)
    for flavour in ("telegram", "mastodon", "bluesky"):
        assert W.forecast_text(GAS, f, 3, where, flavour) == GP.forecast_text(f, 3, where, flavour)
    f["result"] = {"figure": 227221, "prev_figure": 226344, "outcome": "higher", "scored": True,
                   "brier": 0.011, "brier_half": 0.25, "brier_base_b": 0.25}
    for flavour in ("telegram", "mastodon", "bluesky"):
        assert W.result_text(GAS, f, 3, where, flavour, "https://x/1") == GP.result_text(f, 3, where, flavour, "https://x/1")
    assert W.limit_text(GAS).endswith("about 70 of 100 weeks.") or "about" in W.limit_text(GAS)


def test_the_post_flow_is_the_same():
    f = {"id": "gasoline-2027-01-08", "week_end": "2027-01-08", "made_at": "2027-01-04T14:00:00Z", "p_higher": 0.9,
         "evidence": [15, 15], "past": [], "params": {"years": 15, "pseudo": 2.0}, "result": None}
    P = W.Post(GAS, "forecast", f, 0)
    assert P.ID == "gasoline-post-gasoline-2027-01-08" and P.MARKER == "FORECAST" and P.SKIP == ("devto",)
    assert P.article_url() == GP.page_url(f)
    assert W.due(GAS, [], {"runs": {}}) == []


def test_the_registry_and_the_command_line():
    assert "diesel" in WS.SERIES and WS.SERIES["diesel"].key == "diesel"
    assert W.main(["nope", "live"]) == 2 and W.main(["diesel", "x"]) == 2


def test_the_eia_check_refuses_a_wrong_file():
    check = WS.eia_check("2026-12-18", 227200, 100, "2026-12-11", 877, 2, "thousand barrels")
    assert "change +877" in check([["2026-12-11", 226344], ["2026-12-18", 227221]])
    with pytest.raises(WS.Refused):
        check([["2026-12-11", 226344], ["2026-12-18", 3655]])
    with pytest.raises(WS.Refused):
        check([["2026-12-18", 227221]])


def test_a_series_without_a_passed_backtest_forecasts_nothing(tmp_path, capsys):
    import dataclasses
    S = dataclasses.replace(GAS, key="nothing-yet")
    assert not W.is_live(S) and W.run_live(S) == 0 and W.run_post(S) == 0
    assert W.write(S, tmp_path) == []


def test_the_first_forecast_is_said_the_day_it_is_made_and_the_rest_wait_for_saturday(tmp_path, monkeypatch):
    import dataclasses
    from analysis.directory import links as LK, post as PO, publish_study as PS
    S = dataclasses.replace(GAS, key="firstday")
    f = {"id": "firstday-2027-01-08", "week_end": "2027-01-08", "made_at": "2027-01-04T14:00:00Z",
         "p_higher": 0.9, "evidence": [15, 15], "past": [], "params": {"years": 15, "pseudo": 2.0}, "result": None}
    monkeypatch.setattr(W, "is_live", lambda S_: True)
    monkeypatch.setattr(W, "load", lambda S_, path=None: [f])
    monkeypatch.setattr(W, "chart_path", lambda S_, f_, base=None: Path("pyproject.toml") if Path("pyproject.toml").exists() else Path("README.md"))
    said = []
    monkeypatch.setattr(PS, "say", lambda result, live, study: said.append(study.ID))
    monkeypatch.setattr(PO, "is_live", lambda: True)
    held = {"runs": {}}
    monkeypatch.setattr(LK, "load", lambda: held)
    monday, saturday = date(2026, 12, 28), date(2027, 1, 2)
    assert W.first_post_is_due(S, held)
    assert W.run_post(S, monday) == 0 and said == ["firstday-post-firstday-2027-01-08"]
    held["runs"] = {"firstday-post-firstday-2027-01-08": {p_: {"id": 1, "url": "u"} for p_ in ("telegram", "mastodon", "bluesky")}}
    said.clear()
    assert not W.first_post_is_due(S, held)
    assert W.run_post(S, monday) == 0 and said == []                  # not the first any more: waits
    f2 = dict(f, id="firstday-2027-01-15", week_end="2027-01-15")
    monkeypatch.setattr(W, "load", lambda S_, path=None: [f, f2])
    assert W.run_post(S, saturday) == 0 and said == ["firstday-post-firstday-2027-01-15"]


def test_a_platform_that_failed_is_tried_again_even_when_another_one_posted():
    import dataclasses
    from analysis.directory import claims_post as CP, oil_post as OP
    S = dataclasses.replace(GAS, key="retry")
    f = {"id": "retry-2027-01-08", "week_end": "2027-01-08", "made_at": "2027-01-04T14:00:00Z", "p_higher": 0.9,
         "evidence": [15, 15], "past": [], "params": {"years": 15, "pseudo": 2.0}, "result": None}
    pid = S.prefix["forecast"] + f["id"]
    ok = {"id": "1", "url": "u"}
    held = {"runs": {pid: {"bluesky": ok, "mastodon": ok, "telegram": {"attempts": 1, "detail": "status 0 URLError"}}}}
    assert W.unfinished(held, pid)
    again = W.retries([f], held, S.prefix, set(), lambda kind, f_, earlier: (kind, f_["id"]))
    assert again == [("forecast", "retry-2027-01-08")]
    held["runs"][pid]["telegram"] = {"attempts": 3, "detail": "x"}               # gave up after three tries
    assert not W.unfinished(held, pid)
    held["runs"][pid]["telegram"] = ok
    assert not W.unfinished(held, pid)
    assert not W.unfinished({"runs": {}}, pid)                                    # nothing said yet: not a retry
    for mod in (CP, OP, GP):
        assert "retries" in Path(mod.__file__).read_text()


def test_off_saturday_only_a_failed_platform_is_tried_again(monkeypatch):
    import dataclasses
    from analysis.directory import links as LK, post as PO, publish_study as PS
    S = dataclasses.replace(GAS, key="again")
    f = {"id": "again-2027-01-08", "week_end": "2027-01-08", "made_at": "2027-01-04T14:00:00Z", "p_higher": 0.9,
         "evidence": [15, 15], "past": [], "params": {"years": 15, "pseudo": 2.0}, "result": None}
    f2 = dict(f, id="again-2027-01-15", week_end="2027-01-15")
    ok = {"id": "1", "url": "u"}
    held = {"runs": {"again-post-again-2027-01-08": {"bluesky": ok, "mastodon": ok,
                                                      "telegram": {"attempts": 1, "detail": "URLError"}}}}
    monkeypatch.setattr(W, "is_live", lambda S_: True)
    monkeypatch.setattr(W, "load", lambda S_, path=None: [f, f2])
    monkeypatch.setattr(W, "chart_path", lambda S_, f_, base=None: Path("README.md"))
    said = []
    monkeypatch.setattr(PS, "say", lambda result, live, study: said.append(study.ID))
    monkeypatch.setattr(PO, "is_live", lambda: True)
    monkeypatch.setattr(LK, "load", lambda: held)
    assert W.run_post(S, date(2026, 12, 29)) == 0                        # a Tuesday
    assert said == ["again-post-again-2027-01-08"]                       # only the retry; the newer forecast waits


def test_new_posts_name_the_posts_on_the_other_platforms_and_old_ones_are_left_alone(monkeypatch):
    import dataclasses
    from analysis.directory import links as LK
    S = dataclasses.replace(GAS, key="linky")
    f = {"id": "linky-2027-01-08", "week_end": "2027-01-08", "made_at": "x", "p_higher": 0.9,
         "evidence": [15, 15], "past": [], "params": {"years": 15, "pseudo": 2.0}, "result": None}
    old = {"runs": {"linky-post-linky-2027-01-08": {"telegram": {"id": 1, "posted_at": "2026-12-28T17:03:10+00:00"}}}}
    new = {"runs": {"linky-post-linky-2027-01-08": {"telegram": {"id": 1, "posted_at": "2026-12-29T09:00:00+00:00"}}}}
    assert W.links_enabled({"runs": {}}, "linky-post-linky-2027-01-08")
    assert not W.links_enabled(old, "linky-post-linky-2027-01-08")
    assert W.links_enabled(new, "linky-post-linky-2027-01-08")
    monkeypatch.setattr(LK, "load", lambda: old)
    assert W.Post(S, "forecast", f, 0).NO_LINKS is True
    monkeypatch.setattr(LK, "load", lambda: {"runs": {}})
    p = W.Post(S, "forecast", f, 0)
    assert p.NO_LINKS is False and p.LINK_POSTS is True and p.SKIP == ("devto",)


def test_say_links_the_posts_of_a_study_that_skips_devto(monkeypatch, tmp_path):
    from analysis.directory import publish, publish_study as PS

    called = []
    monkeypatch.setattr(publish, "_settled", lambda held, run_id, environ: True)
    monkeypatch.setattr(publish, "_link", lambda *a, **k: called.append(1) or [])

    class Study:
        ID = "x-1"
        MARKER = "FORECAST"
        SKIP = ("devto",)
        LINK_POSTS = True
        NO_LINKS = False
        BLUESKY_LINKS = ()

        def texts(self, result=None):
            return {"telegram": "FORECAST a", "mastodon": "FORECAST a", "bluesky": "FORECAST a",
                    "devto": ("t", "m")}

        def article_url(self):
            return "https://qoirot.com/x.html"

    PS.say(None, live=True, study=Study(), environ={}, send=lambda *a, **k: (_ for _ in ()).throw(OSError()),
           out=lambda *a: None, store=tmp_path / "p.json", up=lambda url: True)
    assert called == [1]
    called.clear()
    Study.NO_LINKS = True
    PS.say(None, live=True, study=Study(), environ={}, send=lambda *a, **k: (_ for _ in ()).throw(OSError()),
           out=lambda *a: None, store=tmp_path / "p2.json", up=lambda url: True)
    assert called == []
