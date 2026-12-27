import copy
import datetime as dt

from analysis.directory import nfl_post as NP, nfl_live as L, nfl_plan as P, posts


def _f(i=1, p=0.74, market=0.741, home="CIN", away="BAL", day="2026-12-31"):
    return {"id": "nfl-{}-{}-{}-{}".format(day, away.lower(), home.lower(), i), "date": day, "week": 17,
            "home": home, "away": away, "p_home": p, "market": market, "made_at": "2026-12-27T10:00:00Z",
            "result": None}


def _done(f, ft, outcome, market=0.1):
    g = copy.deepcopy(f)
    g["result"] = {"ft": ft, "outcome": outcome, "brier": 0.0676, "brier_half": 0.25,
                   "brier_base_b": 0.24, "brier_market": market}
    return g


def test_forecast_text_is_the_approved_words():
    t = NP.forecast_text(_f(), 0, "https://qoirot.com/nfl/x.html")
    assert t.splitlines() == [
        "FORECAST \u00b7 NFL \u00b7 Thu 31 Dec", "Ravens at Bengals",
        "Our chances: Bengals 74% \u00b7 Ravens 26%", "Betting line, for comparison: Bengals 74%",
        "Made before the game, never edited.", "Skill or luck? 0 of 30 scored.",
        "Sources and full analysis: https://qoirot.com/nfl/x.html",
        "A statistical forecast, not betting advice."]
    assert "Betting line" not in NP.forecast_text(_f(market=None), 0, "u")
    assert len(NP.forecast_text(_f(), 0, "u", bluesky=True)) <= posts.BLUESKY_LIMIT


def test_result_text():
    g = _done(_f(), [20, 17], "home")
    assert NP.result_text(g, 1, "D", earlier="F").splitlines() == [
        "RESULT \u00b7 NFL", "Ravens 17-20 Bengals", "We said: Bengals 74%. It happened.",
        "Score for this game: 0.07 (lower is better); betting line: 0.10",
        "Skill or luck? 1 of 30 scored.", "Forecast post: F", "Details: D"]
    assert "It did not happen: the Ravens won." in NP.result_text(_done(_f(), [10, 17], "away"), 1, "D")
    assert "ended in a tie" in NP.result_text(_done(_f(), [10, 10], "tie"), 1, "D")
    assert "We said: Ravens 60%." in NP.result_text(_done(_f(p=0.4), [10, 17], "away"), 1, "D")
    t = NP.result_text(g, 1, "https://qoirot.com/nfl/x.html", earlier="https://mastodon.social/@qarbeq/117857665560749904")
    assert posts.mastodon_length(t) <= posts.MASTODON_LIMIT


def test_pick_alternates_and_picks_the_surest(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "chart_path", lambda f, base=None: tmp_path / (f["id"] + ".png"))
    monkeypatch.setattr(L, "result_path", lambda f, base=None: tmp_path / (f["id"] + "-r.png"))
    a, b = _f(1, 0.6, day="2026-12-30"), _f(2, 0.9, home="KC", away="DEN", day="2026-12-31")
    for f in (a, b):
        (tmp_path / (f["id"] + ".png")).write_bytes(b"x")
    day = dt.date(2026, 12, 28)
    one = NP.pick([a, b], {"runs": {}}, day)
    assert one.kind == "forecast" and one.f is b                      # the surest first
    held = {"runs": {"npost-" + b["id"]: {"telegram": {"id": "1", "url": "https://t.me/x/1",
                                                      "posted_at": "2026-12-28T15:00:00+00:00"}}}}
    assert NP.pick([a, b], held, day) is None                        # one a day
    ra = _done(b, [20, 17], "home")
    (tmp_path / (b["id"] + "-r.png")).write_bytes(b"x")
    nxt = NP.pick([a, ra], held, dt.date(2026, 12, 29))
    assert nxt.kind == "result" and nxt.earlier == {"telegram": "https://t.me/x/1"}
