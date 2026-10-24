"""The right to one report, and the three states it can be in.

`p6c1`. Until now anybody who could reach `/issue` could have a signed report,
which was fine while nothing was deployed and is not a thing to build a
payment on top of later. The gate goes in first and the seller goes behind it:
Stripe, when it arrives, will call `mint` and nothing else.

Three rules.

ONE: A TOKEN IS MINTED ON THE SERVER AND NOWHERE ELSE. There is no shape a
browser can compute, guess or derive -- 256 bits from the system's own random
source, checked against a store. A token that could be worked out client-side
would be the thing `p6c`'s criterion exists to forbid.

TWO: WE DO NOT KEEP THE TOKEN. What is stored is its SHA-256, the way a
password is. The plaintext is returned once, to whoever minted it, and after
that this process has never seen it again -- so our store, leaked whole, hands
nobody a report.

THREE: A REFUSED RECORD DOES NOT COST A TOKEN. It is reserved before the
record is measured and settled after, and a record the engine refuses releases
it. Somebody whose export has a bad row has made a mistake, not a purchase.
"""
import hashlib
import json
import secrets
import time
from pathlib import Path
from typing import Mapping, Optional

#: 32 bytes, URL-safe. Pasted by software, never typed by a person, so it is
#: long rather than readable -- the opposite of a report number.
BYTES = 32

FREE, RESERVED, SETTLED = "free", "reserved", "settled"


class NoSuchToken(Exception):
    """Nothing was minted under that. It buys nothing."""


class AlreadyUsed(Exception):
    """That token has had its report. One token is one report."""


def _fingerprint(token: str) -> str:
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


class Tokens:
    """A directory of fingerprints. The tokens themselves are not in it."""

    def __init__(self, directory):
        self.directory = Path(directory)

    def _path(self, token: str) -> Path:
        return self.directory / "{}.json".format(_fingerprint(token))

    def _write(self, path: Path, state: Mapping, create=False):
        self.directory.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".part")
        with open(temporary, "x", encoding="utf-8") as handle:
            json.dump(state, handle, sort_keys=True)
        if create and path.exists():
            temporary.unlink()
            raise AlreadyUsed("that token exists already")
        temporary.replace(path)

    def mint(self, note: Optional[str] = None) -> str:
        """A new token. Returned once; what is kept is its fingerprint."""
        token = secrets.token_urlsafe(BYTES)
        self._write(self._path(token),
                    {"state": FREE, "minted_at": int(time.time()),
                     "note": str(note) if note else None}, create=True)
        return token

    def state(self, token: str) -> Mapping:
        try:
            with open(self._path(token), encoding="utf-8") as handle:
                return json.load(handle)
        except FileNotFoundError:
            raise NoSuchToken("that is not a token we issued")

    def reserve(self, token: str) -> None:
        """Claim it before the record is measured. Raises if it is spent.

        Not race-free against two requests landing in the same millisecond on
        two processes -- a lock would be, and a lock is a thing to add when
        there are two processes. What this does rule out is the ordinary case:
        the same token used twice, minutes apart, by somebody who kept it.
        """
        held = self.state(token)
        if held["state"] != FREE:
            raise AlreadyUsed(
                "that token has already been used for report {}".format(
                    held.get("number") or "(one that was being issued)"))
        path = self._path(token)
        path.write_text(json.dumps(dict(held, state=RESERVED,
                                        reserved_at=int(time.time())),
                                   sort_keys=True), encoding="utf-8")

    def settle(self, token: str, number: str) -> None:
        held = self.state(token)
        self._path(token).write_text(
            json.dumps(dict(held, state=SETTLED, number=str(number)),
                       sort_keys=True), encoding="utf-8")

    def release(self, token: str) -> None:
        """Give it back. A record we refused was not a report they received."""
        held = self.state(token)
        if held["state"] == SETTLED:
            return
        self._path(token).write_text(
            json.dumps({"state": FREE, "minted_at": held["minted_at"],
                        "note": held.get("note")}, sort_keys=True),
            encoding="utf-8")


__all__ = ["Tokens", "NoSuchToken", "AlreadyUsed", "FREE", "RESERVED",
           "SETTLED", "BYTES"]
