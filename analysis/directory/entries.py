"""The directory's data: one entry per run, counts only.

An entry holds how many records a run looked at and how the pipeline's
verdicts fell across the whole sample. It cannot hold an address, a name, or a
number about any one record, and `check` is what refuses to save one that
does. The refusal is structural -- an allow-list of keys and a scan for
anything shaped like a wallet -- because "we will be careful" is not a control.
"""
import json
import re
from pathlib import Path
from typing import List, Mapping

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "data" / "directory" / "entries.json"

#: Published, finished, in two senses: statuses a run can end in.
PUBLISHED = "published"
PIPELINE_FAILED = "pipeline_failed"
TOO_FEW = "too_few"
NOT_RUN = "not_run"
#: Recorded and kept, and not shown anywhere yet: a venue's first runs, until
#: the owner has looked at them and said it may go live.
HELD = "held"
STATUSES = (PUBLISHED, PIPELINE_FAILED, TOO_FEW, NOT_RUN, HELD)

#: Every key an entry may have. Nothing else is saved.
KEYS = frozenset({
    "id", "source", "status", "opened_at", "window_minutes", "coin",
    "taken", "usable", "dropped_thin", "read_end_to_end", "verdicts",
    "stages", "said", "history_days", "spread", "variants",
    # added by the third wording of the plan (volume read); older runs lack them
    "fills_total", "trades_total", "trades_median", "span_days_median",
    # added by the watch list: how many of this run's passers joined it
    "watch_joined",
    # added by the second source: wallets with too many trades to read in a run
    "dropped_large"})

#: The volume counts. Totals across the sample and medians: never a minimum,
#: a maximum or anything else that would describe one record.
VOLUME = ("fills_total", "trades_total", "trades_median", "span_days_median")

#: Shaped like an on-chain address, or like a long hex string of any kind.
ADDRESS = re.compile(r"0x[0-9a-fA-F]{20,}|\b[0-9a-fA-F]{40,}\b")


class Refused(ValueError):
    """The entry would have held something it must never hold."""


def _walk(value, where=""):
    if isinstance(value, Mapping):
        for key, one in value.items():
            yield from _walk(key, where + "/key")
            yield from _walk(one, "{}/{}".format(where, key))
    elif isinstance(value, (list, tuple)):
        for number, one in enumerate(value):
            yield from _walk(one, "{}[{}]".format(where, number))
    else:
        yield where, value


def check(entry: Mapping) -> None:
    extra = set(entry) - KEYS
    if extra:
        raise Refused("keys an entry may not have: {}".format(sorted(extra)))
    if entry.get("status") not in STATUSES:
        raise Refused("status {!r} is not one of {}".format(
            entry.get("status"), STATUSES))
    for where, value in _walk(entry):
        if isinstance(value, str) and ADDRESS.search(value):
            raise Refused("something shaped like an address at {}".format(where))
    for key in VOLUME + ("watch_joined", "dropped_large"):
        if key in entry and (not isinstance(entry[key], int) or entry[key] < 0):
            raise Refused("{} must be a whole number, not negative".format(key))
    verdicts = entry.get("verdicts") or {}
    if sum(verdicts.values()) != entry.get("read_end_to_end", 0):
        raise Refused("verdicts add up to {} but {} were read end to end".format(
            sum(verdicts.values()), entry.get("read_end_to_end", 0)))
    if entry.get("read_end_to_end", 0) > entry.get("usable", 0):
        raise Refused("more records read than were usable")
    if (entry.get("usable", 0) + entry.get("dropped_thin", 0)
            + entry.get("dropped_large", 0) > entry.get("taken", 0)):
        raise Refused("usable plus dropped is more than were taken")


def load(path: Path = None) -> List[Mapping]:
    path = PATH if path is None else Path(path)
    if not path.exists():
        return []
    held = json.loads(path.read_text(encoding="utf-8"))
    return list(held.get("runs", []))


def append(entry: Mapping, path: Path = None) -> None:
    """Save a run. A run already recorded under the same id is not replaced:
    a window is one look, and re-rolling it is the thing the plan forbids."""
    path = PATH if path is None else Path(path)
    check(entry)
    runs = load(path)
    if any(one["id"] == entry["id"] for one in runs):
        raise Refused("run {} is already recorded".format(entry["id"]))
    runs.append(dict(entry))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "runs": runs}, indent=1,
                               sort_keys=True) + "\n", encoding="utf-8")
