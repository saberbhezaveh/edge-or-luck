"""One job, once: the Telegram address in already-posted words changed.

The Telegram channel was renamed, so the old address (t.me/QARBEQ/...) inside
earlier Mastodon posts and Dev.to articles no longer works. The words held in
`data/directory/posts.json` already carry the new address; this puts them on
the live posts. A post that already shows no old address is left alone, so
running it twice changes nothing. Bluesky cannot be edited, so it is skipped.
"""
import json
import os
import re
import time
import urllib.request
from typing import Callable, Mapping

from analysis.directory import links, post

OLD = re.compile(r"t\.me/QARBEQ", re.IGNORECASE)
NEW = "t.me/qoirot_research"


def _get(url: str) -> dict:
    try:
        request = urllib.request.Request(url, headers={"User-Agent": post.USER_AGENT})
        with urllib.request.urlopen(request, timeout=60) as answer:
            return json.loads(answer.read().decode("utf-8", "replace"))
    except Exception:                           # noqa: BLE001
        return {}


def run(environ: Mapping = None, out: Callable = print, sleep: Callable = time.sleep,
        live: bool = None) -> int:
    environ = os.environ if environ is None else environ
    live = post.is_live(environ) if live is None else live
    held = links.load()
    done = bad = 0
    instance = environ.get("MASTODON_INSTANCE", "").strip().rstrip("/")
    for run_id, run in sorted(held["runs"].items()):
        for platform in ("mastodon", "devto"):
            have = run.get(platform) or {}
            if not have.get("id") or NEW not in have.get("text", "") or OLD.search(have["text"]):
                continue
            if platform == "mastodon":
                now = _get("{}/api/v1/statuses/{}".format(instance, have["id"]))
                if not now:
                    out("{} mastodon: cannot read it, skipped".format(run_id)); bad += 1; continue
                if not OLD.search(now.get("content", "")):
                    out("{} mastodon: already right".format(run_id)); continue
                if not live:
                    out("{} mastodon: DRY RUN would edit".format(run_id)); continue
                got = post.mastodon_edit(have["id"], have["text"], have.get("media", []), environ)
            else:
                now = _get("https://dev.to/api/articles/{}".format(have["id"]))
                if not now:
                    out("{} devto: cannot read it, skipped".format(run_id)); bad += 1; continue
                if not OLD.search(now.get("body_markdown", "")):
                    out("{} devto: already right".format(run_id)); continue
                if not live:
                    out("{} devto: DRY RUN would edit".format(run_id)); continue
                got = post.devto_edit(have["id"], now["title"], have["text"], environ,
                                      cover=now.get("cover_image") or "")
                sleep(5)
            out("{} {}: {}".format(run_id, platform, got["detail"]))
            if got["ok"]:
                done += 1
            else:
                bad += 1
    out("edited {}, failed or skipped {}".format(done, bad))
    return bad


if __name__ == "__main__":
    raise SystemExit(0 if run() == 0 else 1)
