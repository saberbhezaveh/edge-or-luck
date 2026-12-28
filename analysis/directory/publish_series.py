"""Say the posts of the series that are due today, on the four platforms.

    python -m analysis.directory.publish_series

Run on Mondays and Thursdays by the workflow `series`, after the counts by
topic exist. A post goes out on its day, or up to three days later, never after;
what has been said is never said twice (`posts.json`). A dry run unless
`DIRECTORY_POST` is `live`. Nobody is asked: the plan fixed every word and every
condition beforehand (`docs/preregistration-series.md`); a post that cannot be
said as the plan says is held and not posted.
"""
import datetime as dt
import sys

from analysis.directory import post, publish_study, seriesqueue


def main(argv=None) -> int:
    today = dt.datetime.now(dt.timezone.utc).date()
    found = seriesqueue.due(today)
    if not found:
        print("no post of the series is due today")
        return 0
    missing = 0
    for one in found:
        print("{}: due".format(one.ID))
        if publish_study.page_missing(publish_study.say(None, live=post.is_live(), study=one)):
            missing += 1
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
