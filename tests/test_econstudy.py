import copy
from pathlib import Path

import pytest

from analysis.directory import econstudy as S, posts, publish_study


def test_texts_say_what_was_approved():
    r = S.load()
    t = S.texts(r)
    tg = t["telegram"]
    assert tg.startswith("STUDY \u00b7 Can a simple model forecast the direction of US inflation and unemployment?")
    assert "For 117 months (2016-2025)" in tg and "Data: U.S. Bureau of Labor Statistics." in tg
    assert ("Consumer prices: model 0.582, plain past frequencies 0.620, one third each 0.667. The gap to the "
            "frequencies (-0.038) is smaller than its 95% range (-0.110 to +0.038): not distinguishable from luck."
            ) in tg
    assert "Unemployment: model 0.699, frequencies 0.647, so worse (gap +0.052, range +0.015 to +0.091)." in tg
    assert "55% of price months and 31% of unemployment months." in tg
    assert "By our rule, neither is forecast live." in tg
    assert len(tg) < posts.TELEGRAM_LIMIT and len(t["bluesky"]) <= posts.BLUESKY_LIMIT
    assert posts.mastodon_length(t["mastodon"]) <= posts.MASTODON_LIMIT
    for k in ("telegram", "mastodon", "bluesky"):
        assert not publish_study.sane(t[k], 5000, marker=S.MARKER)
    assert publish_study.STUDIES["econ-direction"] is S


def test_a_result_that_does_not_fit_the_words_stops_everything():
    r = copy.deepcopy(S.load())
    r["cpi"]["ci"] = [-0.2, -0.05]
    with pytest.raises(S.Inconsistent):
        S.facts(r)


def test_page_chart_and_article(tmp_path):
    r = S.load()
    out = S.write(tmp_path)
    text = out[0].read_text()
    assert out[0].exists() and "Can a simple model forecast" in text and "Too few" in text
    assert (tmp_path / "charts" / S.ID / "chart.png").read_bytes()[:4] == b"\x89PNG" and "charts/" + S.ID in text
    assert S.images(r, tmp_path)[0][1][:4] == b"\x89PNG"
    title, md = S.texts(r)["devto"]
    assert "## Were the chances right?" in md and "| Consumer prices |" in md
    assert Path("docs/preregistration-econ.md").read_text().count("Amendment 3") >= 1
