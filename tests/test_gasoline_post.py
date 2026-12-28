from analysis.directory import gasoline_live as L, gasoline_plan as P, gasoline_post as C, posts, publish_study


def _f(result=None):
    return {"id": "gasoline-2027-01-08", "week_end": "2027-01-08", "made_at": "2026-12-28T06:48:59Z",
            "p_higher": 0.42857, "evidence": [4, 10], "past": [], "params": {"years": 10, "pseudo": 2.0},
            "result": result}


R = {"figure": 424100, "prev_figure": 423300, "outcome": "higher", "scored": True,
     "brier": 0.32653, "brier_half": 0.25, "brier_base_b": 0.21}
URL = "https://qoirot.com/gasoline/gasoline-2027-01-08.html"


def test_the_forecast_words_are_the_approved_ones():
    t = C.Post("forecast", _f(), 0).texts()
    tg = t["telegram"]
    assert tg.startswith("FORECAST \u00b7 US gasoline stocks \u00b7 week ending Fri 8 Jan\n\nWill US total gasoline stocks (barrels, not a price) be higher than the week before?")
    for line in ("Our chance of higher: 43%", "Past frequency: 50% \u00b7 Always 50%: 50%",
                 "Same week, last 10 years: higher in 4 of 10.", "Made before the figure was out, never edited.",
                 "Skill or luck? 0 of 30 scored. The model knows the calendar, not the gasoline market.",
                 "Sources and full analysis: " + URL, "Data: U.S. Energy Information Administration. Not advice."):
        assert line in tg
    assert t["bluesky"] == ("FORECAST \u00b7 US gasoline stocks \u00b7 week ending Fri 8 Jan\nHigher than the week before? "
                            "Our chance: 43% (past frequency 50%, always 50%: 50%). Same week, last 10 years: higher in 4 of 10.\n"
                            "Made before the figure was out. 0 of 30 scored.\nFull analysis")
    assert len(t["bluesky"]) <= posts.BLUESKY_LIMIT and posts.mastodon_length(t["mastodon"]) <= posts.MASTODON_LIMIT
    assert len(tg) < posts.TELEGRAM_LIMIT and URL in t["mastodon"]
    for k in ("telegram", "mastodon", "bluesky"):
        assert not publish_study.sane(t[k], 5000, marker="FORECAST")


def test_the_result_words_are_the_approved_ones():
    p = C.Post("result", _f(R), 1, {"telegram": "https://t.me/QARBEQ/60", "bluesky": "https://bsky.app/x"})
    t = p.texts()
    assert "Stocks went from 423.3 to 424.1 million barrels: higher." in t["telegram"]
    assert "Our chance of higher was 43%. Score for this week: 0.327 (lower is better; always 50%: 0.250)." in t["telegram"]
    assert "Forecast: https://t.me/QARBEQ/60" in t["telegram"] and "not the gasoline market" in t["telegram"]
    assert t["bluesky"].splitlines()[1] == "423.3 to 424.1 million barrels: higher. Our chance was 43%. Score 0.327 (lower is better; 50%: 0.250). 1 of 30 scored."
    assert t["bluesky"].endswith("Full analysis") and ("Forecast post", "https://bsky.app/x") in p.BLUESKY_LINKS
    assert len(t["bluesky"]) <= posts.BLUESKY_LIMIT and posts.mastodon_length(t["mastodon"]) <= posts.MASTODON_LIMIT
    for k in ("telegram", "mastodon", "bluesky"):
        assert not publish_study.sane(t[k], 5000, marker="RESULT")
    assert p.SKIP == ("devto",)


def test_due_posts(monkeypatch, tmp_path):
    monkeypatch.setattr(L, "chart_path", lambda f, base=None: tmp_path / (f["id"] + ".png"))
    monkeypatch.setattr(L, "result_path", lambda f, base=None: tmp_path / (f["id"] + "-r.png"))
    f = _f()
    held = {}
    assert C.due([f], held) == []
    (tmp_path / (f["id"] + ".png")).write_bytes(b"x")
    assert [p.ID for p in C.due([f], held)] == ["gpost-gasoline-2027-01-08"]
    held = {"runs": {"gpost-gasoline-2027-01-08": {p: {"id": 1, "url": "u", "posted_at": "2027-01-02T00:00:00+00:00"} for p in ("telegram", "mastodon", "bluesky")}}}
    assert C.due([f], held) == []
    g = _f(R)
    (tmp_path / (g["id"] + "-r.png")).write_bytes(b"x")
    assert [p.ID for p in C.due([g], held)] == ["gresult-gasoline-2027-01-08"]
    g["result"] = dict(R, scored=False, outcome="equal")
    assert C.due([g], held) == []
