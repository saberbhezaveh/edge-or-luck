"""Say the watch list's own post, as a reply under each run's post.

    python -m analysis.directory.publish_watch

For every due run (`watchpost.due`) whose own post has been said, put the
watch list's post under it: a reply in the same thread on Bluesky, Mastodon and
Telegram, and, on Dev.to, the one evergreen article edited in place. What has
been said is never said twice (`posts.json`). A dry run unless `DIRECTORY_POST`
is `live`.
"""
import datetime as dt
import os
import sys
import time
from pathlib import Path
from typing import Callable, List, Mapping

from analysis.directory import links, post, posts, publish, publish_study
from analysis.directory import watchpost

#: The platforms that reply under the run's post; Dev.to is the evergreen article.
THREADED = ("telegram", "mastodon", "bluesky")


def _evergreen(held: Mapping, venue_id: str) -> Mapping:
    """The Dev.to article already made for this list, if any: its id and
    address, taken from the first watch post that created it."""
    for run_id, said in (held.get("runs") or {}).items():
        if run_id.startswith("watch-{}-".format(venue_id)) and \
                said.get("devto", {}).get("id"):
            return said["devto"]
    return {}


def say(edition: watchpost.Edition, *, live: bool, environ: Mapping = None,
        send: post.Send = post._send, out: Callable = print,
        store: Path = None, sleep: Callable = time.sleep,
        now: Callable = lambda: dt.datetime.now(dt.timezone.utc)) -> List[Mapping]:
    environ = os.environ if environ is None else environ
    held = links.load(store)
    entry, venue, run_id = edition.entry, edition.venue, edition.ID
    said = edition.texts()
    title, markdown = said["devto"]
    results, session = [], {}

    def bluesky_session():
        if not session:
            session.update(post.bluesky_session(environ, send))
        return session

    try:
        images = edition.images()
    except Exception as broke:                      # noqa: BLE001
        out("no picture: {}".format(type(broke).__name__))
        images = []
    for platform in links.PLATFORMS:
        text = markdown if platform == "devto" else said[platform]
        limit = {"telegram": posts.TELEGRAM_LIMIT,
                 "mastodon": posts.MASTODON_LIMIT,
                 "devto": posts.DEVTO_LIMIT,
                 "bluesky": posts.BLUESKY_LIMIT}[platform]
        length = posts.mastodon_length if platform == "mastodon" else len
        have = links.record(held, run_id, platform)
        if have.get("id"):
            results.append({"platform": platform, "ok": True,
                            "detail": "already said"})
            continue
        if have.get("attempts", 0) >= publish.MAX_ATTEMPTS:
            results.append({"platform": platform, "ok": False,
                            "detail": "gave up"})
            continue
        wrong = publish_study.sane(text, limit, length, edition.MARKER)
        if wrong:
            results.append({"platform": platform, "ok": False,
                            "detail": "not sent: " + "; ".join(wrong)})
            continue
        main = links.record(held, entry["id"], platform)
        if platform in THREADED and not main.get("id"):
            results.append({"platform": platform, "ok": False,
                            "detail": "the run's own post is not said yet"})
            continue
        if not live:
            out("DRY RUN, {} would say:\n{}\n".format(platform, text))
            results.append({"platform": platform, "ok": None,
                            "detail": "dry run"})
            continue
        if platform == "telegram":
            got = post.telegram(text, images, environ, send,
                                reply_to=main["id"])
        elif platform == "mastodon":
            got = post.mastodon(text, images, environ, send, sleep,
                                key=run_id, reply_to=main["id"])
        elif platform == "bluesky":
            got = post.bluesky(
                bluesky_session(), text,
                [("The list", posts.traders_url(venue.stem)),
                 ("Method", watchpost._prereg())],
                images, post.bluesky_ref(main["id"]), send, now)
        else:
            old = _evergreen(held, venue.source)
            if old:
                got = post.devto_edit(old["id"], title, markdown, environ,
                                      send, edition.cover_url() if images else "")
                if got["ok"]:
                    got.update(id=old["id"], url=old.get("url"))
            else:
                got = post.devto(title, markdown, environ, send,
                                 edition.cover_url() if images else "")
        results.append({"platform": platform, "ok": got["ok"],
                        "detail": got["detail"]})
        if got["ok"] is None:
            continue
        if got["ok"]:
            links.put(held, run_id, platform, {
                "id": got["id"], "url": got.get("url"),
                "media": got.get("media", []), "text": text[:2000],
                "posted_at": now().isoformat(timespec="seconds"),
                "attempts": have.get("attempts", 0), "linked": True,
                "detail": "posted"})
        else:
            links.put(held, run_id, platform, {
                "attempts": have.get("attempts", 0) + 1,
                "detail": got["detail"], "linked": False})
        links.save(held, store)
    for one in results:
        out("{:9s} {}".format(one["platform"], one["detail"]))
        if str(one["detail"]).startswith("not sent"):
            out("::error title={} was NOT posted::{}".format(
                one["platform"], one["detail"]))
    return results


def main(argv=None) -> int:
    live = post.is_live()
    found = watchpost.editions()
    if not found:
        print("no run says the watch list's post yet")
        return 0
    for edition in found:
        say(edition, live=live)
    return 0


if __name__ == "__main__":
    sys.exit(main())
