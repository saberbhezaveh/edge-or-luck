"""The probe asks, once, and keeps nothing; it needs no key."""
import importlib.util
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "probe_sources", ROOT / "scripts" / "probe_sources.py")
probe_sources = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe_sources)


class Answer:
    def __init__(self, status, raw, size="42"):
        self.status, self._raw = status, raw
        self.headers = {"Content-Length": size}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, _=None):
        return self._raw


def test_every_probe_is_https_and_carries_no_key_or_secret():
    for name, method, url, body, kind in probe_sources.PROBES:
        assert url.startswith("https://")
        assert method in ("GET", "POST", "HEAD")
        assert not any(word in url.lower() for word in ("key=", "token=", "secret"))
        assert body is None or "key" not in str(body).lower()


def test_a_probe_reports_the_shape_and_never_the_content():
    got = probe_sources.probe(
        "x", "GET", "https://example.invalid/a", None, "json",
        opener=lambda request, timeout=0: Answer(
            200, b'{"alpha": "SECRET-CONTENT", "beta": 1}'))
    assert "alpha" in got and "beta" in got
    assert "SECRET-CONTENT" not in got


def test_a_refusal_and_a_failure_are_reported_not_raised():
    def refuse(request, timeout=0):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, None)

    assert probe_sources.probe("x", "GET", "https://example.invalid/", None,
                               "any", opener=refuse).startswith("403")

    def broken(request, timeout=0):
        raise OSError("down")

    assert probe_sources.probe("x", "GET", "https://example.invalid/", None,
                               "any", opener=broken).startswith("---")


def test_the_probe_workflow_is_manual_read_only_and_has_no_secrets():
    text = (ROOT / ".github" / "workflows" / "probe.yml").read_text()
    assert "workflow_dispatch" in text and "schedule" not in text
    assert "contents: read" in text and "secrets." not in text


def test_the_deeper_probe_prints_names_and_keys_never_rows():
    import json

    def opener(request, timeout=0):
        url = request.full_url
        if url.endswith("/info"):
            body = json.loads(request.data)
            if body["type"] == "perpDexs":
                return Answer(200, json.dumps(
                    [None, {"name": "xyz", "fullName": "XYZ"}]).encode())
            return Answer(200, json.dumps(
                {"universe": [{"name": "xyz:TSLA"}, {"name": "xyz:OIL"}]}).encode())
        if "polymarket.com" in url:
            return Answer(200, json.dumps(
                {"data": [{"proxyWallet": "0xSECRETROW", "price": 0.5}]}).encode())
        return Answer(200, json.dumps(
            {"gated": False, "private": False,
             "siblings": [{"rfilename": "trades.parquet"}]}).encode())

    lines = probe_sources.deeper(opener)
    text = "\n".join(lines)
    assert "xyz" in text and "xyz:TSLA" in text and "2 markets" in text
    assert "proxyWallet" in text and "price" in text
    assert "0xSECRETROW" not in text
    assert "trades.parquet" in text and "gated=False" in text
