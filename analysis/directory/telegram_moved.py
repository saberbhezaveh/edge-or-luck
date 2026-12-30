"""One Bluesky post, once: the Telegram channel moved to t.me/qoirot_research.

Bluesky posts cannot be edited, so the old Telegram address inside earlier
posts stays wrong; this says so. It is not said twice: the account's own
recent posts are read first. Nothing is posted unless DIRECTORY_POST is `live`.
"""
import json
import os
import urllib.parse
from typing import Callable, Mapping

from analysis.directory import post

TEXT = ("Telegram update: our channel is now t.me/qoirot_research.\n"
        "Older QOIROT posts that link to t.me/QARBEQ no longer work, and Bluesky "
        "posts can't be edited. Please use t.me/qoirot_research instead.")
LABEL = "t.me/qoirot_research"
LINK = "https://t.me/qoirot_research"
MARK = "Telegram update: our channel is now"


def _already(handle: str, send: Callable) -> bool:
    url = ("https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor="
           + urllib.parse.quote(handle) + "&limit=50")
    status, body = send(url, None, {}, "GET")
    if status != 200:
        raise RuntimeError("cannot read the feed (status {})".format(status))
    return MARK in body


def run(environ: Mapping = None, send: Callable = post._send, out: Callable = print,
        live: bool = None) -> int:
    environ = os.environ if environ is None else environ
    live = post.is_live(environ) if live is None else live
    if not live:
        out("DRY RUN, Bluesky would say:\n" + TEXT)
        return 0
    session = post.bluesky_session(environ, send)
    if "result" in session:
        out("bluesky: " + session["result"]["detail"])
        return 1
    if _already(session["handle"], send):
        out("bluesky: already said")
        return 0
    got = post.bluesky(session, TEXT, [(LABEL, LINK)], (), None, send)
    out("bluesky: {}".format(got["detail"]))
    return 0 if got["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(run())
