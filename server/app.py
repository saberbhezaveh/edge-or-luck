"""The HTTP layer: three routes, no framework, and nothing in the log.

Small on purpose. The whole server is "measure this record, sign the sheet,
keep the sheet", which is one POST and two GETs, and a framework would add
dependencies to the one part of the product that holds a private key.

What this layer is careful about:

* the body is capped, because a record is a file somebody chose and the size
  of it is not our decision to discover at run time;
* nothing from a request is written to the log -- a request body here IS
  somebody's trading record;
* a refusal the engine wrote reaches the caller as its own sentence, and a bug
  of OURS reaches them as "something went wrong here", never as a traceback
  with our source in it (`p3e`).
"""
import datetime as dt
import json
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

from engine.mapping import FILLS, ROUND_TRIP
from engine.record import Unusable
from engine.render import sheet_html
from server import page as pages
from server.issue import issue
from server.keys import public_hex, verify
from server.payload import from_payload
from server.promise import WHEN_SIGNED
from server.store import AlreadyIssued, NotFound, Store

#: Eight megabytes is a record of a few hundred thousand trades. Beyond that
#: the answer is a sentence, not a bigger buffer.
MOST_BYTES = 8 * 1024 * 1024

OURS = ("something went wrong on our side while measuring this record. "
        "Nothing was issued and nothing was kept.")


def _problems(refused: Unusable):
    return [str(problem) for problem in refused.problems]


def handler_for(key, store: Store, today=None, base: Optional[str] = None):
    """A request handler bound to one signing key and one store.

    `base` is the address this server is reached at, and it is used for one
    thing: printing a command a visitor can copy. It is NOT used to decide
    anything, so a wrong one is a wrong example and never a wrong answer.
    """

    class Handler(BaseHTTPRequestHandler):
        server_version = "sheets"
        sys_version = ""

        # The default logs the request line to stderr. A number in a path is a
        # report number, which is the one thing that must not end up in a log
        # file somebody else can read.
        def log_message(self, *args, **kwargs):
            pass

        # --- answers ---------------------------------------------------

        def _send(self, code, body):
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _refuse(self, code, said):
            self._send(code, {"ok": False, "refused": list(said)})

        def _html(self, code, text):
            raw = text.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            # A report is somebody's business and not a cache's.
            self.send_header("Cache-Control", "no-store")
            # Nothing on these pages is fetched from anywhere, so nothing on
            # them needs to be allowed to.
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(raw)

        def _where(self):
            return base or "http://{}".format(self.headers.get("Host", "localhost"))

        # --- the public page -------------------------------------------

        def _verify(self, path, query):
            if path == "/verify":
                asked = urllib.parse.parse_qs(query).get("number", [""])[0].strip()
                if not asked:
                    return self._html(200, pages.ask_for_a_number())
                # A clean address, so the visitor can keep the link or send it
                # on without the form's question mark in it.
                self.send_response(302)
                self.send_header("Location", "/verify/{}".format(
                    urllib.parse.quote(asked.upper(), safe="-")))
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            rest = path[len("/verify/"):]
            wants_sheet = rest.endswith("/sheet")
            number = rest[:-len("/sheet")] if wants_sheet else rest
            try:
                held = store.get(number)
            except NotFound:
                return self._html(404, pages.not_found(number))
            if not verify(held["public_key"], held["payload"], held["signature"]):
                return self._html(200, pages.tampered(number))
            if wants_sheet:
                payload = held["payload"]
                return self._html(200, sheet_html(
                    from_payload(payload), payload["number"],
                    payload["issued"]))
            return self._html(200, pages.report(held, self._where()))

        # --- routes ----------------------------------------------------

        def do_GET(self):
            path, _, query = self.path.partition("?")
            if path == "/verify" or path.startswith("/verify/"):
                return self._verify(path, query)
            if self.path == "/key":
                return self._send(200, {"ok": True, "public_key": public_hex(key),
                                        "when_signed": WHEN_SIGNED})
            if self.path.startswith("/report/"):
                number = self.path[len("/report/"):]
                try:
                    return self._send(200, dict(store.get(number), ok=True))
                except NotFound as missing:
                    return self._refuse(404, [str(missing)])
            return self._refuse(404, ["there is nothing at {}".format(self.path)])

        def do_POST(self):
            if self.path != "/issue":
                return self._refuse(404, ["there is nothing at {}".format(self.path)])
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._refuse(400, ["the request did not say how long it was"])
            if length <= 0:
                return self._refuse(400, ["there was no record in the request"])
            if length > MOST_BYTES:
                return self._refuse(413, [
                    "that record is {:,} bytes and this endpoint takes {:,}"
                    .format(length, MOST_BYTES)])
            try:
                asked = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                return self._refuse(400, ["the request was not JSON"])
            if not isinstance(asked, dict):
                return self._refuse(400, ["the request was not an object"])

            rows = asked.get("rows")
            if not isinstance(rows, list) or not rows:
                return self._refuse(400, ["there were no rows in the request"])
            kind = asked.get("kind", ROUND_TRIP)
            provenance = asked.get("provenance")
            variants = asked.get("variants_tried")
            if provenance is None or variants is None:
                return self._refuse(400, [
                    "a record has to say where it came from and how many "
                    "versions were tried; the bar depends on the second one"])

            try:
                made = issue(rows, provenance=provenance,
                             variants_tried=variants, key=key,
                             market=asked.get("market", "cme_futures"),
                             commission=asked.get("commission"),
                             kind=kind,
                             issued=today() if today else None)
            except Unusable as refused:
                return self._refuse(400, _problems(refused))
            except (ValueError, TypeError, KeyError) as refused:
                return self._refuse(400, [str(refused)])
            except Exception:                    # noqa: BLE001 -- see OURS
                return self._refuse(500, [OURS])

            try:
                store.put(made.number, made.payload, made.signature,
                          made.public_key)
            except AlreadyIssued:
                return self._refuse(500, [OURS])

            return self._send(200, {
                "ok": True, "number": made.number,
                "issued": made.issued.isoformat(), "payload": made.payload,
                "signature": made.signature, "public_key": made.public_key,
                "sheet": made.html,
                # The link the submitter actually uses: it is what they send
                # to somebody who has no reason to believe them.
                "verify": "{}/verify/{}".format(self._where(), made.number),
            })

    return Handler


def serve(key, store: Store, host: str = "127.0.0.1", port: int = 0,
          today=None, base: Optional[str] = None) -> ThreadingHTTPServer:
    """A server, not yet serving. The caller decides on the thread."""
    return ThreadingHTTPServer((host, port), handler_for(key, store, today, base))


__all__ = ["serve", "handler_for", "MOST_BYTES", "OURS"]
