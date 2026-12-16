"""One small request to each candidate data source, to see what answers.

    python scripts/probe_sources.py

Nothing is stored and nothing is kept: each probe prints its name, the HTTP
status, how many bytes came back, and a short note on the shape of the answer
(the keys, never the content). It exists because most of these sources were
found by search and have never been reached from here. A source that does not
answer, or answers differently from its documentation, is learned about now,
not in the middle of a pre-registered run.

No key, no account, no secret. A source that needs one is not probed.
"""
import json
import sys
import urllib.error
import urllib.request
from typing import Callable, List, Optional, Tuple

USER_AGENT = "qarbeq-directory/1.0 (+https://github.com/saberbhezaveh/edge-or-luck)"

#: (name, method, url, json body or None, what the answer should look like)
PROBES: List[Tuple[str, str, str, Optional[dict], str]] = [
    ("hyperliquid: other markets (HIP-3 deployers)", "POST",
     "https://api.hyperliquid.xyz/info", {"type": "perpDexs"}, "json"),
    ("hyperliquid: public S3 bucket exists (a 403 is expected)", "HEAD",
     "https://hl-mainnet-node-data.s3.amazonaws.com/", None, "any"),
    ("polymarket: public trades, newest (v1 path)", "GET",
     "https://data-api.polymarket.com/trades?limit=3", None, "json"),
    ("polymarket: public trades, newest (v2 path)", "GET",
     "https://data-api.polymarket.com/v2/trades?limit=3", None, "json"),
    ("polymarket: markets list", "GET",
     "https://gamma-api.polymarket.com/markets?limit=1", None, "json"),
    ("polymarket: the Hugging Face dataset page", "GET",
     "https://huggingface.co/api/datasets/SII-WANGZJ/Polymarket_data", None,
     "json"),
    ("dydx: indexer answers", "GET",
     "https://indexer.dydx.trade/v4/time", None, "json"),
    ("wikipedia: daily page views", "GET",
     "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
     "en.wikipedia/all-access/all-agents/Bitcoin/daily/20261201/20261203",
     None, "json"),
    ("lichess: open database page", "GET",
     "https://database.lichess.org/", None, "any"),
    ("openalex: works", "GET",
     "https://api.openalex.org/works?per-page=1", None, "json"),
    ("gh archive: one hourly file (headers only)", "HEAD",
     "https://data.gharchive.org/2026-12-01-0.json.gz", None, "any"),
]


def _shape(raw: bytes, kind: str) -> str:
    if kind != "json":
        return ""
    try:
        held = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return "not json"
    if isinstance(held, dict):
        return "object with keys: " + ", ".join(sorted(held)[:8])
    if isinstance(held, list):
        first = held[0] if held else None
        inner = (", ".join(sorted(first)[:8]) if isinstance(first, dict)
                 else type(first).__name__)
        return "list of {}; first has: {}".format(len(held), inner)
    return type(held).__name__


def probe(name: str, method: str, url: str, body: Optional[dict], kind: str,
          opener: Callable = urllib.request.urlopen) -> str:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"User-Agent": USER_AGENT}
    if data:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method,
                                     headers=headers)
    try:
        with opener(request, timeout=30) as answer:
            raw = answer.read(200000) if method != "HEAD" else b""
            note = _shape(raw, kind)
            extra = ""
            if method == "HEAD":
                extra = "size {}".format(answer.headers.get("Content-Length", "?"))
            return "{:3d}  {:>7} bytes  {} {}".format(
                answer.status, len(raw), note, extra).rstrip()
    except urllib.error.HTTPError as refused:
        return "{:3d}  refused: {}".format(refused.code, refused.reason)
    except Exception as broke:                  # noqa: BLE001
        return "---  {}".format(type(broke).__name__)


def main() -> int:
    for name, method, url, body, kind in PROBES:
        print("{}\n     {}".format(name, probe(name, method, url, body, kind)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
