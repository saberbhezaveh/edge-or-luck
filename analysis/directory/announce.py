"""One announcement, once: QARBEQ goes on as QOIROT, on the four platforms.

    python -m analysis.directory.announce

Run by hand by the workflow `announce`. The words are fixed here: two lines, the
new name and the address. What has been said is never said twice (`posts.json`),
no second post and nothing added to the posts, and nothing goes out unless
`DIRECTORY_POST` is `live`.
"""
import sys
from typing import Mapping

from analysis.directory import charts, post, posts, publish_study

ID = "announce-qoirot-2"
MARKER = "QOIROT"
SITE = "https://qoirot.com/"
LINE = "QARBEQ is now QOIROT.\nhttps://qoirot.com"
TITLE = "QARBEQ is now QOIROT"
ALT = "The QOIROT logo: the name in dark blue, with a thin gold curve under the Q."
PICTURE = charts.CHARTS / "announce-qoirot" / "chart.png"


class Announcement:
    ID = ID
    MARKER = MARKER
    POLL = ()
    SKIP = ()
    NO_LINKS = True            # no second post, nothing added to the posts
    BLUESKY_LINKS = (("https://qoirot.com", SITE),)

    def article_url(self) -> str:
        return SITE

    def cover_url(self) -> str:
        return "{}data/directory/charts/announce-qoirot/chart.png".format(posts.RAW)

    def images(self, result=None):
        return [("announce", PICTURE.read_bytes(), ALT)]

    def texts(self, result=None) -> Mapping:
        return {"bluesky": LINE, "mastodon": LINE, "telegram": LINE,
                "devto": (TITLE, LINE.replace("\n", "\n\n"))}


def main(argv=None) -> int:
    publish_study.say(None, live=post.is_live(), study=Announcement())
    return 0


if __name__ == "__main__":
    sys.exit(main())
