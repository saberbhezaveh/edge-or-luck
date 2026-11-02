"""An identity with a quota, which is not the same thing as a right to one report.

`ppb`. `server/tokens.py` grants the right to ONE report and is spent; a key
says who is calling and how much they may ask for, and lives. Overloading
either on the other would mean a firm buying 500 single-use tokens to screen
500 applicants, or a seller's token quietly becoming a subscription.

The three rules are the token module's, because they were right the first time:

ONE: MINTED ON THE SERVER AND NOWHERE ELSE -- 32 bytes from the system's own
random source, with no shape a client can compute or guess.

TWO: WE DO NOT KEEP THE KEY. Only its SHA-256, the way a password is stored.
The plaintext is returned once, to whoever minted it. Our store, leaked whole,
calls nothing.

THREE: READ FROM THE `Authorization` HEADER AND NEVER FROM THE ADDRESS, which
is the HTTP layer's job and is pinned by a test there.

One thing a key has that a token does not need: it can be REVOKED. A spent
token is finished by being spent; a key has to be stoppable while it still
works.

The counter is a plain fixed window per key, in RECORDS and not in calls --
`docs/batch-api-decision.md` section 4 has the measurement that settles the
unit, and the number is PROVISIONAL and says so.
"""
import hashlib
import json
import secrets
import time
from pathlib import Path
from typing import Mapping, Optional

#: 32 bytes, URL-safe. Pasted by software, never typed by a person.
BYTES = 32

#: The fixed window, and what may be asked for inside it. PROVISIONAL: derived
#: from our own arithmetic (2,000 records of the measured size is about 19
#: seconds of CPU a minute, roughly a third of one core), never from a server
#: under load, because there is no server under load.
WINDOW_SECONDS = 60
MOST_RECORDS_PER_WINDOW = 2_000

LIVE, REVOKED = "live", "revoked"


class NoSuchKey(Exception):
    """Nothing was minted under that. It calls nothing."""


class Revoked(Exception):
    """That key was stopped. It is not a quota problem and says so separately."""


class OverTheLimit(Exception):
    """The window's allowance is spent. Carries what was left, so the caller is
    told a number rather than told to guess."""

    def __init__(self, asked: int, left: int, seconds: int):
        self.asked, self.left, self.seconds = asked, left, seconds
        super().__init__(
            "this key may measure {:,} records a minute and {:,} are left in "
            "this window; the call asked for {:,}. The window resets in {} "
            "seconds".format(MOST_RECORDS_PER_WINDOW, left, asked, seconds))


def fingerprint(key: str) -> str:
    return hashlib.sha256(str(key).encode("utf-8")).hexdigest()


class Keys:
    """A directory of fingerprints. The keys themselves are not in it."""

    def __init__(self, directory, now=None):
        self.directory = Path(directory)
        self.now = now or time.time

    def _path(self, key: str) -> Path:
        return self.directory / "{}.json".format(fingerprint(key))

    def _by_print(self, printed: str) -> Path:
        return self.directory / "{}.json".format(printed)

    def _read(self, path: Path) -> Mapping:
        try:
            return json.loads(path.read_text("utf-8"))
        except FileNotFoundError:
            raise NoSuchKey("that is not a key we issued.")

    def _write(self, path: Path, state: Mapping):
        self.directory.mkdir(parents=True, exist_ok=True)
        beside = path.with_suffix(".writing")
        beside.write_text(json.dumps(state, indent=1, sort_keys=True), "utf-8")
        beside.replace(path)

    # --- minting -------------------------------------------------------

    def mint(self, label: str) -> str:
        """A new key, returned in plaintext ONCE. `label` is who it is for, and
        it is stored, because a key that cannot be named cannot be revoked by
        anybody who has forgotten which one it was."""
        key = secrets.token_urlsafe(BYTES)
        self._write(self._path(key), {
            "state": LIVE, "label": str(label), "made": self.now(),
            "window_started": 0.0, "records_in_window": 0,
            "records_measured": 0, "calls": 0,
        })
        return key

    def revoke(self, key: str) -> None:
        path = self._path(key)
        state = dict(self._read(path))
        state["state"] = REVOKED
        self._write(path, state)

    def revoke_fingerprint(self, printed: str) -> None:
        """Revoking without being handed the key again -- which is the normal
        case, because we never had it."""
        path = self._by_print(printed)
        state = dict(self._read(path))
        state["state"] = REVOKED
        self._write(path, state)

    def label(self, key: str) -> str:
        return self._read(self._path(key))["label"]

    def state(self, key: str) -> Mapping:
        return self._read(self._path(key))

    # --- the gate ------------------------------------------------------

    def check(self, key: str) -> Mapping:
        """Who is calling, before a body is read. Raises rather than returning
        a flag, so a caller cannot forget to look at the answer."""
        state = self._read(self._path(key))
        if state.get("state") != LIVE:
            raise Revoked("that key has been revoked.")
        return state

    def spend(self, key: str, records: int) -> Mapping:
        """Check the key and take `records` out of this window's allowance.

        Raises before anything is measured. A call that is refused for being
        over the limit does NOT consume the allowance it was refused for: being
        told no is not a purchase, the same rule tokens have.
        """
        path = self._path(key)
        state = dict(self.check(key))
        now = float(self.now())
        started = float(state.get("window_started") or 0.0)
        used = int(state.get("records_in_window") or 0)
        if now - started >= WINDOW_SECONDS:
            started, used = now, 0
        left = MOST_RECORDS_PER_WINDOW - used
        if records > left:
            raise OverTheLimit(records, max(left, 0),
                               int(max(0, WINDOW_SECONDS - (now - started))) or 1)
        state["window_started"] = started
        state["records_in_window"] = used + records
        state["records_measured"] = int(state.get("records_measured") or 0) + records
        state["calls"] = int(state.get("calls") or 0) + 1
        self._write(path, state)
        return state


__all__ = ["Keys", "NoSuchKey", "Revoked", "OverTheLimit", "fingerprint",
           "LIVE", "REVOKED", "BYTES", "WINDOW_SECONDS",
           "MOST_RECORDS_PER_WINDOW"]
