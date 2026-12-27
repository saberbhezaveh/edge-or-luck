"""The announcement: a new name and an address, on four platforms, once."""
from pathlib import Path

from analysis.directory import announce as A, entries, posts, publish_study

ROOT = Path(__file__).resolve().parents[1]


def test_the_words_are_two_lines_and_nothing_else():
    said = A.Announcement().texts()
    for platform in ("telegram", "mastodon", "bluesky"):
        assert said[platform] == "QARBEQ is now QOIROT.\nhttps://qoirot.com"
    assert said["devto"] == ("QARBEQ is now QOIROT",
                             "QARBEQ is now QOIROT.\n\nhttps://qoirot.com")
    assert A.Announcement().article_url() == "https://qoirot.com/"


def test_every_text_fits_and_names_the_new_name():
    said = A.Announcement().texts()
    for platform, limit, length in (
            ("telegram", posts.TELEGRAM_LIMIT, len),
            ("mastodon", posts.MASTODON_LIMIT, posts.mastodon_length),
            ("bluesky", posts.BLUESKY_LIMIT, len)):
        assert not publish_study.sane(said[platform], limit, length, A.MARKER)
        assert not entries.ADDRESS.search(said[platform])


def test_it_adds_no_second_post_and_nothing_to_the_posts():
    one = A.Announcement()
    assert one.NO_LINKS is True and one.SKIP == () and one.POLL == ()
    assert one.ID == "announce-qoirot-2"          # the first one stays as it was
    assert one.BLUESKY_LINKS == (("https://qoirot.com", "https://qoirot.com/"),)


def test_the_picture_is_there_and_the_workflow_is_by_hand():
    assert A.PICTURE.exists() and A.PICTURE.stat().st_size > 5000
    assert A.Announcement().images()[0][1][:4] == b"\x89PNG"
    flow = (ROOT / ".github" / "workflows" / "announce.yml").read_text(
        encoding="utf-8")
    assert "workflow_dispatch" in flow and "schedule" not in flow
    assert "DIRECTORY_POST" in flow and "tests/test_announce.py" in flow


def test_a_dry_run_says_all_four_and_sends_nothing_and_adds_no_links(tmp_path):
    lines, sent = [], []
    publish_study.say(None, live=False, study=A.Announcement(),
                      store=tmp_path / "posts.json", out=lines.append,
                      send=lambda *a, **k: sent.append(a) or (200, "{}"),
                      up=lambda url: True)
    text = "\n".join(lines)
    for platform in ("telegram", "mastodon", "devto", "bluesky"):
        assert platform in text
    assert not sent


def test_a_live_run_without_credentials_sends_nothing(tmp_path):
    seen = []

    def send(url, data=None, headers=None, method="GET", *a, **k):
        seen.append(url)
        return 200, "{}"
    environ = {}
    publish_study.say(None, live=True, study=A.Announcement(), environ=environ,
                      store=tmp_path / "posts.json", out=lambda *a: None,
                      send=send, up=lambda url: True)
    assert seen == []        # no credentials: nothing is sent, nothing extra
