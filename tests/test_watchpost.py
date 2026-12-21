"""The watch list's own post: said under the run's post, counts only, one
picture, and on Dev.to one article edited in place."""
import datetime as dt
import json
import re
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from analysis.directory import (charts, entries, links, post, posts,
                                publish_watch, traders, watchpost)
from tests.test_directory_publish import ALL, Service

pytest.importorskip("matplotlib")
WHEN = dt.datetime(2026, 12, 23, 14, 0, tzinfo=dt.timezone.utc)
ROOT = Path(__file__).resolve().parents[1]


def _list(n_traders=1, scored=0, venue=traders.HYPERLIQUID):
    key = Fernet.generate_key()
    held = []
    traders.add(held, ["0x{:040x}".format(i + 1) for i in range(n_traders)],
                venue.source + "-20261220T0000", WHEN, key)
    for one in held[:scored]:
        one["tests"] = [{"at": "2026-12-30", "passed": True, "trades": 55,
                         "days": 7}]
    return held


def _entry(source="hyperliquid", day="2026-12-23", joined=1):
    return {"id": "{}-{}T1400".format(source, day.replace("-", "")),
            "source": source, "status": entries.PUBLISHED,
            "opened_at": day + "T14:00:00+00:00", "watch_joined": joined}


def _edition(source="hyperliquid", tmp=None, held=None, day="2026-12-23"):
    venue = traders.venue_of(source)
    return watchpost.Edition(_entry(source, day), held or _list(), venue, tmp)


def test_the_texts_fit_say_the_counts_and_name_no_one():
    for source in ("hyperliquid", "polymarket", "hip3"):
        edition = _edition(source)
        said = edition.texts()
        assert len(said["bluesky"]) <= posts.BLUESKY_LIMIT
        assert posts.mastodon_length(said["mastodon"]) <= posts.MASTODON_LIMIT
        assert len(said["telegram"]) <= posts.TELEGRAM_LIMIT
        assert len(said["devto"][1]) <= posts.DEVTO_LIMIT
        for name in ("bluesky", "mastodon", "telegram"):
            text = said[name]
            assert "Followed" in text and "Tests taken" in text
            assert "watch list" in text.lower()
            assert not entries.ADDRESS.search(text)
            # a short post names no Trader (the telegram one says how they are
            # numbered, as an example, and that is all)
            assert not re.search(r"\b(Trader|Bettor) [1-9]\d*\b",
                                 said[name]) or name == "telegram"
        assert posts.traders_url(edition.venue.stem) in said["mastodon"]
        assert posts.traders_url(edition.venue.stem) in said["telegram"]


def test_the_picture_is_the_explainer_until_three_have_a_score(tmp_path):
    few = _edition(tmp=tmp_path, held=_list(5, scored=2))
    many = _edition(tmp=tmp_path / "m", held=_list(5, scored=3))
    assert "Diagram of how the watch list works" in watchpost.alt(
        few.facts, few.venue)
    assert "Bar chart of the watch list" in watchpost.alt(many.facts, many.venue)
    for edition in (few, many):
        [(name, data, alt)] = edition.images()
        assert data.startswith(b"\x89PNG") and alt
        charts.check_image(watchpost.chart_path(edition.entry["id"], edition.base))
    stamp = watchpost.chart_path(few.entry["id"], tmp_path).stat().st_mtime_ns
    few.images()
    assert watchpost.chart_path(few.entry["id"], tmp_path).stat().st_mtime_ns \
        == stamp                                       # never redrawn


def test_only_published_runs_of_a_source_with_a_list_from_the_first_day_say_it():
    runs = [_entry(day="2026-12-20"),                                  # before
            _entry(day="2026-12-23"),                                  # due
            dict(_entry("polymarket"), status=entries.HELD),           # held
            {k: v for k, v in _entry("hip3").items() if k != "watch_joined"},
            _entry("calibration", joined=0)]                           # no list
    assert [e["id"] for e in watchpost.due(runs)] == [runs[1]["id"]]
    # the run that gave the list its first Trader is the first that says it
    assert watchpost.due([_entry(day="2026-12-21")])


def test_it_goes_under_the_runs_own_post_in_the_same_thread(tmp_path):
    held = {}
    for platform, ident in (("telegram", "42"), ("mastodon", "s9"),
                            ("bluesky", "at://did:test:1/app.bsky.feed.post/3k1|cidA")):
        links.put(held, "hyperliquid-20261223T1400", platform,
                  {"id": ident, "url": "https://example.test/x"})
    store = tmp_path / "posts.json"
    links.save(held, store)
    service = Service()
    edition = _edition(tmp=tmp_path / "c")
    got = publish_watch.say(edition, live=True, environ=ALL, send=service,
                            store=store, out=lambda *a: None,
                            sleep=lambda s: None, now=lambda: WHEN)
    assert [g["ok"] for g in got] == [True] * 4
    sent = {}
    for method, url, data, headers in service.calls:
        if "sendMessage" in url:
            sent["telegram"] = json.loads(data)
        elif url.endswith("/api/v1/statuses"):
            sent["mastodon"] = json.loads(data)
        elif url.endswith("createRecord"):
            sent["bluesky"] = json.loads(data)["record"]
    assert sent["telegram"]["reply_to_message_id"] == 42
    assert sent["mastodon"]["in_reply_to_id"] == "s9"
    assert sent["bluesky"]["reply"]["parent"] == {
        "uri": "at://did:test:1/app.bsky.feed.post/3k1", "cid": "cidA"}
    assert sent["bluesky"]["embed"]["images"]            # the picture is there
    assert {f["features"][0]["uri"] for f in sent["bluesky"]["facets"]} == {
        posts.traders_url("traders"), watchpost._prereg()}
    again = publish_watch.say(edition, live=True, environ=ALL, send=service,
                              store=store, out=lambda *a: None,
                              sleep=lambda s: None, now=lambda: WHEN)
    assert {g["detail"] for g in again} == {"already said"}      # never twice
    links.check(links.load(store))


def test_nothing_goes_if_the_runs_own_post_is_not_said_yet(tmp_path):
    service = Service()
    got = publish_watch.say(_edition(tmp=tmp_path / "c"), live=True, environ=ALL,
                            send=service, store=tmp_path / "posts.json",
                            out=lambda *a: None, sleep=lambda s: None,
                            now=lambda: WHEN)
    threaded = [g for g in got if g["platform"] != "devto"]
    assert all("not said yet" in g["detail"] for g in threaded)
    assert [c for c in service.calls if "dev.to" not in c[1]
            and "createSession" not in c[1]] == []


def test_devto_is_one_article_edited_in_place_after_the_first(tmp_path):
    store = tmp_path / "posts.json"
    service = Service()
    first = _edition(tmp=tmp_path / "c1", day="2026-12-23")
    second = watchpost.Edition(_entry(day="2026-12-30"), _list(2), first.venue,
                               tmp_path / "c2")
    for edition in (first, second):
        publish_watch.say(edition, live=True, environ=ALL, send=service,
                          store=store, out=lambda *a: None,
                          sleep=lambda s: None, now=lambda: WHEN)
    devto = [c for c in service.calls if "dev.to" in c[1]]
    assert [c[0] for c in devto] == ["POST", "PUT"]
    assert devto[1][1].endswith("/7")                    # the same article
    held = links.load(store)
    assert held["runs"][first.ID]["devto"]["id"] == \
        held["runs"][second.ID]["devto"]["id"]
    assert "Followed: **2**" in json.loads(devto[1][2])["article"]["body_markdown"]


def test_a_dry_run_says_nothing_and_saves_nothing(tmp_path):
    shown, service = [], Service()
    publish_watch.say(_edition(tmp=tmp_path / "c"), live=False, environ=ALL,
                      send=service, store=tmp_path / "posts.json",
                      out=shown.append, sleep=lambda s: None, now=lambda: WHEN)
    assert service.calls == [] and not (tmp_path / "posts.json").exists()


def test_the_workflows_draw_the_picture_then_say_the_post_before_keeping_it():
    for name in ("directory.yml", "directory-polymarket.yml",
                 "directory-hip3.yml"):
        flow = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert "analysis.directory.watchpost" in flow
        assert "analysis.directory.publish_watch" in flow
        assert flow.index("publish_watch") < flow.index("Keep where it was said")
        assert flow.index("--post-last") < flow.index("publish_watch")


def test_the_amendment_says_where_and_how_often_and_what_never():
    flat = re.sub(r"\s+", " ", (ROOT / watchpost.PRE_DOC).read_text(
        encoding="utf-8"))
    assert "the watch list's own post" in flat
    assert "edited in place" in flat and "never names a Trader" in flat


def test_a_hand_run_workflow_exists_and_is_only_by_hand():
    flow = (ROOT / ".github" / "workflows" / "post-watch.yml").read_text(
        encoding="utf-8")
    assert "workflow_dispatch" in flow and "schedule" not in flow
    assert "publish_watch" in flow and "git pull --rebase" in flow
    steps = flow.split("steps:")[1]
    assert steps.index("analysis.directory.watchpost") < steps.index("publish_watch")


def test_the_explainer_always_fits_whatever_the_noun(tmp_path):
    from analysis.directory import studycharts
    # a very long noun makes the picture smaller, never an error
    for noun in ("Trader", "HIP-3 Trader", "Bettor", "Extraordinarily Long "
                 "Pseudonym Noun That Nobody Would Choose " * 3):
        out = studycharts.draw_watch_explainer(
            tmp_path / (str(len(noun)) + ".png"), noun=noun, followed=1,
            tests=0, scored=0, venue="Hyperliquid")
        assert out.exists()


def test_the_fitted_steps_stay_left_of_the_plot_and_apart():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from analysis.directory import studycharts
    for noun in ("Trader", "HIP-3 Trader", "Pseudonym " * 12):
        figure = plt.figure(figsize=(12, 6.75), dpi=100)
        left = figure.add_axes([0.04, 0.25, 0.46, 0.50])
        left.axis("off")
        plot = figure.add_axes([0.60, 0.30, 0.33, 0.42])
        texts = []
        studycharts._fit_steps(
            figure, left, plot,
            ["1  one", "2  two ({} N)".format(noun),
             "3  Every week it is tested again, on data that did not exist "
             "when it passed", "4  Its score says how sure we can be"], texts)
        draw = figure.canvas.get_renderer()
        boxes = [t.get_window_extent(draw) for t in texts]
        assert all(b.x1 <= plot.get_tightbbox(draw).x0 for b in boxes)
        assert all(a.y0 >= b.y1 for a, b in zip(boxes, boxes[1:]))
        plt.close(figure)
