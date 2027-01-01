"""The directory, said: voices, charts, links, the platforms, the article.

The first group is the pre-registration against the code, as for the rest of
the directory: `docs/preregistration-directory.md` says how a run is said, and
these fail if the code says otherwise. The rest run against a fake service
that records every call. **No test here talks to the network, and no call in
`post.py` has been made against a real platform**; what these tests prove is
the shape of what is sent and the order it is sent in, not that a platform will
accept it.
"""
import datetime as dt
import json
import random
import re
from pathlib import Path

import pytest

from analysis.directory import (article, charts, entries, links, plan, post,
                                posts, publish, render, voices, words)
from tests.test_directory import ROOT, WHEN, made

DOCUMENT = ROOT / "docs" / "preregistration-directory.md"
ALL = {"BLUESKY_HANDLE": "someone.test", "BLUESKY_APP_PASSWORD": "pw-for-test",
       "MASTODON_INSTANCE": "https://mastodon.test", "MASTODON_TOKEN": "tok-m",
       "DEVTO_API_KEY": "key-d", "TELEGRAM_BOT_TOKEN": "tok-t",
       "TELEGRAM_CHAT_ID": "@channel_test"}
SECRETS = ("pw-for-test", "tok-m", "key-d", "tok-t", "jwt-for-test")
SALES = ("secret", "shocking", "guarantee", "beat the market", "get rich",
         "insane", "you won't believe", "alpha", "must-see", "huge")


def said():
    return " ".join(DOCUMENT.read_text(encoding="utf-8").split())


def many(count=300, seed=7):
    """Entries with every shape of counts a run can have."""
    rng = random.Random(seed)
    keys = ["too_little_data", "below_luck_floor", "cleared_luck_below_bar",
            "a line could not be read"]
    out = []
    for number in range(count):
        read = rng.randint(10, 25)
        cleared = rng.choice([0, 0, 0, rng.randint(0, read)])
        left, stages = read - cleared, {"cleared": cleared}
        for key in keys[:-1]:
            stages[key] = rng.randint(0, left)
            left -= stages[key]
        stages[keys[-1]] = left
        out.append(made(
            id="hyperliquid-2026{:02d}{:02d}T{:02d}00".format(
                rng.randint(1, 12), rng.randint(1, 28), rng.randint(0, 23)),
            opened_at=(WHEN + dt.timedelta(days=7 * number)).isoformat(),
            taken=25, usable=read, dropped_thin=25 - read,
            read_end_to_end=read,
            verdicts={"not_proven": read - cleared, "proven": cleared},
            stages=stages))
    return out


# --- the document and the code ----------------------------------------------


def test_the_document_says_how_a_run_is_said_and_the_code_does_it():
    text = said()
    assert "One story, four voices, one article" in text
    assert "Every number is the run's own count" in text
    assert "equal to the number the run recorded" in text
    assert "Telegram, Mastodon, Dev.to, Bluesky" in text
    assert links.PLATFORMS == ("telegram", "mastodon", "devto", "bluesky")
    assert "at most three attempts in all" in text
    assert publish.MAX_ATTEMPTS == 3
    assert "the two most recent runs" in text and publish.RECENT == 2
    assert "Bars start at zero, a bar of zero is still drawn" in text
    assert "no model writes anything while the pipeline runs" in text.lower() \
        or "No model writes anything while the pipeline runs" in text


def test_the_document_names_the_four_platforms_and_the_article():
    text = said()
    for name in ("Bluesky", "Mastodon", "Dev.to", "Telegram"):
        assert name in text
    assert "an article on the site" in text


# --- the voices -----------------------------------------------------------------


def test_the_bluesky_text_fits_for_every_venue_and_every_real_run():
    """The 1 January 2027 post never reached Bluesky: one venue names its
    records at length, the text came to 311 characters, and the gate refused
    it without a sound. Every venue, and every run recorded so far, must fit."""
    import json
    for key in words.SOURCES:
        for entry in many(120, seed=3):
            one = dict(entry, source=key)
            text = voices.bluesky(one)
            assert len(text) <= posts.BLUESKY_LIMIT, (key, len(text), text)
            assert "Nobody is named" in text, (key, text)
            assert words.source(one)["name"] in text, text
    real = json.loads((ROOT / "data" / "directory" / "entries.json")
                      .read_text(encoding="utf-8"))["runs"]
    for entry in real:
        if entry.get("status") in (entries.PUBLISHED, entries.PIPELINE_FAILED):
            text = voices.bluesky(entry)
            assert len(text) <= posts.BLUESKY_LIMIT, (entry["id"], text)


def test_every_voice_fits_its_platform_and_names_nobody():
    for entry in many():
        bluesky = voices.bluesky(entry)
        mastodon = voices.mastodon(entry)
        telegram = voices.telegram(entry)
        _, devto = voices.devto(entry)
        assert len(bluesky) <= posts.BLUESKY_LIMIT, bluesky
        # Room is left under 500 for the line that links the other posts.
        assert posts.mastodon_length(mastodon) <= 390, mastodon
        assert len(telegram) <= posts.TELEGRAM_LIMIT
        for text in (bluesky, mastodon, telegram):
            assert "Nobody is named" in text
        assert "no address" in devto.lower()
        for text in (bluesky, mastodon, telegram, devto):
            assert not entries.ADDRESS.search(text)
            lower = text.lower()
            assert not any(word in lower for word in SALES), text
            assert posts.sane(entry, text, 10 ** 6) == []


def test_the_numbers_said_are_the_numbers_recorded():
    for entry in many(120):
        read, failed, cleared = posts.numbers(entry)
        for text in (voices.bluesky(entry), voices.mastodon(entry),
                     voices.telegram(entry)):
            assert str(read) in text
            if cleared:
                assert re.search(r"\b{}\b".format(cleared), text)
                assert re.search(r"\b{}\b".format(failed), text)
            else:
                assert any(one in text for one in voices._NONE)
        telegram = voices.telegram(entry)
        for key in ("too_little_data", "below_luck_floor",
                    "cleared_luck_below_bar", "a line could not be read",
                    "cleared"):
            assert ": {}".format(entry["stages"][key]) in telegram


def test_the_same_run_is_always_said_the_same_way_and_runs_differ():
    one = made()
    assert voices.all_texts(one) == voices.all_texts(made())
    openers = {voices.bluesky(entry).split("\n")[0]
               for entry in many(60)}
    assert len(openers) >= 3


def test_every_voice_keeps_the_caveats():
    entry = made()
    assert "not ruled out" in voices.bluesky(entry)
    assert "not ruled out" in voices.mastodon(entry)
    assert "upper bound" in voices.telegram(entry)
    assert "zero trading costs" in voices.telegram(entry)
    _, body = voices.devto(entry)
    assert plan.ASSUMPTIONS in body and plan.NOT_DONE in body


def test_a_failed_pipeline_is_said_as_that_in_every_voice():
    entry = made(status=entries.PIPELINE_FAILED, read_end_to_end=3,
                 verdicts={"not_proven": 3}, stages={"too_little_data": 3})
    for text in (voices.bluesky(entry), voices.mastodon(entry),
                 voices.telegram(entry), voices.devto(entry)[1]):
        assert "failure of our pipeline" in text
        assert "not a finding about traders" in text
    assert "![" not in voices.devto(entry)[1]


def test_the_article_voice_has_both_charts_a_table_and_where_to_check():
    entry = made()
    title, body = voices.devto(entry)
    assert title.startswith("8 of 11 public records did not pass; 3 did")
    assert posts.image_url(entry, "stages") in body
    assert posts.image_url(entry, "trend") in body
    assert "| Too little data | 0 |" in body or "| Too little data |" in body
    assert posts.article_url(entry) in body and posts.REPO in body


def test_links_between_posts_name_the_others_and_not_itself():
    urls = {"telegram": "https://t.me/c/1", "mastodon": "https://m.test/1",
            "devto": "https://dev.to/x/1", "bluesky": "https://bsky.app/p/1"}
    line = voices.also_on("mastodon", urls)
    assert "https://m.test/1" not in line
    for name in ("Telegram", "Dev.to", "Bluesky"):
        assert name in line
    assert voices.also_on("mastodon", {"mastodon": "https://m.test/1"}) == ""
    # each platform on its own line; the first starts right after "Also: "
    assert line.splitlines() == [
        "Also: Telegram: https://t.me/c/1", "Dev.to: https://dev.to/x/1",
        "Bluesky: https://bsky.app/p/1"]
    text, pieces = voices.bluesky_reply(urls, "https://site.test/posts/a.html")
    assert [label for label, _ in pieces] == [
        "Mastodon", "Telegram", "Dev.to", "Full article"]
    assert all(label in text for label, _ in pieces) and len(text) <= 300


def test_the_mastodon_line_that_links_the_others_always_fits():
    long_url = "https://mastodon.example.social/@someone_with_a_long_name/" + "1" * 18
    urls = {"telegram": "https://t.me/" + "c" * 40,
            "devto": "https://dev.to/someone/" + "s" * 60,
            "bluesky": "https://bsky.app/profile/someone.example/post/" + "r" * 13,
            "mastodon": long_url}
    for entry in many(200):
        new = voices.mastodon(entry) + "\n\n" + voices.also_on("mastodon", urls)
        assert posts.mastodon_length(new) <= posts.MASTODON_LIMIT


def test_telegram_names_the_full_article_with_its_label():
    entry = many(1)[0]
    text = voices.telegram(entry, [entry])
    assert "Full Article (Method, charts and data): " in text
    assert "\nMethod, charts and data:" not in text


def test_the_repository_is_linked_from_every_platform():
    for entry in many(40):
        texts = voices.all_texts(entry, [entry])
        _, devto = voices.devto(entry, [entry])
        assert posts.REPO in texts["mastodon"]
        assert posts.REPO in texts["telegram"]
        assert posts.REPO in devto
        # Bluesky: a labelled link, so the words stay short
        assert voices.BLUESKY_CODE in texts["bluesky"]


def test_bluesky_gets_the_article_and_the_code_as_links():
    sent = []

    def send(url, data, headers, method):
        sent.append((url, data))
        return 200, json.dumps({"uri": "at://did/app.bsky.feed.post/abc",
                                "cid": "c"})

    entry = many(1)[0]
    out = publish._bluesky({"token": "t", "did": "did", "handle": "h"},
                           voices.bluesky(entry), "https://site.test/a.html",
                           (), send, lambda: dt.datetime(2026, 1, 1))
    assert out["ok"]
    record = json.loads(sent[-1][1])["record"]
    uris = {f["features"][0]["uri"] for f in record["facets"]}
    assert uris == {"https://site.test/a.html", posts.REPO}


# --- the charts --------------------------------------------------------------


@pytest.fixture
def plt():
    return pytest.importorskip("matplotlib")


def test_the_charts_are_pngs_of_the_right_size_and_not_too_big(plt, tmp_path):
    entry = made()
    got = charts.make(entry, [entry], base=tmp_path)
    assert set(got) == {"stages", "trend"}
    for path in got.values():
        charts.check_image(path)
        assert path.stat().st_size < charts.MAX_BYTES


def test_the_same_entry_draws_the_same_bytes(plt, tmp_path):
    entry = made()
    one = charts.make(entry, [entry], base=tmp_path / "a")
    two = charts.make(entry, [entry], base=tmp_path / "b")
    for name in charts.NAMES:
        assert one[name].read_bytes() == two[name].read_bytes()


def test_a_chart_once_made_is_not_redrawn(plt, tmp_path):
    entry = made()
    got = charts.make(entry, [entry], base=tmp_path)
    before = got["stages"].stat().st_mtime_ns
    charts.make(entry, [entry], base=tmp_path)
    assert got["stages"].stat().st_mtime_ns == before


def test_every_stage_is_a_bar_zeros_included_and_they_add_up():
    entry = made(stages={"below_luck_floor": 8, "cleared": 3})
    rows = charts.stage_counts(entry)
    assert [key for key, _, _ in rows][:5] == [k for k, _, _ in words.STAGES]
    assert sum(count for _, _, count in rows) == entry["read_end_to_end"]
    assert dict((key, count) for key, _, count in rows)[
        "too_little_data"] == 0
    odd = made(stages={"something_new": 11})
    assert charts.stage_counts(odd)[-1] == ("other", "Another stage", 11)


def test_the_headline_and_the_alt_text_carry_the_entrys_numbers():
    none = made(verdicts={"not_proven": 11}, stages={"below_luck_floor": 11})
    assert charts.headline(none) == "None of 11 public records passed the inspection"
    some = made()
    assert charts.headline(some) == "8 of 11 public records did not pass; 3 did"
    alt = charts.alt_stages(some)
    assert "Passed everything: 3" in alt and "upper bound" in alt
    assert "Nobody is named" in alt


def test_the_trend_starts_with_the_first_look_and_keeps_the_last_eleven():
    runs = many(30)
    points = charts.trend_points(runs, upto=runs[-1])
    assert points[0][:2] == ("First look", "Oct 2026")
    assert points[0][2:] == (25, 0)
    assert len(points) == 12
    only_failed = [made(status=entries.TOO_FEW)]
    assert len(charts.trend_points(only_failed)) == 1


def test_a_chart_that_could_not_be_sent_is_refused(plt, tmp_path):
    bad = tmp_path / "x.png"
    bad.write_bytes(b"not a png")
    with pytest.raises(ValueError):
        charts.check_image(bad)
    bad.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + (10).to_bytes(4, "big")
                    + (10).to_bytes(4, "big"))
    with pytest.raises(ValueError):
        charts.check_image(bad)


# --- the store of posts ---------------------------------------------------------


def test_the_store_refuses_an_address_a_bad_link_and_an_unknown_key(tmp_path):
    held = links.empty()
    links.put(held, "r", "mastodon", {"url": "http://x.test/1"})
    with pytest.raises(links.Refused):
        links.check(held)
    links.put(held, "r", "mastodon", {"url": "https://x.test/1",
                                      "text": "see 0x" + "ab" * 20})
    with pytest.raises(links.Refused):
        links.check(held)
    links.put(held, "r", "mastodon", {"url": "https://x.test/1", "note": "x"})
    with pytest.raises(links.Refused):
        links.check(held)
    links.put(held, "r", "twitter", {"url": "https://x.test/1"})
    with pytest.raises(links.Refused):
        links.check(held)
    assert not (tmp_path / "posts.json").exists()


def test_the_store_round_trips_and_lists_what_exists(tmp_path):
    path = tmp_path / "posts.json"
    held = links.empty()
    links.put(held, "r", "devto", {"id": "7", "url": "https://dev.to/x/7"})
    links.put(held, "r", "telegram", {"id": "4", "url": None})
    links.save(held, path)
    again = links.load(path)
    assert links.urls(again, "r") == {"devto": "https://dev.to/x/7"}
    assert links.record(again, "r", "telegram")["id"] == "4"
    assert links.record(again, "nope", "devto") == {}


def test_what_is_committed_in_the_store_passes_its_own_check():
    links.check(links.load())
    assert not entries.ADDRESS.search(links.PATH.read_text(encoding="utf-8")) \
        if links.PATH.exists() else True


# --- a fake service for every platform -------------------------------------------


class Service:
    """Answers like the four platforms and records every call. `broken` maps a
    platform to how many of its next calls fail with a 500."""
    def __init__(self, broken=None, bluesky_rejects_login=False):
        self.calls, self.n = [], 0
        self.broken = dict(broken or {})
        self.bad_login = bluesky_rejects_login

    def names(self):
        return [(c[0], self._tag(c[1])) for c in self.calls]

    @staticmethod
    def _tag(url):
        for tag in ("bsky.social", "mastodon.test", "api.telegram.org",
                    "dev.to"):
            if tag in url:
                return tag
        return "?"

    def __call__(self, url, data, headers, method="POST"):
        self.calls.append((method, url, data, dict(headers)))
        self.n += 1
        tag = self._tag(url)
        if self.broken.get(tag, 0) > 0:
            self.broken[tag] -= 1
            return 500, "boom"
        if tag == "bsky.social":
            if url.endswith("createSession"):
                if self.bad_login:
                    return 401, "no"
                return 200, json.dumps({"accessJwt": "jwt-for-test",
                                        "did": "did:test:1"})
            if url.endswith("uploadBlob"):
                return 200, json.dumps({"blob": {"$type": "blob",
                                                 "size": len(data)}})
            return 200, json.dumps({
                "uri": "at://did:test:1/app.bsky.feed.post/3k{}".format(self.n),
                "cid": "cid{}".format(self.n)})
        if tag == "mastodon.test":
            if url.endswith("/api/v2/media"):
                return 200, json.dumps({"id": "m{}".format(self.n)})
            if method == "GET":
                return 200, "{}"
            return 200, json.dumps({"id": "s1",
                                    "url": "https://mastodon.test/@bot/s1"})
        if tag == "api.telegram.org":
            if "sendMessage" in url:
                return 200, json.dumps({"result": {"message_id": 42}})
            return 200, json.dumps({"result": True})
        return 200, json.dumps({"id": 7, "url": "https://dev.to/bot/run-7"})

    def json(self, number):
        method, url, data, headers = self.calls[number]
        return json.loads(data.decode("utf-8"))


def say(entry, tmp_path, service, *, live=True, environ=None, runs=None,
        out=None):
    return publish.publish(
        entry, runs or [entry], live=live,
        environ=ALL if environ is None else environ, send=service,
        out=(out if out is not None else (lambda line: None)),
        store=tmp_path / "posts.json", base=tmp_path / "charts",
        sleep=lambda seconds: None, now=lambda: WHEN)


@pytest.fixture
def entry(plt):
    return made()


# --- a run, said everywhere ------------------------------------------------------


def test_a_dry_run_sends_nothing_saves_nothing_and_prints_what_it_would(
        entry, tmp_path):
    service, shown = Service(), []
    got = say(entry, tmp_path, service, live=False, out=shown.append)
    assert service.calls == [] and not (tmp_path / "posts.json").exists()
    assert [one["detail"] for one in got] == ["dry run"] * 4
    assert sum("DRY RUN" in line for line in shown) == 4
    assert all("2 pictures" in line for line in shown if "DRY RUN" in line)


def test_live_says_it_in_the_order_the_document_gives(entry, tmp_path):
    service = Service()
    got = say(entry, tmp_path, service)
    first_of = {}
    for position, (method, tag) in enumerate(service.names()):
        first_of.setdefault(tag, position)
    assert first_of["api.telegram.org"] < first_of["mastodon.test"] \
        < first_of["dev.to"] < first_of["bsky.social"]
    assert [one["ok"] for one in got[:4]] == [True] * 4


def test_every_platform_gets_both_charts_with_a_description(entry, tmp_path):
    service = Service()
    say(entry, tmp_path, service)
    blobs = [c for c in service.calls if c[1].endswith("uploadBlob")]
    assert len(blobs) == 2
    assert all(c[3]["Content-Type"] == "image/png" for c in blobs)
    record = next(service.json(i) for i, c in enumerate(service.calls)
                  if c[1].endswith("createRecord"))["record"]
    images = record["embed"]["images"]
    assert len(images) == 2 and all(one["alt"] for one in images)
    assert "Nobody is named" in images[0]["alt"]
    media = [c for c in service.calls if c[1].endswith("/api/v2/media")]
    assert len(media) == 2 and all(b"filename=" in c[2] and
                                   b"description" in c[2] for c in media)
    album = [c for c in service.calls if "sendMediaGroup" in c[1]]
    assert len(album) == 1 and album[0][2].count(b"image/png") == 2
    article_call = next(i for i, c in enumerate(service.calls)
                        if c[1] == post.DEVTO)
    body = service.json(article_call)["article"]
    assert posts.image_url(entry, "stages") in body["body_markdown"]
    assert body["main_image"] == posts.image_url(entry, "stages")


def test_once_all_four_exist_they_are_linked_to_one_another(entry, tmp_path):
    service = Service()
    say(entry, tmp_path, service)
    held = links.load(tmp_path / "posts.json")
    run = entry["id"]
    assert set(links.urls(held, run)) == set(links.PLATFORMS)
    for platform in links.PLATFORMS:
        assert links.record(held, run, platform)["linked"] is True
    puts = [(c[0], c[1]) for c in service.calls if c[0] == "PUT"]
    assert any(url.endswith("/api/v1/statuses/s1") for _, url in puts)
    assert any(url.endswith("/api/articles/7") for _, url in puts)
    edits = [c for c in service.calls if "editMessageText" in c[1]]
    assert len(edits) == 1
    edited = json.loads(edits[0][2])
    assert edited["message_id"] == 42 and "Also:" in edited["text"]
    # Bluesky cannot be edited: its links are a reply to its own post.
    records = [service.json(i)["record"] for i, c in enumerate(service.calls)
               if c[1].endswith("createRecord")]
    assert len(records) == 2
    reply = records[1]
    assert reply["reply"]["root"]["uri"].startswith("at://did:test:1/")
    assert reply["reply"]["parent"] == reply["reply"]["root"]
    assert reply["facets"] and "Full article" in reply["text"]
    assert "Mastodon" in reply["text"] and "Dev.to" in reply["text"]


def test_the_mastodon_edit_keeps_its_pictures_and_the_first_post_is_idempotent(
        entry, tmp_path):
    service = Service()
    say(entry, tmp_path, service)
    creation = next(c for c in service.calls
                    if c[1].endswith("/api/v1/statuses") and c[0] == "POST")
    assert creation[3]["Idempotency-Key"] == entry["id"]
    sent = json.loads(creation[2])
    assert sent["visibility"] == "public" and len(sent["media_ids"]) == 2
    edit = next(c for c in service.calls if c[0] == "PUT"
                and "/api/v1/statuses/" in c[1])
    again = json.loads(edit[2])
    assert again["media_ids"] == sent["media_ids"]
    assert again["status"].startswith(sent["status"])
    assert "Also:" in again["status"]
    assert posts.mastodon_length(again["status"]) <= posts.MASTODON_LIMIT


def test_running_it_again_says_nothing_twice(entry, tmp_path):
    service = Service()
    say(entry, tmp_path, service)
    before = len(service.calls)
    got = say(entry, tmp_path, service)
    assert len(service.calls) == before
    assert [one["detail"] for one in got[:4]] == ["already said"] * 4


def test_the_exact_words_sent_are_the_words_saved(entry, tmp_path):
    service = Service()
    say(entry, tmp_path, service)
    held = links.load(tmp_path / "posts.json")
    texts = voices.all_texts(entry, [entry])
    run = entry["id"]
    assert links.record(held, run, "bluesky")["text"] == texts["bluesky"]
    assert links.record(held, run, "devto")["text"].startswith(
        texts["devto"][1])
    assert links.record(held, run, "mastodon")["text"].startswith(
        texts["mastodon"])


def test_a_secret_never_appears_in_what_is_reported_or_saved(entry, tmp_path):
    shown = []
    service = Service(broken={"dev.to": 1})
    got = say(entry, tmp_path, service, out=shown.append)
    saved = (tmp_path / "posts.json").read_text(encoding="utf-8")
    text = " ".join(shown + [one["detail"] for one in got] + [saved])
    for secret in SECRETS:
        assert secret not in text
    assert "api.telegram.org/bot" not in text


# --- when a platform fails ----------------------------------------------------------


def test_one_platform_failing_does_not_stop_the_rest(entry, tmp_path):
    service = Service(broken={"dev.to": 1})
    got = {one["platform"]: one for one in say(entry, tmp_path, service)}
    assert got["devto"]["ok"] is False
    assert got["telegram"]["ok"] and got["mastodon"]["ok"] and got["bluesky"]["ok"]
    held = links.load(tmp_path / "posts.json")
    assert links.record(held, entry["id"], "devto") == {
        "attempts": 1, "detail": got["devto"]["detail"], "linked": False}
    # Nothing is linked until every platform is settled.
    assert not any(c[0] == "PUT" for c in service.calls)
    assert not any("editMessageText" in c[1] for c in service.calls)


def test_the_next_run_mends_it_with_the_same_words_and_then_links(
        entry, tmp_path):
    service = Service(broken={"dev.to": 1})
    say(entry, tmp_path, service)
    first_texts = {platform: links.record(
        links.load(tmp_path / "posts.json"), entry["id"], platform).get("text")
        for platform in ("telegram", "mastodon", "bluesky")}
    before = len(service.calls)
    say(entry, tmp_path, service)
    later = service.calls[before:]
    assert sum(c[1] == post.DEVTO and c[0] == "POST" for c in later) == 1
    records = [json.loads(c[2])["record"] for c in later
               if c[1].endswith("createRecord")]
    assert len(records) == 1 and "reply" in records[0]
    held = links.load(tmp_path / "posts.json")
    for platform in links.PLATFORMS:
        assert links.record(held, entry["id"], platform)["linked"] is True
    for platform in ("telegram", "mastodon", "bluesky"):
        assert links.record(held, entry["id"], platform)["text"].startswith(
            first_texts[platform])
    assert not any(c[1].endswith("/api/v1/statuses") and c[0] == "POST"
                   for c in later)


def test_a_platform_that_keeps_failing_is_given_up_on_after_three(
        entry, tmp_path):
    service = Service(broken={"dev.to": 99})
    for _ in range(3):
        say(entry, tmp_path, service)
    tries = sum(c[1] == post.DEVTO and c[0] == "POST" for c in service.calls)
    assert tries == 3
    got = {one["platform"]: one for one in say(entry, tmp_path, service)}
    assert got["devto"]["detail"].startswith("gave up")
    assert sum(c[1] == post.DEVTO and c[0] == "POST"
               for c in service.calls) == 3
    held = links.load(tmp_path / "posts.json")
    # The others are linked once Dev.to is given up on.
    assert links.record(held, entry["id"], "bluesky")["linked"] is True


def test_a_platform_without_secrets_is_skipped_and_does_not_hold_up_linking(
        entry, tmp_path):
    environ = {k: v for k, v in ALL.items() if not k.startswith("DEVTO")}
    service = Service()
    got = {one["platform"]: one for one in say(
        entry, tmp_path, service, environ=environ)}
    assert got["devto"]["ok"] is None and got["devto"]["detail"] == \
        "not configured"
    held = links.load(tmp_path / "posts.json")
    assert links.record(held, entry["id"], "devto") == {}
    assert links.record(held, entry["id"], "bluesky")["linked"] is True


def test_nothing_is_sent_when_nothing_is_configured(entry, tmp_path):
    service = Service()
    got = say(entry, tmp_path, service, environ={})
    assert service.calls == []
    assert all(one["ok"] is None for one in got)


def test_a_refused_bluesky_login_is_a_failure_that_names_no_secret(
        entry, tmp_path):
    service = Service(bluesky_rejects_login=True)
    got = {one["platform"]: one for one in say(entry, tmp_path, service)}
    assert got["bluesky"]["ok"] is False
    assert "pw-for-test" not in got["bluesky"]["detail"]


def test_a_text_that_fails_the_gate_is_not_sent(entry, tmp_path, monkeypatch):
    real = voices.all_texts

    def too_long(one, runs=None, traders=None):
        held = dict(real(one, runs, traders))
        held["bluesky"] = "x" * 400
        return held

    monkeypatch.setattr(voices, "all_texts", too_long)
    service = Service()
    got = {one["platform"]: one for one in say(entry, tmp_path, service)}
    assert "not sent" in got["bluesky"]["detail"]
    assert not any(c[1].endswith("createRecord") for c in service.calls)
    assert got["telegram"]["ok"] and got["mastodon"]["ok"]


def test_a_run_that_is_not_publishable_is_not_said(plt, tmp_path):
    service = Service()
    got = say(made(status=entries.TOO_FEW), tmp_path, service)
    assert service.calls == []
    assert all("not sent" in one["detail"] for one in got)


def test_a_telegram_channel_without_a_name_has_no_address_to_link(
        entry, tmp_path):
    service = Service()
    say(entry, tmp_path, service, environ=dict(ALL, TELEGRAM_CHAT_ID="-1001"))
    held = links.load(tmp_path / "posts.json")
    assert links.record(held, entry["id"], "telegram")["url"] is None
    assert "telegram" not in links.urls(held, entry["id"])
    reply = [service.json(i)["record"] for i, c in enumerate(service.calls)
             if c[1].endswith("createRecord")][1]
    assert "Telegram" not in reply["text"]


def test_a_run_without_charts_is_still_said_in_words(tmp_path, monkeypatch):
    monkeypatch.setattr(charts, "make", lambda *a, **k: 1 / 0)
    service = Service()
    got = say(made(), tmp_path, service, out=lambda line: None)
    assert all(one["ok"] for one in got[:4])
    assert not any(c[1].endswith("uploadBlob") for c in service.calls)


def test_catching_up_says_only_the_last_two_sayable_runs_oldest_first(
        plt, tmp_path, monkeypatch):
    runs = many(5)
    runs[-1] = dict(runs[-1], status=entries.TOO_FEW)
    seen = []
    monkeypatch.setattr(publish, "publish", lambda entry, runs_, **how:
                        seen.append(entry["id"]))
    publish.catch_up(runs, live=False, out=lambda line: None)
    assert seen == [runs[-3]["id"], runs[-2]["id"]]
    seen.clear()
    publish.catch_up([made(status=entries.NOT_RUN)], live=False,
                     out=lambda line: None)
    assert seen == []


# --- the article --------------------------------------------------------------------


def held_with(entry, text="THE WORDS THAT WERE SENT"):
    held = links.empty()
    links.put(held, entry["id"], "mastodon", {
        "id": "s1", "url": "https://mastodon.test/@bot/s1", "text": text,
        "attempts": 0, "linked": True, "media": [],
        "posted_at": "2026-12-20T00:10:00+00:00", "detail": "posted"})
    return held


def test_the_article_shows_the_words_that_were_sent_not_a_recomputation():
    entry = made()
    html = article.page(entry, [entry], held_with(entry), has_charts=True)
    assert "THE WORDS THAT WERE SENT" in html
    assert "as posted" in html and "preview, not posted yet" in html
    assert "https://mastodon.test/@bot/s1" in html


def test_an_unposted_run_shows_a_labelled_preview_and_says_nothing_is_posted():
    entry = made()
    html = article.page(entry, [entry])
    assert html.count("preview, not posted yet") == 4
    assert "Nothing has been posted for this run yet" in html


def test_the_article_has_the_charts_the_method_and_the_entry():
    entry = made()
    html = article.page(entry, [entry], has_charts=True)
    assert "../charts/{}/stages.png".format(entry["id"]) in html
    assert "../charts/{}/trend.png".format(entry["id"]) in html
    assert html.count("<img ") == 2 and 'alt="' in html
    for phrase in ("The question", "How this run was made", "What came out",
                   "The ten lines of the inspection",
                   "What this run does not say", "Check it yourself",
                   "What was said, and where", "Passed everything"):
        assert phrase in html
    assert '&quot;read_end_to_end&quot;: 11' in html
    assert "docs/preregistration-directory.md" in html
    assert not entries.ADDRESS.search(html)


def test_the_article_has_no_script_and_loads_nothing_and_escapes():
    entry = made()
    html = article.page(entry, [entry], held_with(entry, "<script>x</script>"))
    assert "<script" not in html.lower()
    assert "&lt;script&gt;" in html
    assert not re.search(r"(src|href)=\"https?://(?!github\.com|mastodon\.test)",
                         html)
    assert "<link" not in html.lower()


def test_a_failed_pipeline_article_says_so_and_draws_nothing():
    entry = made(status=entries.PIPELINE_FAILED, read_end_to_end=3,
                 verdicts={"not_proven": 3}, stages={"too_little_data": 3})
    html = article.page(entry, [entry], has_charts=True)
    assert "failure of the pipeline, not a" in html
    assert "<img " not in html and "did not pass the inspection even" not in html


def test_the_articles_link_to_their_neighbours():
    older = made(id="a-run", opened_at="2026-12-13T00:00:00+00:00")
    newer = made(id="b-run", opened_at="2026-12-20T00:00:00+00:00")
    html = article.page(newer, [older, newer])
    assert 'href="a-run.html"' in html and "../directory.html" in html
    assert 'href="b-run.html"' not in html


def test_the_site_gets_an_article_per_said_run_and_its_charts(plt, tmp_path):
    good = made()
    skipped = made(id="skipped", status=entries.TOO_FEW,
                   opened_at="2026-12-27T00:00:00+00:00")
    base = tmp_path / "charts"
    charts.make(good, [good], base=base)
    target = render.write(tmp_path / "site", [good, skipped], links.empty(),
                          base)
    site = tmp_path / "site"
    assert target == site / "directory.html"
    assert (site / "posts" / "{}.html".format(good["id"])).exists()
    assert not (site / "posts" / "skipped.html").exists()
    assert (site / "charts" / good["id"] / "stages.png").exists()
    page = target.read_text(encoding="utf-8")
    assert 'href="posts/{}.html"'.format(good["id"]) in page
    assert 'href="posts/skipped.html"' not in page


def test_an_article_without_charts_on_disk_does_not_point_at_missing_images(
        tmp_path):
    good = made()
    render.write(tmp_path / "site", [good], links.empty(), tmp_path / "none")
    html = (tmp_path / "site" / "posts" / "{}.html".format(good["id"])
            ).read_text(encoding="utf-8")
    assert "<img " not in html


# --- the workflow -------------------------------------------------------------------


def test_the_workflow_runs_the_steps_in_the_order_the_document_gives():
    text = (ROOT / ".github" / "workflows" / "directory.yml").read_text(
        encoding="utf-8")
    order = ["analysis.directory.run --no-post",
             "analysis.directory.charts",
             "git add data/directory/entries.json data/directory/charts",
             "python web/build.py",
             "wrangler@4 deploy",
             "analysis.directory.run --post-last",
             "git add data/directory/posts.json"]
    place = [text.index(one) for one in order]
    assert place == sorted(place)
    assert text.count("python web/build.py") == 2
    assert text.count("wrangler@4 deploy") == 2
    assert "vars.DIRECTORY_POST" in text and "vars.DEPLOY_SITE" in text
    assert "requirements-directory.txt" in text


def test_the_directory_requirements_name_only_the_chart_library():
    lines = [one for one in (ROOT / "requirements-directory.txt").read_text(
        encoding="utf-8").splitlines() if one and not one.startswith("#")]
    assert lines == ["matplotlib==3.11.2"]
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "matplotlib" not in text


def test_site_workflow_deploys_only_when_asked_and_never_records_or_posts():
    text = (ROOT / ".github" / "workflows" / "site.yml").read_text()
    assert "vars.DEPLOY_SITE == 'true'" in text
    assert "group: directory" in text            # one queue with the weekly run
    assert "contents: read" in text              # it cannot change the repository
    for forbidden in ("analysis.directory.run", "DIRECTORY_POST", "TELEGRAM",
                      "MASTODON", "BLUESKY", "DEVTO"):
        assert forbidden not in text


def test_every_voice_and_the_article_say_where_the_data_comes_from():
    from analysis.directory import words
    entry = made()
    name = words.source(entry)["name"]
    texts = voices.all_texts(entry)
    for platform in ("bluesky", "mastodon", "telegram"):
        assert name in texts[platform], platform
    title, body = texts["devto"]
    assert name in body
    assert "Data source" in DOCUMENT.read_text()
    # and a text that leaves it out is refused
    assert posts.sane(entry, "23 records, 1 passed.", 500)
    assert not [w for w in posts.sane(entry, texts["telegram"], 4000)
                if "where the data" in w]


def test_post_workflow_only_says_by_hand_and_never_records():
    text = (ROOT / ".github" / "workflows" / "post.yml").read_text()
    assert "workflow_dispatch" in text and "schedule" not in text
    assert "--post-last" in text and "--no-post" not in text
    for line in text.splitlines():
        if "analysis.directory.run" in line:
            assert line.strip().endswith("analysis.directory.run --post-last")
    assert "analysis.directory.charts" not in text
    assert "group: directory" in text
    assert "DIRECTORY_POST" in text
    for name in ("BLUESKY_HANDLE", "BLUESKY_APP_PASSWORD", "MASTODON_INSTANCE",
                 "MASTODON_TOKEN", "DEVTO_API_KEY", "TELEGRAM_BOT_TOKEN",
                 "TELEGRAM_CHAT_ID"):
        assert "secrets." + name in text


def test_every_request_says_who_it_is_and_not_as_the_stock_python_client(monkeypatch):
    import urllib.request
    from analysis.directory import post
    seen = {}

    class Answer:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return b"{}"

    def fake(request, timeout=0):
        seen.update({k.lower(): v for k, v in request.header_items()})
        return Answer()

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    post._send("https://example.invalid/x", b"{}", {"api-key": "k"}, "POST")
    assert "urllib" not in seen["user-agent"].lower()
    assert seen["user-agent"].startswith("qarbeq-directory/")
    assert seen["api-key"] == "k"


# --- volume and the running total -------------------------------------------


def _told(fills, trades, start, end, verdict="not_proven"):
    return {"fills": fills, "trades": trades, "from": start, "to": end,
            "verdict": verdict, "stage": "too_little_data"}


def test_volume_is_totals_and_medians_and_nothing_about_one_record():
    from analysis.directory import run
    told = [_told(100, 40, "2026-06-01", "2026-06-11"),
            _told(300, 120, "2026-06-01", "2026-12-01"),
            _told(200, 80, "2026-06-01", "2026-06-21")]
    got = run.volume(told)
    assert got == {"fills_total": 600, "trades_total": 240,
                   "trades_median": 80, "span_days_median": 20}
    assert set(got) == set(entries.VOLUME)
    assert run.volume([]) == {}


def test_an_entry_refuses_a_volume_that_is_not_a_plain_count():
    good = made(fills_total=10, trades_total=4, trades_median=2,
                span_days_median=9)
    entries.check(good)
    for bad in (-1, 1.5, "7"):
        with pytest.raises(entries.Refused):
            entries.check(made(fills_total=bad))
    with pytest.raises(entries.Refused):
        entries.check(made(trades_max=9))        # a maximum is a key it may not have


def test_the_running_total_counts_the_first_look_and_every_run_up_to_this_one():
    one = made(id="hyperliquid-20261216T0242", opened_at="2026-12-16T02:42:17+00:00",
               read_end_to_end=23, verdicts={"not_proven": 22, "proven": 1},
               stages={"cleared": 1, "too_little_data": 22})
    two = made(id="hyperliquid-20261220T0000", opened_at="2026-12-20T00:00:05+00:00",
               read_end_to_end=20, verdicts={"not_proven": 20},
               stages={"too_little_data": 20})
    assert charts.running_total(one, [one, two]) == (2, 48, 1)
    assert charts.running_total(two, [one, two]) == (3, 68, 1)
    # what a run was said with does not change when a later run arrives
    assert voices.total_line(one, [one]) == voices.total_line(one, [one, two])
    assert "counted twice" in voices.total_line(one, [one])


def test_volume_and_total_reach_the_long_texts_and_not_the_short_ones():
    entry = made(fills_total=12345, trades_total=6000, trades_median=250,
                 span_days_median=120)
    texts = voices.all_texts(entry, [entry])
    for long in (texts["telegram"], texts["devto"][1]):
        assert "12,345 fills" in long and "counted twice" in long
    for short in (texts["bluesky"], texts["mastodon"]):
        assert "fills" not in short and "counted twice" not in short
    assert posts.mastodon_length(texts["mastodon"]) <= 390
    assert len(texts["bluesky"]) <= 300
    assert len(texts["telegram"]) < 4000


def test_the_document_has_the_volume_and_running_total_section():
    text = DOCUMENT.read_text()
    assert "More numbers, and a running total" in text
    for key in entries.VOLUME:
        assert key in text


def test_telegram_links_the_code_and_the_plan():
    text = voices.telegram(made(), [made()])
    assert posts.REPO in text
    assert len(text) < 4000
