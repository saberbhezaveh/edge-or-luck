"""The public page: a stranger, a tracking number, and the same verdict.

This is the page the product is actually bought for. A seller shows a buyer a
report; the buyer, who has no reason to believe either the seller or us, opens
this page in whatever browser they already have and sees what was issued.

So it is built for the least cooperative visitor there is:

* **No account, no cookie, no JavaScript.** The verdict is in the HTML that
  comes off the server. A page that needs a script to say what it says cannot
  be read by somebody with scripts off, and cannot be saved and shown later.
* **Nothing is fetched from anywhere.** No font, no stylesheet, no analytics.
  Opening a report must not tell anybody -- including us -- that it was
  opened, beyond the one request that fetched it.
* **The signature is checked before the sheet is drawn.** A stored report that
  does not verify is not shown with a warning next to it; it is not shown. Our
  own page is the last place a forgery should be rendered legibly.
* **It says how to check it without this page at all.** A buyer who does not
  trust us can take the JSON and the published key and verify them anywhere.
  That is the whole claim; a page that asks to be believed instead is worth
  nothing to the person reading it.
"""
import html
from typing import Mapping, Optional

from engine.render import STAMP
from server.canonical import canonical_bytes
from server.keys import verify
from server.payload import from_payload
from server.promise import WHAT_THE_SIGNATURE_COVERS

#: What a visitor is told the stamp means, in the same words as the sheet.
UNDER = {
    "proven": "This record passed every gate and every check on the sheet below.",
    "not_proven": "This record did not pass. That is not the same as disproved "
                  "-- the sheet below says, line by line, which lines it was "
                  "and whether the reason was that there was nothing there or "
                  "that there was not enough of it to tell.",
    "void": "This report is void: the record it was made from is the output of "
            "a backtest rather than fills recorded by a broker. No part of it "
            "is a result.",
}

CHECKS_OUT = ("The signature on this report is valid. It was issued by us, "
              "under the number above, and not one character of it has changed "
              "since.")

DOES_NOT_CHECK_OUT = (
    "THE SIGNATURE ON THIS REPORT DOES NOT CHECK OUT, so the report is not "
    "shown. This is not something a submitter can cause: a report is signed "
    "when it is issued and the copy we keep is the copy that was signed. It "
    "means our own stored copy has been altered, and until we know how, the "
    "only honest thing this page can show you is this sentence.")

HOW = (
    "You do not have to take this page's word for any of it. The report is "
    "served as JSON at the address below, with the signature and the public "
    "key it was signed with, and an Ed25519 signature can be checked by any "
    "library in any language, offline, on a computer we have never touched.")

#: Deliberately runnable. A reader who wants to check it is not going to write
#: it themselves from a description of the format.
RECIPE = """\
curl -s {base}/report/{number} > report.json
python - <<'EOF'
import json
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
held = json.load(open("report.json"))
bytes_signed = json.dumps(held["payload"], sort_keys=True, ensure_ascii=False,
                          separators=(",", ":")).encode("utf-8")
Ed25519PublicKey.from_public_bytes(bytes.fromhex(held["public_key"])).verify(
    bytes.fromhex(held["signature"]), bytes_signed)
print("the signature is valid")
EOF"""

STYLE = """\
 :root{color-scheme:light}
 body{font:15px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
      margin:0;padding:24px;background:#eef0f4;color:#14171c}
 .wrap{max-width:900px;margin:0 auto}
 h1{font-size:20px;margin:0 0 4px;font-family:ui-monospace,Menlo,monospace}
 h2{font-size:15px;margin:24px 0 8px}
 p{margin:0 0 12px}
 .card{background:#fff;border:1px solid #d5dae2;padding:16px;margin:0 0 16px}
 .stamp{font-size:26px;font-weight:700;letter-spacing:.04em;margin:0 0 6px}
 .passed{color:#14532d}.not-passed{color:#7a4a00}.void{color:#7f1d1d}
 .ok{border-left:3px solid #14532d;padding-left:12px}
 .bad{border-left:3px solid #7f1d1d;padding-left:12px;font-weight:600}
 .small{color:#5b6372;font-size:13px}
 code,pre{font-family:ui-monospace,Menlo,monospace;font-size:12.5px}
 pre{background:#f6f7f9;border:1px solid #e3e7ed;padding:12px;overflow-x:auto;
     white-space:pre-wrap;word-break:break-all}
 iframe{width:100%;height:80vh;border:1px solid #d5dae2;background:#fff}
 label{display:block;margin:0 0 10px}
 input{font:inherit;padding:7px 9px;border:1px solid #aab3c0;width:22em;
       font-family:ui-monospace,Menlo,monospace}
 button{font:inherit;padding:8px 18px;border:1px solid #1d3f6e;
        background:#1d3f6e;color:#fff;cursor:pointer}
"""

KIND = {"proven": "passed", "not_proven": "not-passed", "void": "void"}


def _e(text) -> str:
    return html.escape(str(text), quote=True)


def _document(title: str, body: str) -> str:
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>{}</title><style>{}</style></head><body><div class=\"wrap\">"
            "{}</div></body></html>").format(_e(title), STYLE, body)


def ask_for_a_number(said: Optional[str] = None) -> str:
    """The page with nothing in it yet."""
    return _document("Check a report", (
        "<h1>Check a report</h1>"
        "<p>Type the number printed on the report you were shown. Anyone can "
        "do this; nothing identifies you and nothing is stored.</p>"
        + ("<p class=\"bad\">{}</p>".format(_e(said)) if said else "")
        + "<form method=\"get\" action=\"/verify\" class=\"card\">"
          "<label>Report number<br><input name=\"number\" "
          "placeholder=\"2026-XXXX-XXXX-XXXX\" autocomplete=\"off\"></label>"
          "<button type=\"submit\">Check it</button></form>"
        "<p class=\"small\">{}</p>".format(_e(WHAT_THE_SIGNATURE_COVERS))))


def not_found(number: str) -> str:
    return _document("No such report", (
        "<h1>{}</h1>"
        "<p class=\"bad\">No report was issued under that number.</p>"
        "<p>Three things it usually is: a character mistyped -- the alphabet "
        "has no I, L, O or U in it, so a 1 is a one and a 0 is a zero; a "
        "number from a different service; or a report that was never "
        "issued.</p>"
        "<p><a href=\"/verify\">Try another number</a></p>").format(_e(number)))


def tampered(number: str) -> str:
    """Shown instead of the sheet, never beside it."""
    return _document("Report {}".format(number), (
        "<h1>{}</h1><p class=\"bad\">{}</p>".format(_e(number),
                                                    _e(DOES_NOT_CHECK_OUT))))


def report(held: Mapping, base: str) -> str:
    """One issued report, checked before it is drawn."""
    payload, signature = held["payload"], held["signature"]
    public_key = held["public_key"]
    number = payload["number"]
    if not verify(public_key, payload, signature):
        return tampered(number)

    sheet = from_payload(payload)
    stamp = STAMP.get(sheet.verdict, sheet.verdict).upper()
    body = (
        "<h1>{number}</h1>"
        "<div class=\"card\">"
        "<div class=\"stamp {kind}\">{stamp}</div>"
        "<p>{under}</p>"
        "<p class=\"ok\">{checks_out}</p>"
        "<p class=\"small\">Issued {issued} &nbsp;·&nbsp; {market} &nbsp;·&nbsp; "
        "{trades} closed trades &nbsp;·&nbsp; {first} to {last}</p>"
        "</div>"
        "<p class=\"small\">{covers}</p>"
        "<h2>The report</h2>"
        "<iframe src=\"/verify/{number}/sheet\" title=\"the inspection sheet\""
        " loading=\"eager\"></iframe>"
        "<p class=\"small\"><a href=\"/verify/{number}/sheet\">Open the report on "
        "its own</a>, to read it full width, print it or save it.</p>"
        "<h2>Check it without this page</h2>"
        "<p>{how}</p>"
        "<pre>{recipe}</pre>"
        "<p class=\"small\">Public key <code>{key}</code><br>"
        "Signature <code>{signature}</code></p>"
    ).format(
        number=_e(number), kind=_e(KIND.get(sheet.verdict, "void")),
        stamp=_e(stamp), under=_e(UNDER.get(sheet.verdict, "")),
        checks_out=_e(CHECKS_OUT), issued=_e(payload["issued"]),
        market=_e(payload["market"]), trades=_e("{:,}".format(payload["trade_count"])),
        first=_e(payload["first_trade"]), last=_e(payload["last_trade"]),
        covers=_e(WHAT_THE_SIGNATURE_COVERS), how=_e(HOW),
        recipe=_e(RECIPE.format(base=base, number=number)),
        key=_e(public_key), signature=_e(signature))
    return _document("Report {}".format(number), body)


__all__ = ["ask_for_a_number", "not_found", "report", "tampered",
           "CHECKS_OUT", "DOES_NOT_CHECK_OUT", "HOW", "UNDER"]
