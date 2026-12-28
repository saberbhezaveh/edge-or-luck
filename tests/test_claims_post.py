from analysis.directory import claims_post as C, claims_live as L, claims_plan as P, posts, publish_study


def _f(result=None):
    return {"id": "claims-2027-01-02", "week_end": "2027-01-02", "made_at": "2026-12-28T06:48:59Z",
            "p_higher": 0.90625, "evidence": [14, 15], "past": [], "params": {"years": 15, "pseudo": 0.5},
            "result": result}


R = {"figure": 250000, "prev_figure": 230000, "outcome": "higher", "scored": True,
     "brier": 0.00879, "brier_half": 0.25, "brier_base_b": 0.26}
URL = "https://qoirot.com/claims/claims-2027-01-02.html"


def test_the_forecast_words_are_the_approved_ones():
    t = C.Post("forecast", _f(), 0).texts()
    tg = t["telegram"]
    assert tg.startswith("FORECAST \u00b7 US jobless claims \u00b7 week ending Sat 2 Jan\n\nWill initial claims for unemployment insurance (not seasonally adjusted) be higher than the week before?")
    for line in ("Our chance of higher: 91%", "Past frequency: 49% \u00b7 Always 50%: 50%",
                 "Same week, last 15 years: higher in 14 of 15.", "Made before the figure was out, never edited.",
                 "Skill or luck? 0 of 30 scored. The model knows the calendar, not the economy.",
                 "Sources and full analysis: " + URL, "Data: U.S. Department of Labor. Not advice."):
        assert line in tg
    assert t["bluesky"] == ("FORECAST \u00b7 US jobless claims \u00b7 week ending Sat 2 Jan\nHigher than the week before? "
                            "Our chance: 91% (past frequency 49%, always 50%: 50%). Same week, last 15 years: higher in 14 of 15.\n"
                            "Made before the figure was out. 0 of 30 scored.\nFull analysis")
    assert len(t["bluesky"]) <= posts.BLUESKY_LIMIT and posts.mastodon_length(t["mastodon"]) <= posts.MASTODON_LIMIT
    assert len(tg) < posts.TELEGRAM_LIMIT and URL in t["mastodon"]
    for k in ("telegram", "mastodon", "bluesky"):
        assert not publish_study.sane(t[k], 5000, marker="FORECAST")


def test_the_result_words_are_the_approved_ones():
    p = C.Post("result", _f(R), 1, {"telegram": "https://t.me/QARBEQ/60", "bluesky": "https://bsky.app/x"})
    t = p.texts()
    assert "Claims went from 230,000 to 250,000: higher." in t["telegram"]
    assert "Our chance of higher was 91%. Score for this week: 0.009 (lower is better; always 50%: 0.250)." in t["telegram"]
    assert "Forecast: https://t.me/QARBEQ/60" in t["telegram"]
    assert t["bluesky"].splitlines()[1] == "230,000 to 250,000: higher. Our chance was 91%. Score 0.009 (lower is better; 50%: 0.250). 1 of 30 scored."
    assert t["bluesky"].endswith("Full analysis") and ("Forecast post", "https://bsky.app/x") in p.BLUESKY_LINKS
    assert len(t["bluesky"]) <= posts.BLUESKY_LIMIT and posts.mastodon_length(t["mastodon"]) <= posts.MASTODON_LIMIT
    for k in ("telegram", "mastodon", "bluesky"):
        assert not publish_study.sane(t[k], 5000, marker="RESULT")
    assert p.SKIP == ("devto",)


def test_due_posts(monkeypatch, tmp_path):
    from pathlib import Path
    monkeypatch.setattr(L, "chart_path", lambda f, base=None: tmp_path / (f["id"] + ".png"))
    monkeypatch.setattr(L, "result_path", lambda f, base=None: tmp_path / (f["id"] + "-r.png"))
    f = _f()
    held = {}
    assert C.due([f], held) == []                                  # no chart yet
    (tmp_path / (f["id"] + ".png")).write_bytes(b"x")
    assert [p.ID for p in C.due([f], held)] == ["cpost-claims-2027-01-02"]
    held = {"runs": {"cpost-claims-2027-01-02": {p: {"id": 1, "url": "u", "posted_at": "2027-01-02T00:00:00+00:00"} for p in ("telegram", "mastodon", "bluesky")}}}
    assert C.due([f], held) == []
    g = _f(R)
    (tmp_path / (g["id"] + "-r.png")).write_bytes(b"x")
    assert [p.ID for p in C.due([g], held)] == ["cresult-claims-2027-01-02"]
    g["result"] = dict(R, scored=False, outcome="equal")
    assert C.due([g], held) == []                                  # equal figures: no result post
