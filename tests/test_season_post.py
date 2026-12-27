import copy
import datetime as dt

from analysis.directory import season_post as SP, season_live as SL, season_plan as P, posts, links


def _f(question="first", n=8):
    teams = ["Team {}".format(chr(65 + i)) for i in range(n)]
    probs = {t: (0.6 if i == 0 else 0.3 if i == 1 else 0.1 / (n - 2)) for i, t in enumerate(teams)}
    return {"id": "season-en1-2026-27-{}-2027-01-02".format(question), "league": "en.1",
            "season": "2026-27", "question": question, "date": "2027-01-02", "teams": teams,
            "probs": probs, "baseline_b": {t: 1 / n for t in teams}, "played": 45, "left": 335,
            "params": {"half_life": 365, "k": 3, "simulations": 20000}, "result": None}


def _done(f, winners):
    g = copy.deepcopy(f)
    g["result"] = {"final_order": winners + [t for t in f["teams"] if t not in winners],
                   "outcome": {t: 1 if t in winners else 0 for t in f["teams"]},
                   "brier": 0.01, "brier_base_b": 0.02, "brier_uniform": 0.05}
    return g


def test_forecast_texts_fit_and_say_what_was_approved():
    f = _f()
    tg = SP.forecast_text(f, 0, "https://qoirot.com/season/x.html", "telegram")
    assert tg.startswith("SEASON FORECAST \u00b7 Premier League 2026-27")
    assert "Question: which team will finish first?" in tg and "20,000 times" in tg
    assert "Baseline." in tg and "never edited" in tg and "not betting advice" in tg
    assert len(tg) < posts.TELEGRAM_LIMIT
    assert posts.mastodon_length(SP.forecast_text(f, 0, "https://qoirot.com/season/x.html", "mastodon")) <= posts.MASTODON_LIMIT
    assert len(SP.forecast_text(f, 0, "u", "bluesky")) <= posts.BLUESKY_LIMIT


def test_long_names_still_fit_bluesky():
    f = _f()
    f["teams"] = ["Brighton and Hove Albion Football Club {}".format(i) for i in range(8)]
    f["probs"] = {t: 0.3 for t in f["teams"]}
    f["baseline_b"] = dict(f["probs"])
    assert len(SP.forecast_text(f, 0, "u", "bluesky")) <= posts.BLUESKY_LIMIT


def test_result_text_for_each_question():
    for q, winners in (("first", ["Team B"]), ("top4", ["Team A", "Team B", "Team C", "Team D"]),
                       ("bottom3", ["Team F", "Team G", "Team H"])):
        g = _done(_f(q), winners)
        for plat in ("telegram", "mastodon", "bluesky"):
            t = SP.result_text(g, 1, "https://qoirot.com/season/x.html", plat, "https://x/y")
            assert t.startswith("SEASON RESULT") and "Outcome:" in t
        assert len(SP.result_text(g, 1, "u", "bluesky", "v")) <= posts.BLUESKY_LIMIT
        assert posts.mastodon_length(SP.result_text(g, 1, "https://qoirot.com/season/x.html", "mastodon",
                                                    "https://mastodon.social/@qarbeq/117857665560749904")) <= posts.MASTODON_LIMIT
    assert "We said 30% for Team B" in SP.result_text(_done(_f(), ["Team B"]), 1, "u", "telegram")
    assert "The least expected" in SP.result_text(_done(_f("bottom3"), ["Team F", "Team G", "Team H"]), 1, "u", "telegram")


def test_pick(tmp_path, monkeypatch):
    f = _f()
    monkeypatch.setattr(SL, "chart_path", lambda x, base=None: tmp_path / (x["id"] + ".png"))
    monkeypatch.setattr(SL, "result_path", lambda x, base=None: tmp_path / (x["id"] + "-r.png"))
    day = dt.date(2027, 1, 2)
    assert SP.pick([f], {"runs": {}}, day) == []                      # no picture yet
    (tmp_path / (f["id"] + ".png")).write_bytes(b"x")
    one = SP.pick([f], {"runs": {}}, day)
    assert [p.ID for p in one] == ["spost-" + f["id"]]
    assert SP.pick([f], {"runs": {}}, dt.date(2027, 1, 3)) == []      # only the day it was made
    held = {"runs": {"spost-" + f["id"]: {"telegram": {"id": "1", "url": "https://t.me/x/1"}}}}
    assert SP.pick([f], held, day) == []                              # not twice
    g = _done(f, ["Team A"])
    assert SP.pick([g], held, day) == []                              # no result picture yet
    (tmp_path / (f["id"] + "-r.png")).write_bytes(b"x")
    r = SP.pick([g], held, dt.date(2027, 6, 1))
    assert [p.ID for p in r] == ["sresult-" + f["id"]] and r[0].earlier["telegram"] == "https://t.me/x/1"
