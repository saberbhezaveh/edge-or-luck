"""The RSS announcement: said once, on three platforms, nothing added."""
from pathlib import Path

from analysis.directory import announce_rss as A, entries, posts, publish_study

ROOT = Path(__file__).resolve().parents[1]


def test_the_words_and_the_address():
    said = A.Announcement().texts()
    for platform in ("telegram", "mastodon", "bluesky"):
        assert said[platform].startswith("NEW: an RSS feed.") and said[platform].endswith("https://qoirot.com/forecasts.xml")
    assert A.Announcement().article_url() == "https://qoirot.com/forecasts.xml"


def test_every_text_fits():
    said = A.Announcement().texts()
    for platform, limit, length in (("telegram", posts.TELEGRAM_LIMIT, len),
                                    ("mastodon", posts.MASTODON_LIMIT, posts.mastodon_length),
                                    ("bluesky", posts.BLUESKY_LIMIT, len)):
        assert not publish_study.sane(said[platform], limit, length, A.MARKER)
        assert not entries.ADDRESS.search(said[platform])


def test_three_platforms_nothing_added_and_by_hand():
    one = A.Announcement()
    assert one.SKIP == ("devto",) and one.NO_LINKS is True and one.POLL == () and one.ID == "announce-rss"
    flow = (ROOT / ".github" / "workflows" / "announce-rss.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch" in flow and "schedule" not in flow and "analysis.directory.announce_rss" in flow
    assert "test_announce_rss.py" in flow


def test_the_site_points_every_page_at_the_feed(tmp_path):
    from analysis.directory import home
    (tmp_path / "a.html").write_text("<html><head><title>x</title></head><body><p>hi</p></body></html>")
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "b.html").write_text("<html><head><title>y</title><style>x{}</style></head><body></body></html>")
    home.add_feed_link(tmp_path)
    home.add_feed_link(tmp_path)                                 # twice changes nothing
    for p in (tmp_path / "a.html", tmp_path / "d" / "b.html"):
        t = p.read_text()
        assert t.count('type="application/rss+xml"') == 1
        assert 'href="https://qoirot.com/forecasts.xml"' in t and t.index("rss+xml") < t.index("</head>")
