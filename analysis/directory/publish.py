"""Say a run everywhere, link the saying together, and mend what failed.

For one run the order is Telegram, Mastodon, Dev.to, Bluesky. Bluesky is last
because it cannot be edited, so its reply is where the other three's addresses
can be put; the other three are then edited to name each other. If a platform
fails the others go on, the failure is written down, and **the next scheduled
run tries again** for the two most recent runs, at most three times in all,
with the same words. A run is never said twice on a platform that has it.

Nothing is posted unless `live`. A dry run prints what would be sent and
writes nothing.
"""
import datetime as dt
import os
import time
from pathlib import Path
from typing import Callable, List, Mapping, Optional, Sequence

from analysis.directory import charts, entries, links, post, posts, voices
from analysis.directory import traders as book

MAX_ATTEMPTS = 3
RECENT = 2


def configured(platform: str, environ: Mapping) -> bool:
    need = {"telegram": ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"),
            "mastodon": ("MASTODON_INSTANCE", "MASTODON_TOKEN"),
            "devto": ("DEVTO_API_KEY",),
            "bluesky": ("BLUESKY_HANDLE", "BLUESKY_APP_PASSWORD")}[platform]
    return all(environ.get(name, "").strip() for name in need)


def _images(entry: Mapping, runs: Sequence[Mapping], base: Path,
            out: Callable) -> List[post.Image]:
    """The two charts for a published run, drawn first if they are missing.
    If they cannot be drawn the run is still said, without them."""
    if entry["status"] != entries.PUBLISHED:
        return []
    try:
        made = charts.make(entry, runs, base=base)
        return [
            ("stages", made["stages"].read_bytes(), charts.alt_stages(entry)),
            ("trend", made["trend"].read_bytes(), charts.alt_trend(
                charts.trend_points(runs, upto=entry)))]
    except Exception as broke:                  # noqa: BLE001
        out("no charts for {}: {}".format(entry["id"], type(broke).__name__))
        return []


def _settled(held: Mapping, run_id: str, environ: Mapping) -> bool:
    """Every platform that is switched on has either said it or run out of
    tries. Only then are the posts linked, so a link is not added twice."""
    for platform in links.PLATFORMS:
        if not configured(platform, environ):
            continue
        have = links.record(held, run_id, platform)
        if not have.get("id") and have.get("attempts", 0) < MAX_ATTEMPTS:
            return False
    return True


def publish(entry: Mapping, runs: Sequence[Mapping], *, live: bool,
            environ: Mapping = None, send: post.Send = post._send,
            out: Callable = print, store: Path = None, base: Path = None,
            sleep: Callable = time.sleep,
            now: Callable = lambda: dt.datetime.now(dt.timezone.utc)
            ) -> List[Mapping]:
    environ = os.environ if environ is None else environ
    run_id = entry["id"]
    held = links.load(store)
    texts = voices.all_texts(entry, runs, book.load())
    title, markdown = texts["devto"]
    article = posts.article_url(entry)
    images = _images(entry, runs, base, out)
    cover = posts.image_url(entry, "stages") if images else ""
    results = []
    session = {}

    def bluesky_session():
        if not session:
            session.update(post.bluesky_session(environ, send))
        return session

    jobs = {
        "telegram": (texts["telegram"], posts.TELEGRAM_LIMIT, len,
                     lambda: post.telegram(texts["telegram"], images, environ,
                                           send)),
        "mastodon": (texts["mastodon"], posts.MASTODON_LIMIT,
                     posts.mastodon_length,
                     lambda: post.mastodon(texts["mastodon"], images, environ,
                                           send, sleep, key=run_id)),
        "devto": (markdown, posts.DEVTO_LIMIT, len,
                  lambda: post.devto(title, markdown, environ, send, cover)),
        "bluesky": (texts["bluesky"], posts.BLUESKY_LIMIT, len,
                    lambda: _bluesky(bluesky_session(), texts["bluesky"],
                                     article, images, send, now)),
    }
    for platform in links.PLATFORMS:
        text, limit, length, go = jobs[platform]
        have = links.record(held, run_id, platform)
        if have.get("id"):
            results.append({"platform": platform, "ok": True,
                            "detail": "already said"})
            continue
        if have.get("attempts", 0) >= MAX_ATTEMPTS:
            results.append({"platform": platform, "ok": False,
                            "detail": "gave up after {} tries".format(
                                MAX_ATTEMPTS)})
            continue
        wrong = posts.sane(entry, text, limit, length)
        if wrong:
            results.append({"platform": platform, "ok": False,
                            "detail": "not sent: " + "; ".join(wrong)})
            continue
        if not live:
            out("DRY RUN, {} would say ({} picture{}):\n{}\n".format(
                platform, len(images), "" if len(images) == 1 else "s", text))
            results.append({"platform": platform, "ok": None,
                            "detail": "dry run"})
            continue
        got = go()
        results.append({"platform": platform, "ok": got["ok"],
                        "detail": got["detail"]})
        if got["ok"] is None:
            continue                       # switched off: not an attempt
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

    if live and _settled(held, run_id, environ):
        results += _link(entry, held, title, markdown, article, cover,
                         environ, send, bluesky_session, now)
        links.save(held, store)
    for one in results:
        out("{:9s} {}".format(one["platform"], one["detail"]))
        if str(one["detail"]).startswith("not sent"):
            # A line GitHub shows on the run's page: the step stays green (a
            # retry would record the whole run again), but it is not silent.
            out("::error title={} was NOT posted::{}".format(
                one["platform"], one["detail"]))
    return results


def _bluesky(session: Mapping, text: str, article: str,
             images: Sequence[post.Image], send: post.Send,
             now: Callable, more: Sequence = ()) -> Mapping:
    if "result" in session:
        return session["result"]
    return post.bluesky(session, text, [(voices.BLUESKY_LABEL, article),
                         (voices.BLUESKY_CODE, posts.REPO)] + list(more),
                        images, None, send, now)


def _link(entry: Mapping, held: dict, title: str, markdown: str,
          article: str, cover: str, environ: Mapping, send: post.Send,
          bluesky_session: Callable, now: Callable) -> List[Mapping]:
    """Name the other posts in each post, once all of them exist. Best effort:
    the article lists every post whether or not this works."""
    run_id = entry["id"]
    urls = links.urls(held, run_id)
    results = []
    for platform in ("telegram", "mastodon", "devto"):
        have = links.record(held, run_id, platform)
        if not have.get("id") or have.get("linked"):
            continue
        if have.get("attempts", 0) >= MAX_ATTEMPTS:
            continue
        extra = voices.also_on(platform, urls)
        if not extra:
            have["linked"] = True
            links.put(held, run_id, platform, have)
            continue
        if platform == "devto":
            new = have["text"] + "\n\n---\n\n" + extra
            got = post.devto_edit(have["id"], title, new, environ, send, cover)
        elif platform == "mastodon":
            new = have["text"] + "\n\n" + extra
            if posts.mastodon_length(new) > posts.MASTODON_LIMIT:
                have["linked"] = True       # no room; the article lists them
                have["detail"] = "no room for the other links"
                links.put(held, run_id, platform, have)
                continue
            got = post.mastodon_edit(have["id"], new, have.get("media", []),
                                     environ, send)
        else:
            new = have["text"] + "\n\n" + extra
            got = post.telegram_edit(have["id"], new, environ, send)
        results.append({"platform": platform + " links", "ok": got["ok"],
                        "detail": got["detail"]})
        if got["ok"]:
            have.update(text=new, linked=True, detail="posted and linked")
        else:
            have["attempts"] = have.get("attempts", 0) + 1
            have["detail"] = got["detail"]
        links.put(held, run_id, platform, have)

    have = links.record(held, run_id, "bluesky")
    if have.get("id") and not have.get("linked") \
            and have.get("attempts", 0) < MAX_ATTEMPTS:
        session = bluesky_session()
        text, pieces = voices.bluesky_reply(urls, article)
        if "result" in session:
            got = session["result"]
        else:
            got = post.bluesky(session, text, pieces, (),
                               post.bluesky_ref(have["id"]), send, now)
        results.append({"platform": "bluesky links", "ok": got["ok"],
                        "detail": got["detail"]})
        if got["ok"]:
            have.update(linked=True, detail="posted and linked")
        else:
            have["attempts"] = have.get("attempts", 0) + 1
            have["detail"] = got["detail"]
        links.put(held, run_id, "bluesky", have)
    return results


def catch_up(runs: Sequence[Mapping], *, live: bool, **how) -> int:
    """Publish the most recent sayable runs, oldest first. Each skips what it
    has already said, so this is also the retry."""
    sayable = [one for one in sorted(runs, key=lambda one: one["opened_at"])
               if one["status"] in (entries.PUBLISHED,
                                    entries.PIPELINE_FAILED)]
    if not sayable:
        (how.get("out") or print)("nothing recorded yet, nothing to say")
        return 0
    for entry in sayable[-RECENT:]:
        publish(entry, runs, live=live, **how)
    return 0
