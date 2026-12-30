"""One announcement, once: the YouTube channel, on Telegram, Mastodon, Bluesky and Dev.to.

    python -m analysis.directory.announce_youtube

Run by the workflow `announce-youtube`. The words are fixed here. What has been said is never
said twice (`posts.json`), and nothing goes out unless `DIRECTORY_POST` is `live`."""
import sys
from typing import Mapping

from analysis.directory import post, publish_study

ID = "announce-youtube"
MARKER = "QOIROT"
CHANNEL = "https://www.youtube.com/@qoirot"
LINE = ("QOIROT is now on YouTube: " + CHANNEL + "\n"
        "Short videos on each study and forecast, with the numbers and the method. "
        "The host is an AI-generated character. Not financial advice.")
TITLE = "QOIROT is on YouTube"


class Announcement:
    ID = ID
    MARKER = MARKER
    POLL = ()
    SKIP = ()
    NO_LINKS = True
    BLUESKY_LINKS = ((CHANNEL, CHANNEL),)

    def article_url(self) -> str:
        return CHANNEL

    def texts(self, result=None) -> Mapping:
        return {"bluesky": LINE, "mastodon": LINE, "telegram": LINE,
                "devto": (TITLE, LINE.replace("\n", "\n\n"))}


def main(argv=None) -> int:
    got = publish_study.say(None, live=post.is_live(), study=Announcement())
    return 1 if publish_study.page_missing(got) else 0


if __name__ == "__main__":
    sys.exit(main())
