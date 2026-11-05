"""The door a buyer's own system knocks on. `ppb`.

`docs/batch-api-decision.md` is the decisions. The four that shape this file:

* IT CANNOT SIGN. `handler_for` takes no signing key -- not "does not use one",
  does not have one. A signed report is the applicant's product, for showing
  somebody with no reason to believe them; a firm screening its own applicants
  is deciding, not showing. 500 signed sheets nobody will show are 500 sheets
  that can leak.

* IT KEEPS NOTHING OF THE RECORD. Not the rows, not the sheet, not a hash of
  either. What persists is the key's fingerprint, its label and the counters
  the limit needs. A test asserts the store gains no file.

* THE LIMIT IS IN RECORDS. Measured: one call can carry 500 records, 150,000
  rows, 28.8 MiB and 4.8 seconds. Calls per minute would be the wrong unit by
  three orders of magnitude.

* THE GROUP REPORT IS OPT-IN (`"group": true`). A list of verdicts and a group
  report are different claims: the second carries the bar the CALLER'S own
  search has to clear, which nothing on an individual sheet knows about.

* THE DISCLOSURES TRAVEL. Every sentence that cannot be taken off the rendered
  sheet is in the answer, read from the same constants the sheet renders from,
  so a seventh paragraph added to DOES_NOT_ESTABLISH arrives here without
  anybody remembering. This is the part of an API that goes wrong quietly: the
  honest half of the product is the half that lives in the HTML.
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

from engine.batch import FILLS, ROUND_TRIP, counts, grouped, inspect_many
from engine.group import report as group_report
from engine.record import LIVE as LIVE_RECORD
from engine.render import DOES_NOT_ESTABLISH, NOT_PASSED_MEANS
from server.apikeys import (MOST_RECORDS_PER_WINDOW, WINDOW_SECONDS, Keys,
                            NoSuchKey, OverTheLimit, Revoked)

#: 500 x 300 rows measured at 28.8 MiB of JSON; this leaves room for longer
#: symbols and ISO stamps. The byte cap protects the buffer, the row cap
#: protects the processor, and the record cap is `ppa`'s own criterion.
MOST_BYTES = 48 * 1024 * 1024
MOST_ROWS = 200_000
MOST_RECORDS = 500

NO_KEY = ("this endpoint needs an API key, sent as `Authorization: Bearer "
          "<key>`. The free report needs no key at all and is measured in "
          "your own browser.")
NOT_A_KEY = "that is not a key we issued."

OURS = ("something went wrong on our side. Nothing was kept, and the records "
        "in this call were not measured.")


def _limits():
    return {
        "records_per_call": MOST_RECORDS,
        "rows_per_call": MOST_ROWS,
        "bytes_per_call": MOST_BYTES,
        "records_per_window": MOST_RECORDS_PER_WINDOW,
        "window_seconds": WINDOW_SECONDS,
        "records_per_window_is_provisional": True,
        "says": ("The per-window figure is PROVISIONAL: it comes from our own "
                 "arithmetic about processor time, not from a server under "
                 "load, because there is no server under load yet. "
                 "docs/batch-api-decision.md section 4."),
    }


def _line(finding):
    return {"code": finding.code, "name": finding.name,
            "outcome": finding.outcome, "says": finding.says,
            "measured": dict(finding.measured or {})}


def _record(one):
    """One record's answer. A refusal and a crash of ours are different fields
    and are never merged: a crash reported as the record's fault is a verdict
    we never made."""
    told = {"record_id": one.record_id, "rows": one.rows,
            "variants_tried": one.variants_tried,
            "refused": list(one.refused), "broke": one.broke or None}
    if one.sheet is None:
        return told
    sheet = one.sheet
    told.update({
        "verdict": sheet.verdict,
        "stage": sheet.stage,
        "gradeable": sheet.gradeable,
        "share_of_bar": sheet.share_of_bar,
        "no_grade_because": list(sheet.sensitive),
        "trades": sheet.trade_count,
        "symbols": sheet.symbol_count,
        "market": sheet.market,
        "lines": [_line(f) for f in sheet.findings],
        # What reading the file forced us to tell the submitter. On the HTML
        # these are under the sheet; a caller reading JSON would otherwise
        # never see them.
        "notes": [str(note) for note in sheet.notes],
    })
    return told


def _answer(told, as_a_group=False):
    """Per record, and -- only if the caller asked -- as a group.

    Opt-in, because a group report is a different claim from a list of
    verdicts: it carries the bar the CALLER'S own search has to clear, which
    nothing on an individual sheet knows about. `ppc`,
    docs/group-report-decision.md.
    """
    answered = {
        "ok": True,
        "counts": dict(counts(told)),
        "records": [_record(one) for one in told],
        # Read from the sheet's own constants, never copied: a second list
        # would drift, and the drift would always be in the direction of
        # saying less.
        "what_this_does_not_establish": [
            {"title": title, "says": says} for title, says in DOES_NOT_ESTABLISH],
        "not_passed_means": NOT_PASSED_MEANS,
        "limits": _limits(),
    }
    if as_a_group:
        answered["group"] = group_report(told)
    return answered


def handler_for(keys: Keys):
    """A handler bound to a set of API keys AND NOTHING ELSE.

    No signing key, no store. That is the decision in the shape of the
    function: this door cannot issue a report, and a later change that wanted
    it to would have to add an argument and explain itself.
    """

    class Handler(BaseHTTPRequestHandler):
        server_version = "sheets"
        sys_version = ""

        # A request body here IS somebody's trading record, and the default
        # handler logs the request line. Nothing from a request is logged.
        def log_message(self, *args, **kwargs):
            pass

        def _send(self, code, body):
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _refuse(self, code, said):
            self._send(code, {"ok": False, "refused": list(said)})

        def _key(self):
            """From the header, never from the address: an address reaches logs,
            browser history and the Referer of whatever it links to."""
            said = self.headers.get("Authorization") or ""
            kind, _, key = said.partition(" ")
            if kind.lower() != "bearer" or not key.strip():
                return None
            return key.strip()

        def do_GET(self):
            if self.path.partition("?")[0] == "/limits":
                return self._send(200, {"ok": True, "limits": _limits()})
            return self._refuse(404, ["there is nothing at {}".format(self.path)])

        def do_POST(self):
            path = self.path.partition("?")[0]
            if path != "/batch":
                return self._refuse(404, ["there is nothing at {}".format(path)])
            key = self._key()
            if key is None:
                return self._refuse(401, [NO_KEY])
            # Who is calling is settled before a body is read, so an unknown
            # key cannot make us buffer 48 MiB.
            try:
                keys.check(key)
            except NoSuchKey:
                return self._refuse(401, [NOT_A_KEY])
            except Revoked as stopped:
                return self._refuse(403, [str(stopped)])
            return self._batch(key)

        def _body(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return None, ["the request did not say how long it was"]
            if length <= 0:
                return None, ["there was nothing in the request"]
            if length > MOST_BYTES:
                return None, ["that request is {:,} bytes and this endpoint "
                              "takes {:,}".format(length, MOST_BYTES)]
            try:
                asked = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                return None, ["the request was not JSON"]
            if not isinstance(asked, dict):
                return None, ["the request was not an object"]
            return asked, None

        def _batch(self, key):
            asked, wrong = self._body()
            if wrong:
                return self._refuse(400, wrong)

            rows = asked.get("rows")
            if not isinstance(rows, list) or not rows:
                return self._refuse(400, ["there were no rows in the request"])
            if len(rows) > MOST_ROWS:
                return self._refuse(413, [
                    "that call has {:,} rows and this endpoint takes {:,} at a "
                    "time".format(len(rows), MOST_ROWS)])
            id_column = asked.get("id_column")
            if not id_column:
                return self._refuse(400, [
                    "say which column holds the record id, as `id_column`. "
                    "Without it this is one record, not many, and fills "
                    "belonging to different people would be paired together"])
            variants = asked.get("variants_tried")
            column = asked.get("variants_column")
            if (variants is None) == (column is None):
                return self._refuse(400, [
                    "say how many versions were tried: `variants_tried` for "
                    "one count across the batch, or `variants_column` for a "
                    "count per record. There is no default -- it would be 1, "
                    "the most generous bar there is, applied to every record "
                    "at once"])

            # Counting the records needs the grouping, and the grouping is what
            # refuses a row that belongs to nobody. Both happen before the
            # allowance is spent, so a malformed call costs the buyer nothing.
            try:
                many = len(grouped(rows, str(id_column)))
            except ValueError as refused:
                return self._refuse(400, [str(refused)])
            if many > MOST_RECORDS:
                return self._refuse(413, [
                    "that call has {:,} records and this endpoint takes {:,} "
                    "at a time".format(many, MOST_RECORDS)])
            try:
                keys.spend(key, many)
            except OverTheLimit as over:
                return self._refuse(429, [str(over)])
            except (NoSuchKey, Revoked) as stopped:
                return self._refuse(403, [str(stopped)])

            try:
                told = inspect_many(
                    rows, str(id_column),
                    variants_tried=variants, variants_column=column,
                    market=asked.get("market", "cme_futures"),
                    commission=asked.get("commission"),
                    kind=asked.get("kind", ROUND_TRIP),
                    spread_bps=asked.get("spread_bps"),
                    spread_cents=asked.get("spread_cents"),
                    provenance=asked.get("provenance", LIVE_RECORD))
            except ValueError as refused:
                return self._refuse(400, [str(refused)])
            except Exception:                       # noqa: BLE001 -- see OURS
                return self._refuse(500, [OURS])
            return self._send(200, _answer(told, bool(asked.get("group"))))

    return Handler


def serve(keys: Keys, host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    """A server, not yet serving. No signing key is accepted here either."""
    return ThreadingHTTPServer((host, port), handler_for(keys))


__all__ = ["handler_for", "serve", "MOST_BYTES", "MOST_ROWS", "MOST_RECORDS",
           "NO_KEY", "NOT_A_KEY", "OURS", "FILLS", "ROUND_TRIP"]
