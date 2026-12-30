"""The YouTube announcement: the channel, on four platforms, once."""
from pathlib import Path

from analysis.directory import announce_youtube as A, entries, posts, publish_study

ROOT = Path(__file__).resolve().parents[1]


def test_the_words_name_the_channel_and_are_not_advice():
    said = A.Announcement().texts()
    for platform in ("telegram", "mastodon", "bluesky"):
        assert said[platform] == A.LINE
    assert "https://www.youtube.com/@qoirot" in A.LINE and "Not financial advice." in A.LINE
    assert said["devto"][0] == "QOIROT is on YouTube"


def test_every_text_fits():
    said = A.Announcement().texts()
    for platform, limit, length in (("telegram", posts.TELEGRAM_LIMIT, len),
                                    ("mastodon", posts.MASTODON_LIMIT, posts.mastodon_length),
                                    ("bluesky", posts.BLUESKY_LIMIT, len)):
        assert not publish_study.sane(said[platform], limit, length, A.MARKER)
        assert not entries.ADDRESS.search(said[platform])


def test_no_second_post_and_the_workflow_is_not_scheduled():
    one = A.Announcement()
    assert one.NO_LINKS is True and one.SKIP == () and one.POLL == ()
    flow = (ROOT / ".github" / "workflows" / "announce-youtube.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch" in flow and "schedule" not in flow and "DIRECTORY_POST" in flow


def test_a_dry_run_sends_nothing(tmp_path):
    lines, sent = [], []
    publish_study.say(None, live=False, study=A.Announcement(), store=tmp_path / "posts.json",
                      out=lines.append, send=lambda *a, **k: sent.append(a) or (200, "{}"),
                      up=lambda url: True)
    assert not sent and all(p in "\n".join(lines) for p in ("telegram", "mastodon", "devto", "bluesky"))
