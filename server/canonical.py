"""The exact bytes a signature is over.

A signature is a claim about bytes, so if two runs can produce different bytes
for the same sheet then the signature is a claim about nothing. This module is
deliberately small, deliberately strict, and has no options to get wrong.

JSON with the keys sorted, no whitespace, UTF-8. Python writes a float with
`repr`, which is the shortest string that reads back as the same double and is
stable across platforms and versions.

NaN and infinity are refused rather than written. `float("nan")` is not a
measurement, a sheet carrying one has a hole in it, and `json` would spell it
`NaN`, which is not JSON and which no other reader would agree with us about.
"""
import json
import math
from typing import Any

#: JSON has no tuple. A payload that went through `json.loads` comes back with
#: lists where it had tuples, and it has to canonicalise to the same bytes --
#: otherwise a signature would verify before a round trip and not after.
_AS_LIST = (list, tuple)


class NotSignable(Exception):
    """The payload cannot be turned into bytes anybody could agree on."""


def _checked(value: Any, where: str):
    if isinstance(value, dict):
        out = {}
        for key, inner in value.items():
            if not isinstance(key, str):
                raise NotSignable(
                    "{}: the key {!r} is not a string, and JSON has no other "
                    "kind of key".format(where, key))
            out[key] = _checked(inner, "{}.{}".format(where, key))
        return out
    if isinstance(value, _AS_LIST):
        return [_checked(item, "{}[{}]".format(where, i))
                for i, item in enumerate(value)]
    if isinstance(value, bool) or value is None or isinstance(value, (int, str)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise NotSignable(
                "{} is {!r}. A sheet with no number in that place must not be "
                "signed as though it had one".format(where, value))
        return value
    raise NotSignable(
        "{} is a {}, which has no one obvious spelling in JSON and so has no "
        "bytes everybody would agree on".format(where, type(value).__name__))


def canonical_bytes(payload) -> bytes:
    """One payload, one string of bytes, every time and on every machine."""
    return json.dumps(_checked(payload, "payload"), sort_keys=True,
                      ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


__all__ = ["canonical_bytes", "NotSignable"]
