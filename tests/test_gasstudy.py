import copy
from pathlib import Path

import pytest

from analysis.directory import gasstudy as S, posts, publish_study


def test_texts_say_the_result():
    t = S.texts(S.load())
    tg = t["telegram"]
    assert tg.startswith("STUDY \u00b7 Can a simple model tell if US gas storage will beat its usual change?")
    assert "For 259 weeks (2021-2025)" in tg and "Data: U.S. Energy Information Administration." in tg
    assert "Model 0.2535, plain past share of weeks above usual 0.2498, always 50% 0.2500." in tg
    assert "(+0.0037)" in tg and "(-0.0067 to +0.0137)" in tg and "53% of weeks" in tg
    assert "By our rule, it is not forecast live." in tg
    assert len(tg) < posts.TELEGRAM_LIMIT and len(t["bluesky"]) <= posts.BLUESKY_LIMIT
    assert posts.mastodon_length(t["mastodon"]) <= posts.MASTODON_LIMIT
    for k in ("telegram", "mastodon", "bluesky"):
        assert not publish_study.sane(t[k], 5000, marker=S.MARKER)
    assert publish_study.STUDIES["gas-storage"] is S


def test_a_result_that_does_not_fit_stops_everything():
    r = copy.deepcopy(S.load())
    r["ci"] = [-0.2, -0.05]
    with pytest.raises(S.Inconsistent):
        S.facts(r)


def test_page_chart_and_article(tmp_path):
    r = S.load()
    text = S.write(tmp_path)[0].read_text()
    assert "Can a simple model tell" in text and "Too few" in text and "charts/study-gas-storage/chart.png" in text
    assert (tmp_path / "charts" / S.ID / "chart.png").read_bytes()[:4] == b"\x89PNG" and "charts/" + S.ID in text
    assert S.images(r, tmp_path)[0][1][:4] == b"\x89PNG"
    title, md = S.texts(r)["devto"]
    assert "## Were the chances right?" in md and "| Model |" in md


def test_the_hub_lists_it():
    from analysis.directory import forecasts_hub
    assert "studies/gas-storage.html" in forecasts_hub.page([])
