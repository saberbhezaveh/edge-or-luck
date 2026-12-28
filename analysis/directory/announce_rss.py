"""One announcement, once: the RSS feed, on Telegram, Mastodon and Bluesky.

    python -m analysis.directory.announce_rss

Run by hand by the workflow `announce-rss`. The words are fixed here. What has been said is never said twice
(`posts.json`), and nothing goes out unless `DIRECTORY_POST` is `live`."""
import sys
from typing import Mapping

from analysis.directory import post, publish_study

ID = "announce-rss"
MARKER = "RSS"
FEED = "https://qoirot.com/forecasts.xml"
LINE = ("NEW: an RSS feed.\nEvery QOIROT forecast, result and study, in your own reader. No account needed.\n"
        + FEED)


class Announcement:
    ID = ID
    MARKER = MARKER
    POLL = ()
    SKIP = ("devto",)
    NO_LINKS = True
    BLUESKY_LINKS = ((FEED, FEED),)

    def article_url(self) -> str:
        return FEED

    def texts(self, result=None) -> Mapping:
        return {"bluesky": LINE, "mastodon": LINE, "telegram": LINE, "devto": ("RSS", LINE)}


def main(argv=None) -> int:
    got = publish_study.say(None, live=post.is_live(), study=Announcement())
    return 1 if publish_study.page_missing(got) else 0


if __name__ == "__main__":
    sys.exit(main())
