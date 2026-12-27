"""The football posts: fixed words, one a day, forecast then result."""
import datetime as dt
import json
from pathlib import Path

import pytest

from analysis.directory import football_live as L
from analysis.directory import football_plan as P
from analysis.directory import football_post as FP
from analysis.directory import links, posts, publish_study

TODAY = dt.date(2026, 12, 27)


def _f(i, home, away, probs, days=3, result=None):
    d = (TODAY + dt.timedelta(days=days)).isoformat()
    f = {"id": "football-en1-{}-{}-{}".format(d, L.slug(home), L.slug(away)), "league": "en.1",
         "date": d, "home": home, "away": away, "probs": probs, "result": result,
         "made_at": "2026-12-27T09:00:00Z"}
    return f


def _res(outcome="away", ft=(0, 2)):
    return {"ft": list(ft), "outcome": outcome, "brier": 0.32, "brier_third": 0.667,
            "brier_base_b": 0.62}


def _held(*said):
    held = links.empty()
    for pid, at in said:
        links.put(held, pid, "telegram", {"id": "1", "url": "https://t.me/x/1", "media": [],
                                          "text": "x", "posted_at": at, "attempts": 0,
                                          "linked": False, "detail": "posted"})
    return held


def test_the_approved_forecast_words():
    f = _f(0, "Fulham FC", "Arsenal FC", [0.17344, 0.22827, 0.59829], days=3)
    f["date"] = "2026-12-30"
    text = FP.forecast_text(f, 0, "https://qoirot.com/football/x.html")
    assert text == ("FORECAST \u00b7 Premier League \u00b7 Wed 30 Dec\n"
                    "Fulham vs Arsenal\n"
                    "Our chances: Fulham 17% \u00b7 draw 23% \u00b7 Arsenal 60%\n"
                    "Made before the match, never edited.\n"
                    "Skill or luck? 0 of 30 scored.\n"
                    "Sources and full analysis: https://qoirot.com/football/x.html\n"
                    "A statistical forecast, not betting advice.")


def test_the_approved_result_words():
    f = _f(0, "Fulham FC", "Arsenal FC", [0.17, 0.23, 0.60], result=_res())
    text = FP.result_text(f, 4, "https://qoirot.com/football/x.html")
    assert text == ("RESULT \u00b7 Premier League\nFulham 0-2 Arsenal\n"
                    "We said: Arsenal 60%. It happened.\n"
                    "Score for this match: 0.32 (lower is better)\n"
                    "Skill or luck? 4 of 30 scored.\nDetails: https://qoirot.com/football/x.html")
    f["result"] = _res("draw", (1, 1))
    assert "We said: Arsenal 60%. It did not happen: it ended a draw." in FP.result_text(f, 4, "u")
    f["result"] = _res("home", (3, 0))
    assert "ended a home win." in FP.result_text(f, 4, "u")


def test_the_longest_names_still_fit_every_platform():
    f = _f(0, "Wolverhampton Wanderers FC", "Brighton & Hove Albion FC", [0.17, 0.23, 0.60])
    where = FP.page_url(f)
    assert len(FP.forecast_text(f, 30, where, bluesky=True)) <= posts.BLUESKY_LIMIT
    assert posts.mastodon_length(FP.forecast_text(f, 30, where)) <= posts.MASTODON_LIMIT
    f["result"] = _res("draw", (10, 10))
    assert len(FP.result_text(f, 30, where, bluesky=True)) <= posts.BLUESKY_LIMIT
    assert posts.mastodon_length(FP.result_text(f, 30, where)) <= posts.MASTODON_LIMIT


def test_a_post_has_what_say_needs():
    f = _f(0, "Fulham FC", "Arsenal FC", [0.2, 0.2, 0.6])
    one = FP.Post("forecast", f, 0)
    assert one.ID == "fpost-" + f["id"] and one.MARKER == "FORECAST"
    assert "devto" in one.SKIP and one.NO_LINKS and one.POLL == ()
    assert one.article_url() == "https://qoirot.com/football/{}.html".format(f["id"])
    for platform in ("telegram", "mastodon", "bluesky"):
        assert publish_study.sane(one.texts()[platform], 300 if platform == "bluesky" else 500,
                                  marker=one.MARKER) == []
    assert one.BLUESKY_LINKS == (("Full analysis", one.article_url()),)


def test_a_day_says_one_post_forecast_first():
    kept = [_f(0, "A FC", "B FC", [0.3, 0.3, 0.4]), _f(1, "C FC", "D FC", [0.1, 0.2, 0.7])]
    one = FP.pick(kept, links.empty(), TODAY)
    assert one.kind == "forecast" and "c-fc" in one.f["id"]          # the most confident


def test_forecast_then_result_then_forecast(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "result_path", lambda f, base=None: Path(__file__))   # a picture exists
    a = _f(0, "A FC", "B FC", [0.3, 0.3, 0.4], days=2)
    b = _f(1, "C FC", "D FC", [0.1, 0.2, 0.7], days=4)
    held = _held(("fpost-" + a["id"], "2026-12-26T14:00:00+00:00"))
    a["result"] = _res()
    tomorrow = TODAY
    one = FP.pick([a, b], held, tomorrow)
    assert one.kind == "result" and one.f["id"] == a["id"]
    held2 = _held(("fpost-" + a["id"], "2026-12-25T14:00:00+00:00"),
                  ("fresult-" + a["id"], "2026-12-26T14:00:00+00:00"))
    assert FP.pick([a, b], held2, tomorrow).kind == "forecast"


def test_a_kind_with_nothing_yields_and_a_day_with_nothing_is_silent():
    a = _f(0, "A FC", "B FC", [0.3, 0.3, 0.4])
    held = _held(("fpost-x", "2026-12-26T14:00:00+00:00"))       # last was a forecast, no result due
    assert FP.pick([a], held, TODAY).kind == "forecast"
    assert FP.pick([], held, TODAY) is None


def test_never_two_in_one_day():
    a = _f(0, "A FC", "B FC", [0.3, 0.3, 0.4])
    held = _held(("fresult-y", "2026-12-27T09:00:00+00:00"))
    assert FP.pick([a], held, TODAY) is None


def test_the_window_and_the_played_matches():
    far = _f(0, "A FC", "B FC", [0.3, 0.3, 0.4], days=9)
    today_match = _f(1, "C FC", "D FC", [0.3, 0.3, 0.4], days=0)
    played = _f(2, "E FC", "F FC", [0.3, 0.3, 0.4], days=3, result=_res())
    assert FP.pick([far, today_match, played], links.empty(), TODAY) is None


def test_a_result_needs_its_forecast_to_have_been_said():
    a = _f(0, "A FC", "B FC", [0.3, 0.3, 0.4], days=2, result=_res())
    assert FP.pick([a], links.empty(), TODAY) is None


def test_a_dry_run_says_what_it_would_say_and_posts_nothing(tmp_path):
    f = _f(0, "Fulham FC", "Arsenal FC", [0.2, 0.2, 0.6])
    one = FP.Post("forecast", f, 0)
    L.chart_path(f, tmp_path)
    seen = []
    # a dry run needs no picture and sends nothing
    out = publish_study.say(None, live=False, study=one, store=tmp_path / "posts.json",
                            environ={}, out=seen.append)
    assert [r["detail"] for r in out if r["platform"] != "devto"] == ["dry run"] * 3
    assert any("FORECAST" in line for line in seen)


def test_a_result_post_links_to_its_forecast_post_on_each_platform():
    f = _f(0, "Fulham FC", "Arsenal FC", [0.17, 0.23, 0.60], result=_res())
    where = FP.page_url(f)
    tg = FP.result_text(f, 4, where, earlier="https://t.me/QARBEQ/55")
    assert "Forecast post: https://t.me/QARBEQ/55\nDetails: " + where in tg
    bs = FP.result_text(f, 4, where, bluesky=True, earlier="https://bsky.app/x")
    assert bs.endswith("Skill or luck? 4 of 30 scored.\nForecast post\nDetails")
    one = FP.Post("result", f, 4, {"telegram": "https://t.me/QARBEQ/55",
                                   "bluesky": "https://bsky.app/profile/q/post/1"})
    assert ("Forecast post", "https://bsky.app/profile/q/post/1") in one.BLUESKY_LINKS
    assert "Forecast post: https://t.me/QARBEQ/55" in one.texts()["telegram"]
    assert "Forecast post" not in one.texts()["mastodon"]       # none there: nothing invented
    assert len(one.texts()["bluesky"]) <= posts.BLUESKY_LIMIT


def test_pick_gives_the_result_post_the_addresses_of_the_forecast_post(monkeypatch):
    monkeypatch.setattr(L, "result_path", lambda f, base=None: Path(__file__))
    a = _f(0, "A FC", "B FC", [0.3, 0.3, 0.4], days=2, result=_res())
    held = links.empty()
    links.put(held, "fpost-" + a["id"], "telegram", {"id": "7", "url": "https://t.me/QARBEQ/7",
              "media": [], "text": "x", "posted_at": "2026-12-26T14:00:00+00:00", "attempts": 0,
              "linked": False, "detail": "posted"})
    one = FP.pick([a], held, TODAY)
    assert one.kind == "result" and one.earlier == {"telegram": "https://t.me/QARBEQ/7"}


def test_the_longest_result_post_with_its_link_still_fits_bluesky():
    f = _f(0, "Wolverhampton Wanderers FC", "Brighton & Hove Albion FC", [0.17, 0.23, 0.60],
           result=_res("draw", (10, 10)))
    text = FP.result_text(f, 30, FP.page_url(f), bluesky=True, earlier="https://bsky.app/x")
    assert len(text) <= posts.BLUESKY_LIMIT
