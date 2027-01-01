"""Say a one-off study on the four platforms, once.

    python -m analysis.directory.publish_study form4

The same order, the same retries and the same linking as a run
(`publish.py`), with the words of `studies.py`. Nothing is posted unless
`DIRECTORY_POST` is `live`, and not unless the study's page is already up: a
post that links to a page that does not exist is worse than no post.
"""
import datetime as dt
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Callable, List, Mapping

from analysis.directory import (bulkstudy, calibstudy, coinflip, econstudy, entries, gasstudy, links,
                                post, pollstudy, posts, publish, studies, voices)

#: The studies that can be said, by the name the workflow gives.
STUDIES = {"form4": studies, "coin-flip": coinflip,
           "hyperliquid-bulk": bulkstudy,
           "polymarket-calibration": calibstudy, "polls-miss": pollstudy,
           "econ-direction": econstudy, "gas-storage": gasstudy}


RETRY_WAITS = (30, 90, 240)                       # seconds, inside the same run, for a platform that is down for a moment
RETRY_PLATFORMS = ("mastodon", "bluesky", "devto")    # not Telegram: its picture would be sent twice


def transient(detail) -> bool:
    """A failure that is the platform's or the network's, not ours (a text it refuses would fail again)."""
    low = str(detail).lower()
    return any(w in low for w in ("status 5", "status 429", "urlerror", "timed out", "timeout", "connection",
                                  "reset by peer", "remote end closed", "temporarily"))


PAGE_WAITS = 10
PAGE_WAIT_SECONDS = 30


def page_is_up(address: str, opener: Callable = urllib.request.urlopen) -> bool:
    request = urllib.request.Request(address, headers={
        "User-Agent": post.USER_AGENT})
    try:
        with opener(request, timeout=30) as reply:
            return reply.status == 200
    except Exception:                               # noqa: BLE001
        return False


def page_missing(got) -> bool:
    """True when `say` said nothing because the page never came up (so the run can go red and he is told)."""
    return any(g.get("detail") == "page not up" for g in (got or []))


def sane(text: str, limit: int, length: Callable = len,
         marker: str = "SEC Form 4") -> List[str]:
    wrong = []
    if entries.ADDRESS.search(text):
        wrong.append("the text contains something shaped like an address")
    if marker not in text:
        wrong.append("the text does not say where the data comes from")
    if length(text) > limit:
        wrong.append("the text is {} characters and the limit is {}".format(
            length(text), limit))
    return wrong


def earlier_urls(study, held: Mapping, platform: str) -> list:
    """(label, address) of the earlier parts of the same series, as said on this
    platform. A part that was not said there (or not yet) is left out."""
    out = []
    for label, run_id in getattr(study, "EARLIER", ()):
        url = links.record(held, run_id, platform).get("url")
        if url:
            out.append((label, url))
    return out


def with_earlier(study, held: Mapping, said: Mapping) -> tuple:
    """The texts with the earlier parts of the series named, only where they
    fit: a text never grows past its platform's limit, and a post is never held
    back for want of room. Returns (texts, markdown, bluesky links)."""
    said = dict(said)
    title, markdown = said["devto"]
    mine = earlier_urls(study, held, "telegram")
    if mine:
        said["telegram"] += "\n\nEarlier in this series:\n" + "\n".join(
            "{}: {}".format(a, b) for a, b in mine)
    mine = earlier_urls(study, held, "mastodon")
    if mine:
        new = said["mastodon"] + "\n\nEarlier in this series:\n" + "\n".join(
            "{}: {}".format(a, b) for a, b in mine)
        if posts.mastodon_length(new) <= posts.MASTODON_LIMIT:
            said["mastodon"] = new
    mine = earlier_urls(study, held, "devto")
    if mine and markdown:
        markdown += "\n\n---\n\nEarlier in this series: " + " · ".join(
            "[{}]({})".format(a, b) for a, b in mine)
    extra = earlier_urls(study, held, "bluesky")
    if extra:
        new = said["bluesky"] + "\n\n" + " · ".join(a for a, _ in extra)
        if len(new) <= posts.BLUESKY_LIMIT:
            said["bluesky"] = new
        else:
            extra = []
    said["devto"] = (title, markdown)
    return said, markdown, extra


def say(result: Mapping, *, live: bool, study=studies, environ: Mapping = None,
        send: post.Send = post._send, out: Callable = print,
        store: Path = None, sleep: Callable = time.sleep,
        now: Callable = lambda: dt.datetime.now(dt.timezone.utc),
        up: Callable = page_is_up) -> List[Mapping]:
    environ = os.environ if environ is None else environ
    run_id = study.ID
    held = links.load(store)
    said = study.texts(result)
    title = said["devto"][0]
    said, markdown, blue_links = with_earlier(study, held, said)
    blue_links = list(blue_links) + list(getattr(study, "BLUESKY_LINKS", ()))
    article = study.article_url()
    shown = not live or up(article)
    for _ in range(PAGE_WAITS):                      # a site just put up can take a minute to show
        if shown:
            break
        sleep(PAGE_WAIT_SECONDS)
        shown = up(article)
    if not shown:
        out("the study's page is not up at {}; nothing was said".format(article))
        return [{"platform": "all", "ok": False, "detail": "page not up"}]
    images, cover = [], ""
    if hasattr(study, "images"):           # the charts of a study that has them
        try:
            images = study.images(result)
            cover = study.cover_url() if images else ""
        except Exception as broke:          # noqa: BLE001
            out("no charts: {}".format(type(broke).__name__))
    results = []
    session = {}

    def bluesky_session():
        if not session:
            session.update(post.bluesky_session(environ, send))
        return session

    poll = tuple(getattr(study, "POLL", ()))
    skip = tuple(getattr(study, "SKIP", ()))
    jobs = {
        "telegram": (said["telegram"], posts.TELEGRAM_LIMIT, len,
                     lambda: post.telegram(said["telegram"], images, environ,
                                           send, poll=poll)),
        # Mastodon cannot carry a poll with pictures: a post with a poll
        # goes there without its picture (the poll is the post).
        "mastodon": (said["mastodon"], posts.MASTODON_LIMIT,
                     posts.mastodon_length,
                     lambda: post.mastodon(
                         said["mastodon"], [] if poll else images, environ,
                         send, sleep, key=run_id, poll=poll,
                         poll_hours=getattr(study, "POLL_HOURS", 72))),
        "devto": (markdown, posts.DEVTO_LIMIT, len,
                  lambda: post.devto(title, markdown, environ, send, cover)),
        "bluesky": (said["bluesky"], posts.BLUESKY_LIMIT, len,
                    lambda: publish._bluesky(bluesky_session(), said["bluesky"],
                                             article, images, send, now,
                                             blue_links)),
    }
    for platform in links.PLATFORMS:
        if platform in skip:
            continue
        text, limit, length, go = jobs[platform]
        have = links.record(held, run_id, platform)
        if have.get("id"):
            results.append({"platform": platform, "ok": True,
                            "detail": "already said"})
            continue
        if have.get("attempts", 0) >= publish.MAX_ATTEMPTS:
            results.append({"platform": platform, "ok": False,
                            "detail": "gave up"})
            continue
        wrong = sane(text, limit, length, study.MARKER)
        if wrong:
            results.append({"platform": platform, "ok": False,
                            "detail": "not sent: " + "; ".join(wrong)})
            continue
        if not live:
            out("DRY RUN, {} would say:\n{}\n".format(platform, text))
            results.append({"platform": platform, "ok": None,
                            "detail": "dry run"})
            continue
        got = go()
        for wait in RETRY_WAITS if platform in RETRY_PLATFORMS else ():     # the platform itself was down for a moment
            if got["ok"] is not False or not transient(got["detail"]):
                break
            out("{} said '{}'; trying again in {} seconds".format(platform, str(got["detail"])[:60], wait))
            sleep(wait)
            got = go()
        results.append({"platform": platform, "ok": got["ok"],
                        "detail": got["detail"]})
        if got["ok"] is None:
            continue
        if got["ok"]:
            links.put(held, run_id, platform, {
                "id": got["id"], "url": got.get("url"),
                "media": got.get("media", []), "text": text,
                "posted_at": now().isoformat(timespec="seconds"),
                "attempts": have.get("attempts", 0), "linked": False,
                "detail": "posted"})
        else:
            links.put(held, run_id, platform, {
                "attempts": have.get("attempts", 0) + 1,
                "detail": got["detail"], "linked": False})
        links.save(held, store)
    if (live and (not skip or getattr(study, "LINK_POSTS", False))
            and not getattr(study, "NO_LINKS", False)
            and publish._settled(held, run_id, environ)):
        results += publish._link({"id": run_id}, held, title, markdown, article,
                                 cover, environ, send, bluesky_session, now)
        links.save(held, store)
    for one in results:
        out("{:9s} {}".format(one["platform"], one["detail"]))
        if str(one["detail"]).startswith("not sent"):
            out("::error title={} was NOT posted::{}".format(
                one["platform"], one["detail"]))
    return results


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if len(argv) != 1 or argv[0] not in STUDIES:
        print("usage: python -m analysis.directory.publish_study "
              "{}".format("|".join(STUDIES)))
        return 2
    study = STUDIES[argv[0]]
    if study is calibstudy:                 # one edition per counted week
        state = study.load()
        if state is None:
            print("no week has been released; nothing was said")
            return 0
        for edition in study.editions(state):
            say(state, live=post.is_live(), study=edition)
        return 0
    result = study.load()
    if result is None:
        print("the study has not been run")
        return 1
    missing = page_missing(say(result, live=post.is_live(), study=study))
    if study is bulkstudy:                  # then one edition per month since
        for edition in study.editions():
            missing = page_missing(say(edition.result, live=post.is_live(), study=edition)) or missing
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
