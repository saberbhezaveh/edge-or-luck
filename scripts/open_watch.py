"""Open the private file of every Trader on the watch list.

    cd ~/qarbeq-private && git pull && cd ~/trading-ai && \\
        .venv/bin/python -m scripts.open_watch

The sealed addresses and dossiers are in the private repository, cloned at
~/qarbeq-private; the public repository holds neither. Asks for the key (DIRECTORY_KEY) without showing it, opens every Trader's
sealed dossier -- the address, and everything the inspection said about it at
the discovery and at every test -- prints a summary, and writes the whole of it
to `private/watch-list.md`, which git ignores. Nothing is sent anywhere. The
key is never written down by this script, and must never be sent to anybody.
"""
import getpass
import json
import sys
from pathlib import Path
from typing import Callable, Mapping

from analysis.directory import plan, traders

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "private" / "watch-list.md"

#: Where the private repository is cloned on the owner's computer.
PRIVATE = Path.home() / "qarbeq-private"


def report(held, key: bytes) -> str:
    lines = ["# The watch list, private", "",
             "Addresses and everything the inspection said. Do not publish, "
             "do not commit, do not send.", ""]
    for place, one, points in traders.ranked(held):
        file = traders.open_dossier(one, key)
        passed, taken = traders.tally(one)
        lines += ["## {} (rank {}, score {})".format(
            traders.label(one), place if place else "-",
            points if points is not None else "-"), "",
            "* address: `{}`".format(file.get("address", "cannot be opened")),
            "* found: {} ({})".format(one["found_at"][:10], one["found_in"]),
            "* tests passed: {} of {}".format(passed, taken), ""]
        found = (file.get("found") or {}).get("told") or {}
        if found:
            lines += ["Discovery, line by line: " + json.dumps(
                found.get("lines", {}), sort_keys=True), ""]
        for test in file.get("tests", []):
            told = test.get("told") or {}
            lines += ["* test ending {}: {} fills, stage {}, {}".format(
                test.get("at"), test.get("fills"), told.get("stage"),
                "PASSED" if test.get("passed") else "did not pass"),
                "  * lines: " + json.dumps(told.get("lines", {}),
                                           sort_keys=True)]
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv=None, ask: Callable = getpass.getpass,
         path: Path = None, out: Path = None, private: Path = None) -> int:
    folder = PRIVATE if private is None else Path(private)
    if not (folder / traders.PRIVATE_FILE).exists():
        print("The private folder {} is missing. Clone the private repository "
              "there, or `git pull` in it.".format(folder))
        return 1
    held = traders.load(path, private=folder)
    if not held:
        print("Nobody is on the watch list yet.")
        return 0
    key = traders.key_from({plan.WATCH_KEY: ask("Key (not shown): ")})
    if key is None:
        print("That is not a key.")
        return 1
    opened = sum(1 for one in held if traders.open_dossier(one, key))
    if not opened:
        print("The key does not open anything. Is it the one in GitHub?")
        return 1
    target = OUT if out is None else Path(out)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report(held, key), encoding="utf-8")
    print("{} of {} files opened. Written to {}".format(
        opened, len(held), target))
    for place, one, points in traders.ranked(held):
        print("{:10s} score {:>4}  {}".format(
            traders.label(one), "-" if points is None else points,
            traders.open_dossier(one, key).get("address", "?")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
