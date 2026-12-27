"""The announcement: a new name and an address, on four platforms, once."""
from pathlib import Path

from analysis.directory import announce as A, entries, posts, publish_study

ROOT = Path(__file__).resolve().parents[1]


def test_every_text_fits_its_platform_and_says_the_name_and_the_address():
    said = A.Announcement().texts()
    limits = {"telegram": (posts.TELEGRAM_LIMIT, len),
              "mastodon": (posts.MASTODON_LIMIT, posts.mastodon_length),
              "bluesky": (posts.BLUESKY_LIMIT, len)}
    for platform, (limit, length) in limits.items():
        text = said[platform]
        assert length(text) <= limit and "QOIROT" in text and "QARBEQ" in text
        assert not publish_study.sane(text, limit, length, A.MARKER)
    assert "https://qoirot.com/" in said["telegram"] + said["mastodon"]
    title, body = said["devto"]
    assert "QOIROT" in title and "https://qoirot.com/" in body
    assert A.Announcement().article_url() == "https://qoirot.com/"


def test_it_says_nothing_but_the_name_and_the_site():
    for text in list(A.Announcement().texts().values())[:3]:
        low = text.lower()
        assert not entries.ADDRESS.search(text)
        for word in ("visa", "student", "houston", "profit", "buy", "sell"):
            assert word not in low


def test_the_picture_is_there_and_the_workflow_is_by_hand():
    assert A.PICTURE.exists() and A.PICTURE.stat().st_size > 5000
    assert A.Announcement().images()[0][1][:4] == b"\x89PNG"
    flow = (ROOT / ".github" / "workflows" / "announce.yml").read_text(
        encoding="utf-8")
    assert "workflow_dispatch" in flow and "schedule" not in flow
    assert "DIRECTORY_POST" in flow and "tests/test_announce.py" in flow


def test_a_dry_run_says_all_four_and_sends_nothing(tmp_path):
    lines, sent = [], []
    publish_study.say(None, live=False, study=A.Announcement(),
                      store=tmp_path / "posts.json", out=lines.append,
                      send=lambda *a, **k: sent.append(a) or (200, "{}"),
                      up=lambda url: True)
    text = "\n".join(lines)
    for platform in ("telegram", "mastodon", "devto", "bluesky"):
        assert platform in text
    assert not sent


def test_a_test_post_has_its_own_name_each_time_and_says_it_is_a_test():
    import datetime as dt
    a = A.Announcement(test=True, now=dt.datetime(2026, 12, 27, 3, 5,
                                                  tzinfo=dt.timezone.utc))
    b = A.Announcement(test=True, now=dt.datetime(2026, 12, 27, 3, 6,
                                                  tzinfo=dt.timezone.utc))
    assert a.ID == "announce-test-20261227T0305" and a.ID != b.ID
    assert A.Announcement().ID == "announce-qoirot"
    said = a.texts()
    for platform in ("telegram", "mastodon", "bluesky"):
        text = said[platform]
        assert "test" in text.lower() and "ignore" in text.lower()
        assert not publish_study.sane(text, 300, len, A.MARKER)
    assert "Test post" in said["devto"][0]
    flow = (ROOT / ".github" / "workflows" / "announce.yml").read_text(
        encoding="utf-8")
    assert "inputs.test" in flow and "--test" in flow
