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
