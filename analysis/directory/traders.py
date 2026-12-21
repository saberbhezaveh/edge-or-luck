"""The watch list: records that passed, followed on data that did not exist
when they passed.

Written in `docs/preregistration-directory.md`, "The watch list". The short
version of what this module does, and what it must never do:

* A record that passes in a weekly run gets a pseudonym ("Trader 7"). Its
  address is SEALED with a key that lives only in the workflow's secrets
  (`DIRECTORY_KEY`), so the file in the repository holds a pseudonym, a run
  id, test results and sealed text -- nothing from which an address can be
  read, and `check` refuses to save a file in which one shows.
* Each week every Trader is tested on the stretch of public data since its
  last taken test, and nothing before it, so no datum is used twice.
* A test is taken only when the new data is enough for the inspection to give
  an answer. Until then the Trader waits and nothing counts for or against it.
* The score says how sure we can be that passing was not luck. It is never
  about money, and nothing about money is kept.

Every transport is injectable, so that everything but the network is tested.
"""
import datetime as dt
import json
import math
import re
from pathlib import Path
from typing import (Callable, Iterable, List, Mapping, NamedTuple, Optional,
                    Tuple)

from analysis.directory import entries, plan, profile
from analysis.real_record import fetch, study
from engine import sheet as sheet_module

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "data" / "directory" / "traders.json"


class Venue(NamedTuple):
    """One watch list. Each source with wallets has its own: its own numbers,
    its own public file, its own sealed file, its own pages."""
    source: str          # the entry's source
    noun: str            # "Trader 7"
    file: str            # public file, under data/directory
    private_file: str    # sealed file, in the private repository
    stem: str            # pages: <stem>.html and <stem>/<n>.html
    title: str           # what the list is called on its page
    unit: str            # what a test covers, in a sentence


HYPERLIQUID = Venue("hyperliquid", "Trader", "traders.json", "secrets.json",
                    "traders", "The watch list", "fills")
POLYMARKET = Venue("polymarket", "Bettor", "traders-polymarket.json",
                   "secrets-polymarket.json", "traders-polymarket",
                   "The watch list: Polymarket", "trades")
HIP3 = Venue("hip3", "HIP-3 Trader", "traders-hip3.json",
             "secrets-hip3.json", "traders-hip3",
             "The watch list: HIP-3 markets", "fills")
VENUES = {one.source: one for one in (HYPERLIQUID, POLYMARKET, HIP3)}


def venue_of(source: str) -> Optional[Venue]:
    """The watch list of a source, or None if it has none."""
    return VENUES.get(source)


def _path(venue: Venue) -> Path:
    # Hyperliquid's file is `PATH`, looked up when asked, so a test can move it.
    return PATH if venue.file == HYPERLIQUID.file else (
        ROOT / "data" / "directory" / venue.file)

#: Every key a Trader may have. Nothing else is saved.
KEYS = frozenset({"n", "found_in", "found_at", "sealed", "since", "tests",
                  "dossier", "found_profile"})
TEST_KEYS = frozenset({"at", "passed", "trades", "days", "profile"})

#: Stages at which a stretch of data cannot be said to have been tested.
NOT_AN_ANSWER = (sheet_module.STAGE_TOO_LITTLE, sheet_module.STAGE_UNREADABLE,
                 sheet_module.STAGE_VOID)

#: What sealed text looks like: Fernet tokens are url-safe base64 that begins
#: "gAAAA". Anything else -- an address, say -- is not sealed text.
_SEALED = re.compile(r"^gAAAA[A-Za-z0-9_\-=]+$")


class Refused(ValueError):
    """The file would have held something it must never hold."""


# --- sealing -----------------------------------------------------------------


def key_from(environ: Mapping) -> Optional[bytes]:
    """The sealing key from the environment, or None if there is none or it
    is not a key. Never printed, never kept anywhere but the environment."""
    from cryptography.fernet import Fernet

    text = str(environ.get(plan.WATCH_KEY, "")).strip()
    if not text:
        return None
    try:
        Fernet(text.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return None
    return text.encode("ascii")


def seal(address: str, key: bytes) -> str:
    from cryptography.fernet import Fernet

    return Fernet(key).encrypt(address.encode("ascii")).decode("ascii")


def unseal(sealed: str, key: bytes) -> Optional[str]:
    """The address, or None if this key does not open it."""
    from cryptography.fernet import Fernet, InvalidToken

    try:
        return Fernet(key).decrypt(sealed.encode("ascii")).decode("ascii")
    except (InvalidToken, ValueError):
        return None


# --- the file ------------------------------------------------------------------


def empty() -> dict:
    return {"version": 1, "traders": []}


def label(trader: Mapping, venue: Venue = HYPERLIQUID) -> str:
    return "{} {}".format(venue.noun, trader["n"])


def check(held: Mapping) -> None:
    """Refuse a file that could say who anybody is."""
    seen = set()
    for one in held.get("traders", []):
        extra = set(one) - KEYS
        if extra:
            raise Refused("keys a Trader may not have: {}".format(sorted(extra)))
        if not isinstance(one.get("n"), int) or one["n"] < 1 or one["n"] in seen:
            raise Refused("a Trader needs its own whole number")
        seen.add(one["n"])
        if "sealed" in one and not _SEALED.match(str(one["sealed"])):
            raise Refused("the sealed text is not sealed text")
        for name in ("found_in", "found_at"):
            if entries.ADDRESS.search(str(one.get(name, ""))):
                raise Refused("something shaped like an address in " + name)
        if one.get("found_profile"):
            profile.check(one["found_profile"], "found_profile")
        for test in one.get("tests", []):
            if test.get("profile"):
                profile.check(test["profile"], "a test's profile")
            if set(test) - TEST_KEYS:
                raise Refused("keys a test may not have: {}".format(
                    sorted(set(test) - TEST_KEYS)))
            for value in test.values():
                if isinstance(value, str) and entries.ADDRESS.search(value):
                    raise Refused("something shaped like an address in a test")
        if "dossier" in one and not _SEALED.match(str(one["dossier"])):
            raise Refused("the dossier is not sealed text")
        if not isinstance(one.get("since"), int):
            raise Refused("since must be a whole number of milliseconds")


#: What lives in the private folder, never in the public file.
SECRET = ("sealed", "dossier")
PRIVATE_FILE = "secrets.json"


def private_dir(environ: Mapping) -> Optional[Path]:
    """The private repository's checkout, if there is one. Not a folder, or a
    folder that is not a checkout, is the same as none: then nobody is
    followed, because a sealed address must not go in the public file."""
    text = str(environ.get("DIRECTORY_PRIVATE_DIR", "")).strip()
    if not text:
        return None
    folder = Path(text)
    return folder if (folder / ".git").exists() else None


def _secrets(private: Path, venue: Venue = HYPERLIQUID) -> Mapping:
    path = Path(private) / venue.private_file
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("traders", {})


def load(path: Path = None, private: Path = None,
         venue: Venue = HYPERLIQUID) -> List[Mapping]:
    """The list. With `private`, each Trader's sealed address and dossier are
    put back from the private folder; without it they are whatever the public
    file holds (nothing, in production)."""
    path = _path(venue) if path is None else Path(path)
    if not path.exists():
        return []
    held = list(json.loads(path.read_text(encoding="utf-8")).get("traders", []))
    if private is not None:
        secret = _secrets(private, venue)
        for one in held:
            one.update(secret.get(str(one["n"]), {}))
    return held


def save(traders: Iterable[Mapping], path: Path = None,
         private: Path = None, venue: Venue = HYPERLIQUID) -> None:
    """Save the list. With `private`, the sealed address and dossier go to the
    private folder and the public file holds neither; the public file is
    refused if it somehow still does."""
    path = _path(venue) if path is None else Path(path)
    everything = [dict(one) for one in traders]
    check({"traders": everything})
    if private is not None:
        hidden = {str(one["n"]): {name: one[name] for name in SECRET
                                  if name in one} for one in everything}
        everything = [{name: value for name, value in one.items()
                       if name not in SECRET} for one in everything]
        for one in everything:
            if any(name in one for name in SECRET):
                raise Refused("the public file would hold a secret")
        folder = Path(private)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / venue.private_file).write_text(json.dumps(
            {"version": 1, "traders": hidden}, indent=1, sort_keys=True) + "\n",
            encoding="utf-8")
    held = {"version": 1, "traders": everything}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(held, indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")


# --- the dossier: everything, readable only with the key ---------------------------


def _dossier(one: Mapping, key: bytes) -> dict:
    """The Trader's private file: its address and everything the inspection
    said, opened. Empty if there is none yet or the key does not open it."""
    if not one.get("dossier"):
        return {}
    opened = unseal(one["dossier"], key)
    return json.loads(opened) if opened else {}


def keep(one: dict, key: bytes, **more) -> None:
    """Add to the Trader's private file and seal it again. The file is sealed
    text in the repository, so it is as public as the sealed address is: it
    opens with the key and with nothing else."""
    held = _dossier(one, key)
    address = unseal(one["sealed"], key)
    held.setdefault("address", address)
    for name, value in more.items():
        if name == "tests":
            held.setdefault("tests", []).append(value)
        else:
            held[name] = value
    one["dossier"] = seal(json.dumps(held, sort_keys=True, default=str), key)


def open_dossier(one: Mapping, key: bytes) -> dict:
    return _dossier(one, key)


# --- the score -----------------------------------------------------------------


def wilson_low(passed: int, tests: int, z: float = plan.WILSON_Z) -> float:
    """The lower end of the Wilson interval for passed / tests."""
    if tests <= 0:
        return 0.0
    share = passed / tests
    centre = share + z * z / (2 * tests)
    spread = z * math.sqrt(share * (1 - share) / tests + z * z / (4 * tests ** 2))
    return max(0.0, (centre - spread) / (1 + z * z / tests))


def tally(trader: Mapping) -> Tuple[int, int]:
    """(passed, taken) over the Trader's taken tests."""
    tests = trader.get("tests", [])
    return sum(1 for one in tests if one["passed"]), len(tests)


def score(trader: Mapping) -> Optional[int]:
    passed, taken = tally(trader)
    if not taken:
        return None
    return int(round(plan.SCORE_OUT_OF * wilson_low(passed, taken)))


def ranked(traders: Iterable[Mapping]) -> List[Tuple[Optional[int], Mapping, Optional[int]]]:
    """`(rank, trader, score)`: scored Traders first, best score first, then
    the more tested, then the lower number; then those still waiting, in the
    order they joined, with no rank."""
    scored, waiting = [], []
    for one in traders:
        (scored if score(one) is not None else waiting).append(one)
    scored.sort(key=lambda one: (-score(one), -tally(one)[1], one["n"]))
    waiting.sort(key=lambda one: one["n"])
    out = [(place, one, score(one)) for place, one in enumerate(scored, 1)]
    return out + [(None, one, None) for one in waiting]


# --- reading a stretch of data ---------------------------------------------------


def from_flat(fills: Iterable[Mapping]) -> List[Mapping]:
    """Drop, per coin, the fills before the first one that began from a flat
    position. A stretch that starts mid-position would open with a closing
    fill, and the pairing would read it as opening the other way."""
    flat = set()
    out = []
    for one in sorted(fills, key=lambda one: one.get("time", 0)):
        coin = one.get("coin")
        if coin not in flat:
            try:
                start = float(one.get("startPosition"))
            except (TypeError, ValueError):
                start = None
            if start is None or start == 0.0:
                flat.add(coin)
            else:
                continue
        out.append(one)
    return out


def judge(raw: Mapping) -> Optional[Mapping]:
    """A taken test, or None if the data is not yet enough to take one.

    `{"passed", "trades", "days", "told"}`, where `told` is everything the
    inspection said, for the private dossier and nowhere public. The same inspection a run's records get,
    under the same assumptions; nothing here is tuned.
    """
    if len(raw["fills"]) < plan.FEWEST_FILLS:
        return None
    told = study.one_record(raw)
    if told.get("broke") or "stage" not in told:
        return None
    if told["stage"] in NOT_AN_ANSWER:
        return None
    days = (dt.date.fromisoformat(told["to"])
            - dt.date.fromisoformat(told["from"])).days
    return {"passed": told["stage"] == sheet_module.STAGE_CLEARED,
            "trades": int(told["trades"]), "days": int(days), "told": told,
            "profile": dict(told.get("profile") or {})}


# --- joining and testing ---------------------------------------------------------


def _hyperliquid_stretch(address: str, since: int, ends: int, how: Mapping):
    """One stretch of a Hyperliquid wallet: (taken test or None, fills)."""
    fills, bad_fills = fetch.fills_of(address, since, ends, **how)
    funding, bad_funding = fetch.funding_of(address, since, ends, **how)
    if bad_fills or bad_funding:
        raise Trouble("the venue answered with trouble")
    raw = {"address": address, "since": since, "until": ends,
           "fills": from_flat(fills), "funding": funding}
    return judge(raw), len(raw["fills"])


def refill(traders: List[dict], key: bytes, *, venue: Venue = HYPERLIQUID,
           out: Callable = print, **how) -> Mapping:
    """Give a Trader found before profiles existed the profile of the stretch
    it was found in: the same 180 days before its discovery, read again from
    the venue's public history with the key. The address is opened only in
    memory, as in a test, and goes nowhere. Hyperliquid's and HIP-3's wallets
    only; a Bettor is read another way and none was found before profiles."""
    counts = {"missing": 0, "filled": 0, "trouble": 0, "not_passing_now": 0}
    if venue.source not in ("hyperliquid", "hip3"):
        return counts
    for one in traders:
        if one.get("found_profile"):
            continue
        counts["missing"] += 1
        address = unseal(one["sealed"], key)
        if address is None:
            counts["trouble"] += 1
            out("{}: the key does not open it".format(label(one, venue)))
            continue
        ends = fetch._ms(dt.datetime.fromisoformat(one["found_at"]))
        since = ends - plan.HISTORY_DAYS * 86_400_000
        try:
            fills, bad_fills = fetch.fills_of(address, since, ends, **how)
            funding, bad_funding = fetch.funding_of(address, since, ends, **how)
            if bad_fills or bad_funding:
                raise Trouble("the venue answered with trouble")
            told = study.one_record({"address": address, "since": since,
                                     "until": ends, "fills": fills,
                                     "funding": funding})
        except Exception as broke:               # noqa: BLE001
            counts["trouble"] += 1
            out("{}: {}; not filled".format(label(one, venue),
                                            type(broke).__name__))
            continue
        made = told.get("profile")
        if not made:
            counts["trouble"] += 1
            out("{}: nothing to profile".format(label(one, venue)))
            continue
        one["found_profile"] = dict(made)
        keep(one, key, found_profile={"read_again": True,
                                      "verdict": told.get("verdict"),
                                      "profile": made})
        counts["filled"] += 1
        if told.get("verdict") != "proven":
            counts["not_passing_now"] += 1
    return counts


def opened_ms(opened: dt.datetime) -> int:
    return fetch._ms(opened)


def add(traders: List[dict], found: Iterable[str], run_id: str,
        opened: dt.datetime, key: bytes) -> int:
    """Put the addresses that passed in this run on the list, under new
    pseudonyms. A Trader already there is not added again, and the list stops
    at `plan.WATCH_MAX`. Returns how many joined."""
    held = {unseal(one["sealed"], key) for one in traders}
    joined = 0
    for item in found:
        # An address alone, or {"address", "told"}: what the inspection said
        # about it in the run it was found in, for its private file.
        address = item["address"] if isinstance(item, Mapping) else item
        told = item.get("told") if isinstance(item, Mapping) else None
        if address in held or len(traders) >= plan.WATCH_MAX:
            continue
        number = max([one["n"] for one in traders] + [0]) + 1
        one = {"n": number, "found_in": run_id, "found_at": opened.isoformat(),
               "sealed": seal(address, key), "since": opened_ms(opened),
               "tests": []}
        if told and told.get("profile"):
            one["found_profile"] = dict(told["profile"])
        keep(one, key, found={"run": run_id, "at": opened.isoformat(),
                              "told": told})
        traders.append(one)
        held.add(address)
        joined += 1
    return joined


class Trouble(Exception):
    """The venue answered with trouble; the Trader is not tested this week."""


def retest(traders: List[dict], key: bytes, until: dt.datetime, *,
           out: Callable = print, venue: Venue = HYPERLIQUID,
           stretch: Callable = None, **how) -> Mapping:
    """Test every Trader on the data since its last taken test, up to `until`.
    One Trader's trouble never stops another. Returns counts.

    `stretch(address, since_ms, until_ms)` reads and judges one stretch of
    one venue's data: a taken test (`passed`, `trades`, `days`, `told`,
    `fills`), None if the data is not yet enough, or raises `Trouble`. The
    default is Hyperliquid's own, which HIP-3 shares."""
    ends = fetch._ms(until)
    counts = {"followed": len(traders), "taken": 0, "passed": 0, "waiting": 0,
              "trouble": 0}
    for one in traders:
        address = unseal(one["sealed"], key)
        if address is None:
            counts["trouble"] += 1
            out("{}: the key does not open it".format(label(one, venue)))
            continue
        if ends <= one["since"]:
            counts["waiting"] += 1
            continue
        try:
            if stretch is not None:
                got = stretch(address, one["since"], ends)
                fills_count = None if got is None else got.pop("fills")
            else:
                got, fills_count = _hyperliquid_stretch(address, one["since"],
                                                        ends, how)
        except Trouble as why:
            counts["trouble"] += 1
            out("{}: {}; not tested".format(label(one, venue), why))
            continue
        except Exception as broke:               # noqa: BLE001
            counts["trouble"] += 1
            out("{}: {}".format(label(one, venue), type(broke).__name__))
            continue
        if got is None:
            counts["waiting"] += 1
            continue
        told = got.pop("told")
        if not got.get("profile"):
            got.pop("profile", None)
        got["at"] = until.date().isoformat()
        keep(one, key, tests={"at": got["at"], "from_ms": one["since"],
                              "to_ms": ends, "fills": fills_count,
                              "told": told, "passed": got["passed"]})
        one["tests"].append(got)
        one["since"] = ends
        counts["taken"] += 1
        counts["passed"] += 1 if got["passed"] else 0
    return counts
