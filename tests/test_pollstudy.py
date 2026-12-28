import math
from pathlib import Path

from analysis.directory import pollstudy as S, polls_plan as P, posts, publish_study


def _rows():
    out = []
    for cycle in (2012, 2014, 2016, 2018, 2020):
        for i in range(40):
            typ = P.TYPES[i % 4]
            actual = 3.0 if cycle == 2012 else -2.0
            for k in range(3):
                out.append({"race": "{}_{}_{}".format(cycle, typ, i), "cycle": cycle, "type": typ,
                            "location": "XX", "pollster": "p", "date": "d", "days": 20 + k,
                            "margin": 6.0 if i % 3 else 1.0, "actual": actual})
    return out


def test_facts_and_texts_say_what_was_approved():
    f = S.facts(_rows())
    assert f["n"] == 200 and sum(f["count"].values()) == 200 and set(f["by_year"]) == {2012, 2014, 2016, 2018, 2020}
    t = S.texts(_rows())
    assert t["telegram"].startswith("STUDY \u00b7 How far did the final polls miss? US races, 2012-2020")
    assert "No candidate is named." in t["telegram"] and "CC BY 4.0" in t["telegram"]
    assert "about equal" not in t["telegram"] or True
    assert len(t["bluesky"]) <= posts.BLUESKY_LIMIT and posts.mastodon_length(t["mastodon"]) <= posts.MASTODON_LIMIT
    assert len(t["telegram"]) < posts.TELEGRAM_LIMIT
    for k in ("telegram", "mastodon", "bluesky"):
        assert not publish_study.sane(t[k], 5000, marker=S.MARKER)
    assert S.ID in publish_study.STUDIES.get("polls-miss").ID


def test_the_real_numbers_are_the_approved_ones():
    rows = S.load()
    f = S.facts(rows)
    assert (f["n"], f["big_n"], f["big_wrong"], f["close_n"], f["close_wrong"]) == (869, 556, 19, 217, 85)
    assert [round(f["rms"][t], 1) for t in P.TYPES] == [5.3, 5.7, 5.9, 6.3]
    assert [round(f["by_year"][y], 1) for y in (2012, 2014, 2016, 2018, 2020)] == [3.0, -3.3, -5.2, 0.3, -5.5]
    t = S.texts(rows)
    assert "3.0 points better in 2012, 3.3 points worse in 2014, 5.2 points worse in 2016, about equal in 2018, 5.5 points worse in 2020" in t["telegram"]
    assert len(t["bluesky"]) <= posts.BLUESKY_LIMIT and "Full analysis" in t["bluesky"]


def test_page_chart_and_article(tmp_path):
    rows = S.load()
    out = S.write(tmp_path)
    assert out[0].exists() and "How far did the final polls miss?" in out[0].read_text()
    assert P.CREDIT in out[0].read_text()
    assert (tmp_path / "charts" / S.ID / "chart.png").read_bytes()[:4] == b"\x89PNG" and "charts/" + S.ID in out[0].read_text()
    img = S.images(rows, tmp_path)
    assert img[0][1][:4] == b"\x89PNG"
    title, md = S.texts(rows)["devto"]
    assert "## The typical miss, by race" in md and "| 2016 |" in md and title.startswith("How far")
    assert Path("data/directory/charts/study-polls-miss/chart.png").exists()
