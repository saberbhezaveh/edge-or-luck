"""One announcement, once: QARBEQ goes on as QOIROT, on the four platforms.

    python -m analysis.directory.announce

Run by hand by the workflow `announce`. The words are fixed here; what has been
said is never said twice (`posts.json`), and nothing goes out unless
`DIRECTORY_POST` is `live`. It says a new name and an address, nothing else.
"""
import datetime as dt
import sys
from typing import Mapping

from analysis.directory import charts, post, posts, publish_study, voices

ID = "announce-qoirot"
MARKER = "public records"
SITE = "https://qoirot.com/"
TITLE = "QARBEQ is now QOIROT"
ALT = "The QOIROT logo: the name in dark blue, with a thin gold curve under the Q."
PICTURE = charts.CHARTS / "announce-qoirot" / "chart.png"

BODY = ("QARBEQ is now QOIROT.\n\nSame work, new name: weekly inspections of "
        "public records, and the questions they raise. Counts only: no names, "
        "no addresses, no advice.\n\nOld links keep working.")


TEST_TITLE = "Test post, please ignore"
TEST_BODY = ("This is a test post. Please ignore it.\n\nQOIROT: weekly "
             "inspections of public records, counts only.")


class Announcement:
    MARKER = MARKER
    POLL = ()
    SKIP = ()

    def __init__(self, test: bool = False, now: dt.datetime = None):
        self.test = test
        stamp = (now or dt.datetime.now(dt.timezone.utc)).strftime("%Y%m%dT%H%M")
        self.ID = "announce-test-" + stamp if test else ID

    def article_url(self) -> str:
        return SITE

    def cover_url(self) -> str:
        return "{}data/directory/charts/announce-qoirot/chart.png".format(posts.RAW)

    def images(self, result=None):
        return [("announce", PICTURE.read_bytes(), ALT)]

    def texts(self, result=None) -> Mapping:
        if self.test:
            return {
                "bluesky": "{}\n\n{} \u00b7 {}".format(
                    "Test post, please ignore. QOIROT: weekly inspections of "
                    "public records.", voices.BLUESKY_LABEL, voices.BLUESKY_CODE),
                "mastodon": "{}\n\n{}".format(TEST_BODY, SITE),
                "telegram": "{}\n\n{}".format(TEST_BODY, SITE),
                "devto": (TEST_TITLE, "{}\n\n- The site: {}\n".format(
                    TEST_BODY, SITE)),
            }
        short = ("QARBEQ is now QOIROT. Same work, new name: weekly inspections "
                 "of public records, no names, no advice. Old links keep "
                 "working.\n\n{} \u00b7 {}").format(voices.BLUESKY_LABEL,
                                                    voices.BLUESKY_CODE)
        return {
            "bluesky": short,
            "mastodon": "{}\n\n{}\n\n#OpenData".format(BODY, SITE),
            "telegram": "{}\n\n{}".format(BODY, SITE),
            "devto": (TITLE, "{}\n\n- The site: {}\n- The code: {}\n".format(
                BODY, SITE, posts.REPO)),
        }


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    publish_study.say(None, live=post.is_live(),
                      study=Announcement(test="--test" in argv))
    return 0


if __name__ == "__main__":
    sys.exit(main())
