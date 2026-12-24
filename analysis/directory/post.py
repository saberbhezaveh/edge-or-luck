"""Four places a run can be said: Bluesky, Mastodon, Telegram, Dev.to.

Standard library only, so the workflow installs nothing to post. Every secret
is read from the environment and never printed, logged or put in an error; a
platform whose secrets are not set is skipped, not failed.

This module knows how to put one post on one platform, with its pictures, and
how to change it afterwards. What to say, in what order, and what to do when a
platform fails is `publish.py`. The transport is injectable and the tests use a
fake one: **none of these calls was run against a real service when they were
written**, so the first live run is a thing to watch, not to assume. The
shapes follow each platform's own documentation as it was read, and a
platform that has changed will answer with a status code that lands in
`detail`.

POSTING IS OFF UNTIL IT IS TURNED ON. `DIRECTORY_POST=live` is the switch.
"""
import datetime as dt
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from typing import Callable, List, Mapping, Optional, Sequence, Tuple

#: (name, bytes, description). A chart, as it is handed to a platform.
Image = Tuple[str, bytes, str]
#: send(url, body, headers, method) -> (status, text). Never raises.
Send = Callable[..., Tuple[int, str]]

BLUESKY = "https://bsky.social/xrpc/"
DEVTO = "https://dev.to/api/articles"
TELEGRAM = "https://api.telegram.org/bot{token}/{method}"
DEVTO_TAGS = ["trading", "statistics", "opensource", "python"]
_DEVTO_HEADERS = {"Content-Type": "application/json",
                  "Accept": "application/vnd.forem.api-v1+json"}


def is_live(environ: Mapping = None) -> bool:
    environ = os.environ if environ is None else environ
    return environ.get("DIRECTORY_POST", "").strip().lower() == "live"


#: Who is asking. Some services (Dev.to among them) answer 403 to the stock
#: Python client string, and a request should say who it is anyway.
USER_AGENT = "qarbeq-directory/1.0 (+https://github.com/saberbhezaveh/edge-or-luck)"


def _send(url: str, body: Optional[bytes], headers: Mapping,
          method: str = "POST") -> Tuple[int, str]:
    """One request. Status and body come back, never an exception, and never
    the address, which can carry a token."""
    held = {"User-Agent": USER_AGENT}
    held.update(dict(headers))
    request = urllib.request.Request(url, data=body, method=method,
                                     headers=held)
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            return answer.status, answer.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as refused:
        try:
            return refused.code, refused.read().decode("utf-8", "replace")
        except Exception:                       # noqa: BLE001
            return refused.code, ""
    except Exception as broke:                  # noqa: BLE001
        return 0, type(broke).__name__


def _json(payload) -> bytes:
    return json.dumps(payload).encode("utf-8")


def multipart(fields: Mapping[str, str],
              files: Sequence[Tuple[str, str, str, bytes]]
              ) -> Tuple[bytes, str]:
    """(body, content type) for a form with files. `files` is
    (field name, file name, mime type, bytes)."""
    boundary = "----directory" + uuid.uuid4().hex
    out = []
    for name, value in fields.items():
        out.append("--{}\r\nContent-Disposition: form-data; name=\"{}\"\r\n\r\n"
                   "{}\r\n".format(boundary, name, value).encode("utf-8"))
    for name, filename, mime, data in files:
        out.append(("--{}\r\nContent-Disposition: form-data; name=\"{}\"; "
                    "filename=\"{}\"\r\nContent-Type: {}\r\n\r\n".format(
                        boundary, name, filename, mime)).encode("utf-8")
                   + data + b"\r\n")
    out.append("--{}--\r\n".format(boundary).encode("utf-8"))
    return b"".join(out), "multipart/form-data; boundary=" + boundary


def _result(platform: str, status: int, body: str, **more) -> Mapping:
    # The body is kept short and is only ever the service's own answer.
    out = {"platform": platform, "ok": 200 <= status < 300,
           "detail": "status {} {}".format(status, body[:160].replace("\n", " "))}
    out.update(more)
    return out


def _skipped(platform: str) -> Mapping:
    return {"platform": platform, "ok": None, "detail": "not configured"}


def _failed(platform: str, detail: str) -> Mapping:
    return {"platform": platform, "ok": False, "detail": detail}


# --- Bluesky -----------------------------------------------------------------


def link_facet(text: str, label: str, link: str) -> Optional[Mapping]:
    """Byte offsets, in UTF-8, of `label` inside the text, so the label is a
    clickable link to `link`. The last occurrence is the one used, because the
    label is the last thing said."""
    start = text.rfind(label)
    if start < 0:
        return None
    before = len(text[:start].encode("utf-8"))
    return {"index": {"byteStart": before,
                      "byteEnd": before + len(label.encode("utf-8"))},
            "features": [{"$type": "app.bsky.richtext.facet#link",
                          "uri": link}]}


def bluesky_session(environ: Mapping, send: Send = _send) -> Mapping:
    """{'token','did','handle'} or {'result': <why not>}."""
    handle = environ.get("BLUESKY_HANDLE", "").strip()
    password = environ.get("BLUESKY_APP_PASSWORD", "").strip()
    if not (handle and password):
        return {"result": _skipped("bluesky")}
    status, body = send(BLUESKY + "com.atproto.server.createSession",
                        _json({"identifier": handle, "password": password}),
                        {"Content-Type": "application/json"}, "POST")
    if status != 200:
        return {"result": _result("bluesky", status, "login refused")}
    try:
        session = json.loads(body)
        return {"token": session["accessJwt"], "did": session["did"],
                "handle": handle}
    except (ValueError, KeyError):
        return {"result": _failed("bluesky", "login answer had no token")}


def bluesky(session: Mapping, text: str, links: Sequence[Tuple[str, str]] = (),
            images: Sequence[Image] = (), reply_to: Mapping = None,
            send: Send = _send,
            now: Callable = lambda: dt.datetime.now(dt.timezone.utc)
            ) -> Mapping:
    """One post, or one reply. `links` are (label, address): each label inside
    the text becomes a link. At most four images."""
    auth = {"Authorization": "Bearer " + session["token"]}
    record = {"$type": "app.bsky.feed.post", "text": text,
              "createdAt": now().strftime("%Y-%m-%dT%H:%M:%S.000Z")}
    facets = [one for one in (link_facet(text, label, link)
                              for label, link in links) if one]
    if facets:
        record["facets"] = facets
    blobs = []
    for name, data, alt in list(images)[:4]:
        status, body = send(BLUESKY + "com.atproto.repo.uploadBlob", data,
                            dict(auth, **{"Content-Type": "image/png"}), "POST")
        if status != 200:
            return _result("bluesky", status, "picture refused")
        try:
            blobs.append({"alt": alt, "image": json.loads(body)["blob"]})
        except (ValueError, KeyError):
            return _failed("bluesky", "picture answer had no blob")
    if blobs:
        record["embed"] = {"$type": "app.bsky.embed.images", "images": blobs}
    if reply_to:
        record["reply"] = {"root": reply_to, "parent": reply_to}
    status, body = send(BLUESKY + "com.atproto.repo.createRecord",
                        _json({"repo": session["did"],
                               "collection": "app.bsky.feed.post",
                               "record": record}),
                        dict(auth, **{"Content-Type": "application/json"}),
                        "POST")
    out = _result("bluesky", status, body)
    if out["ok"]:
        try:
            made = json.loads(body)
            out["id"] = "{}|{}".format(made["uri"], made["cid"])
            out["url"] = "https://bsky.app/profile/{}/post/{}".format(
                session["handle"], made["uri"].rsplit("/", 1)[-1])
        except (ValueError, KeyError):
            out["ok"] = False
            out["detail"] += " (answer had no uri)"
    return out


def bluesky_ref(identifier: str) -> Mapping:
    """The {uri, cid} a reply points at, from the id that was saved."""
    uri, cid = identifier.split("|", 1)
    return {"uri": uri, "cid": cid}


# --- Mastodon ----------------------------------------------------------------


def _mastodon(environ: Mapping) -> Optional[Tuple[str, str]]:
    instance = environ.get("MASTODON_INSTANCE", "").strip().rstrip("/")
    token = environ.get("MASTODON_TOKEN", "").strip()
    return (instance, token) if instance and token else None


def mastodon(text: str, images: Sequence[Image], environ: Mapping,
             send: Send = _send, sleep: Callable = time.sleep,
             key: str = "", reply_to: str = "",
             poll: Sequence[str] = (), poll_hours: int = 72) -> Mapping:
    held = _mastodon(environ)
    if not held:
        return _skipped("mastodon")
    instance, token = held
    if not instance.startswith("https://"):
        return _failed("mastodon", "MASTODON_INSTANCE must start with https://")
    auth = {"Authorization": "Bearer " + token}
    media = []
    for name, data, alt in images:
        body, kind = multipart({"description": alt},
                               [("file", name + ".png", "image/png", data)])
        status, answer = send(instance + "/api/v2/media", body,
                              dict(auth, **{"Content-Type": kind}), "POST")
        if status not in (200, 202):
            return _result("mastodon", status, "picture refused")
        try:
            identifier = str(json.loads(answer)["id"])
        except (ValueError, KeyError):
            return _failed("mastodon", "picture answer had no id")
        for _ in range(10):                  # a picture may still be processing
            status, _ = send(instance + "/api/v1/media/" + identifier, None,
                             auth, "GET")
            if status == 200:
                break
            sleep(2)
        media.append(identifier)
    headers = dict(auth, **{"Content-Type": "application/json"})
    if key:
        headers["Idempotency-Key"] = key
    payload = {"status": text, "visibility": "public", "language": "en"}
    if reply_to:
        payload["in_reply_to_id"] = str(reply_to)
    if media:
        payload["media_ids"] = media
    elif poll:          # a status cannot carry a poll and pictures together
        payload["poll"] = {"options": list(poll), "multiple": False,
                           "expires_in": poll_hours * 3600}
    status, answer = send(instance + "/api/v1/statuses", _json(payload),
                          headers, "POST")
    out = _result("mastodon", status, answer)
    if out["ok"]:
        try:
            made = json.loads(answer)
            out["id"], out["url"], out["media"] = (
                str(made["id"]), made["url"], media)
        except (ValueError, KeyError):
            out["ok"] = False
            out["detail"] += " (answer had no id)"
    return out


def mastodon_edit(identifier: str, text: str, media: Sequence[str],
                  environ: Mapping, send: Send = _send) -> Mapping:
    held = _mastodon(environ)
    if not held:
        return _skipped("mastodon")
    instance, token = held
    payload = {"status": text, "language": "en"}
    if media:
        payload["media_ids"] = list(media)
    status, answer = send(instance + "/api/v1/statuses/" + identifier,
                          _json(payload),
                          {"Authorization": "Bearer " + token,
                           "Content-Type": "application/json"}, "PUT")
    return _result("mastodon", status, answer)


# --- Telegram ----------------------------------------------------------------


def _telegram(environ: Mapping) -> Optional[Tuple[str, str]]:
    token = environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = environ.get("TELEGRAM_CHAT_ID", "").strip()
    return (token, chat) if token and chat else None


def telegram(text: str, images: Sequence[Image], environ: Mapping,
             send: Send = _send, reply_to: str = "",
             poll: Sequence[str] = ()) -> Mapping:
    """The charts first, as one album, then the text. The text's message is
    the one that is kept, linked and edited."""
    held = _telegram(environ)
    if not held:
        return _skipped("telegram")
    token, chat = held

    def call(method: str, body: bytes, kind: str) -> Tuple[int, str]:
        return send(TELEGRAM.format(token=token, method=method), body,
                    {"Content-Type": kind}, "POST")

    pictures = list(images)[:10]
    if len(pictures) == 1:
        name, data, alt = pictures[0]
        fields = {"chat_id": chat, "caption": alt[:1000]}
        if reply_to:
            fields["reply_to_message_id"] = str(reply_to)
        body, kind = multipart(fields,
                               [("photo", name + ".png", "image/png", data)])
        status, answer = call("sendPhoto", body, kind)
        if not 200 <= status < 300:
            # The URL carries the token, so nothing about it is reported.
            return _result("telegram", status, "picture refused")
    elif pictures:
        media = [{"type": "photo", "media": "attach://" + name}
                 for name, _, _ in pictures]
        body, kind = multipart(
            {"chat_id": chat, "media": json.dumps(media)},
            [(name, name + ".png", "image/png", data)
             for name, data, _ in pictures])
        status, answer = call("sendMediaGroup", body, kind)
        if not 200 <= status < 300:
            return _result("telegram", status, "pictures refused")
    message = {"chat_id": chat, "text": text, "disable_web_page_preview": True}
    if reply_to:
        message["reply_to_message_id"] = int(reply_to)
    status, answer = call("sendMessage", _json(message), "application/json")
    out = _result("telegram", status, answer)
    if out["ok"]:
        try:
            number = json.loads(answer)["result"]["message_id"]
        except (ValueError, KeyError, TypeError):
            out["ok"] = False
            out["detail"] += " (answer had no message id)"
            return out
        out["id"] = str(number)
        # Only a public channel, named with @, has an address a reader can use.
        out["url"] = ("https://t.me/{}/{}".format(chat[1:], number)
                      if chat.startswith("@") else None)
        if poll:
            telegram_poll("Your guess?", poll, environ, send, reply_to=out["id"])
    return out


def telegram_edit(identifier: str, text: str, environ: Mapping,
                  send: Send = _send) -> Mapping:
    held = _telegram(environ)
    if not held:
        return _skipped("telegram")
    token, chat = held
    status, answer = send(
        TELEGRAM.format(token=token, method="editMessageText"),
        _json({"chat_id": chat, "message_id": int(identifier), "text": text,
               "disable_web_page_preview": True}),
        {"Content-Type": "application/json"}, "POST")
    return _result("telegram", status, answer)


# --- Dev.to ------------------------------------------------------------------


def _article(title: str, markdown: str, cover: str = "") -> Mapping:
    article = {"title": title, "body_markdown": markdown, "published": True,
               "tags": DEVTO_TAGS}
    if cover:
        article["main_image"] = cover
    return {"article": article}


def devto(title: str, markdown: str, environ: Mapping, send: Send = _send,
          cover: str = "") -> Mapping:
    key = environ.get("DEVTO_API_KEY", "").strip()
    if not key:
        return _skipped("devto")
    status, answer = send(DEVTO, _json(_article(title, markdown, cover)),
                          dict(_DEVTO_HEADERS, **{"api-key": key}), "POST")
    out = _result("devto", status, answer)
    if out["ok"]:
        try:
            made = json.loads(answer)
            out["id"], out["url"] = str(made["id"]), made["url"]
        except (ValueError, KeyError):
            out["ok"] = False
            out["detail"] += " (answer had no id)"
    return out


def devto_edit(identifier: str, title: str, markdown: str, environ: Mapping,
               send: Send = _send, cover: str = "") -> Mapping:
    key = environ.get("DEVTO_API_KEY", "").strip()
    if not key:
        return _skipped("devto")
    status, answer = send("{}/{}".format(DEVTO, identifier),
                          _json(_article(title, markdown, cover)),
                          dict(_DEVTO_HEADERS, **{"api-key": key}), "PUT")
    return _result("devto", status, answer)


# --- Polls -------------------------------------------------------------------


def telegram_poll(question: str, options: Sequence[str], environ: Mapping,
                  send: Send = _send, reply_to: str = "") -> Mapping:
    """A poll under a message. Best effort: a post is not undone by its poll."""
    held = _telegram(environ)
    if not held:
        return _skipped("telegram")
    token, chat = held
    body = {"chat_id": chat, "question": question[:300],
            "options": [o[:100] for o in options], "is_anonymous": True}
    if reply_to:
        body["reply_to_message_id"] = int(reply_to)
    status, answer = send(TELEGRAM.format(token=token, method="sendPoll"),
                          _json(body), {"Content-Type": "application/json"},
                          "POST")
    return _result("telegram", status, answer)
