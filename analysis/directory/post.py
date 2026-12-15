"""Four places a run can be said: Bluesky, Mastodon, Dev.to, Telegram.

Standard library only, so the workflow installs nothing to post. Every secret
is read from the environment and never printed, logged or put in an error; a
platform whose secrets are not set is skipped, not failed.

POSTING IS OFF UNTIL IT IS TURNED ON. `DIRECTORY_POST=live` is the switch;
anything else is a dry run that prints what would have been sent. The
transport is injectable, and the tests use a fake one: **these four calls were
not run against the real services when they were written**, so the first live
run is a thing to watch, not to assume.

A failure on one platform never stops the others and never loses the run: the
entry is saved before anything is posted.
"""
import datetime as dt
import json
import os
import urllib.error
import urllib.request
from typing import Callable, List, Mapping, Optional, Tuple

from analysis.directory import posts

Send = Callable[[str, bytes, Mapping], Tuple[int, str]]

BLUESKY = "https://bsky.social/xrpc/"
DEVTO = "https://dev.to/api/articles"
TELEGRAM = "https://api.telegram.org/bot{token}/sendMessage"


def is_live(environ: Mapping = None) -> bool:
    environ = os.environ if environ is None else environ
    return environ.get("DIRECTORY_POST", "").strip().lower() == "live"


def _send(url: str, body: bytes, headers: Mapping) -> Tuple[int, str]:
    """One POST. Status and body come back, never an exception."""
    request = urllib.request.Request(url, data=body, method="POST",
                                     headers=dict(headers))
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return answer.status, answer.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as refused:
        try:
            return refused.code, refused.read().decode("utf-8", "replace")
        except Exception:                       # noqa: BLE001
            return refused.code, ""
    except Exception as broke:                  # noqa: BLE001
        return 0, type(broke).__name__


def _json(payload: Mapping) -> bytes:
    return json.dumps(payload).encode("utf-8")


def _result(platform: str, status: int, body: str) -> Mapping:
    # The body is kept short and is only ever the service's own answer.
    return {"platform": platform, "ok": 200 <= status < 300,
            "detail": "status {} {}".format(status, body[:160].replace("\n", " "))}


# --- Bluesky ---------------------------------------------------------------


def link_facet(text: str, link: str) -> Optional[Mapping]:
    """Byte offsets, in UTF-8, of the link inside the text -- so it is clickable."""
    start = text.find(link)
    if start < 0:
        return None
    before = len(text[:start].encode("utf-8"))
    return {"index": {"byteStart": before,
                      "byteEnd": before + len(link.encode("utf-8"))},
            "features": [{"$type": "app.bsky.richtext.facet#link", "uri": link}]}


def bluesky(text: str, environ: Mapping, send: Send = _send,
            now: Callable = lambda: dt.datetime.now(dt.timezone.utc)) -> Mapping:
    handle = environ.get("BLUESKY_HANDLE", "").strip()
    password = environ.get("BLUESKY_APP_PASSWORD", "").strip()
    if not (handle and password):
        return {"platform": "bluesky", "ok": None, "detail": "not configured"}
    status, body = send(BLUESKY + "com.atproto.server.createSession",
                        _json({"identifier": handle, "password": password}),
                        {"Content-Type": "application/json"})
    if status != 200:
        return _result("bluesky", status, "login refused")
    try:
        session = json.loads(body)
        token, did = session["accessJwt"], session["did"]
    except (ValueError, KeyError):
        return {"platform": "bluesky", "ok": False,
                "detail": "login answer had no token"}
    record = {"$type": "app.bsky.feed.post", "text": text,
              "createdAt": now().strftime("%Y-%m-%dT%H:%M:%S.000Z")}
    facet = link_facet(text, posts.url())
    if facet:
        record["facets"] = [facet]
    status, body = send(BLUESKY + "com.atproto.repo.createRecord",
                        _json({"repo": did, "collection": "app.bsky.feed.post",
                               "record": record}),
                        {"Content-Type": "application/json",
                         "Authorization": "Bearer " + token})
    return _result("bluesky", status, body)


# --- Mastodon --------------------------------------------------------------


def mastodon(text: str, environ: Mapping, send: Send = _send) -> Mapping:
    instance = environ.get("MASTODON_INSTANCE", "").strip().rstrip("/")
    token = environ.get("MASTODON_TOKEN", "").strip()
    if not (instance and token):
        return {"platform": "mastodon", "ok": None, "detail": "not configured"}
    if not instance.startswith("https://"):
        return {"platform": "mastodon", "ok": False,
                "detail": "MASTODON_INSTANCE must start with https://"}
    status, body = send(instance + "/api/v1/statuses", _json({"status": text}),
                        {"Content-Type": "application/json",
                         "Authorization": "Bearer " + token})
    return _result("mastodon", status, body)


# --- Dev.to ----------------------------------------------------------------


def devto(title: str, markdown: str, environ: Mapping,
          send: Send = _send) -> Mapping:
    key = environ.get("DEVTO_API_KEY", "").strip()
    if not key:
        return {"platform": "devto", "ok": None, "detail": "not configured"}
    article = {"title": title, "body_markdown": markdown, "published": True,
               "tags": ["trading", "statistics", "opensource", "python"]}
    status, body = send(DEVTO, _json({"article": article}),
                        {"Content-Type": "application/json", "api-key": key})
    return _result("devto", status, body)


# --- Telegram --------------------------------------------------------------


def telegram(text: str, environ: Mapping, send: Send = _send) -> Mapping:
    token = environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not (token and chat):
        return {"platform": "telegram", "ok": None, "detail": "not configured"}
    status, body = send(TELEGRAM.format(token=token),
                        _json({"chat_id": chat, "text": text,
                               "disable_web_page_preview": False}),
                        {"Content-Type": "application/json"})
    # The URL carries the token, so nothing about the URL is ever reported.
    return _result("telegram", status, body)


# --- the lot ----------------------------------------------------------------


def dispatch(entry: Mapping, live: bool, environ: Mapping = None,
             send: Send = _send, out: Callable = print) -> List[Mapping]:
    """Say one run everywhere it can be said. Returns what happened."""
    environ = os.environ if environ is None else environ
    text = posts.short(entry)
    title, article = posts.long(entry)
    jobs = [
        ("bluesky", text, posts.BLUESKY_LIMIT,
         lambda: bluesky(text, environ, send)),
        ("mastodon", text, posts.MASTODON_LIMIT,
         lambda: mastodon(text, environ, send)),
        ("telegram", text, posts.TELEGRAM_LIMIT,
         lambda: telegram(text, environ, send)),
        ("devto", article, 100000,
         lambda: devto(title, article, environ, send)),
    ]
    results = []
    for platform, body, limit, go in jobs:
        wrong = posts.sane(entry, body, limit)
        if wrong:
            results.append({"platform": platform, "ok": False,
                            "detail": "not sent: " + "; ".join(wrong)})
            continue
        if not live:
            out("DRY RUN, {} would say:\n{}\n".format(platform, body))
            results.append({"platform": platform, "ok": None,
                            "detail": "dry run"})
            continue
        results.append(go())
    for one in results:
        out("{:9s} {}".format(one["platform"], one["detail"]))
    return results
