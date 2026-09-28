"""The window nobody is allowed to look at yet.

    python analysis/out_of_sample.py status
    python analysis/out_of_sample.py open --reason "..." --confirm

A backtest can always be made to look good on data you have already seen. The
only defence is a slice of history that no decision was ever tuned against, and
the only way that slice keeps its power is if it is genuinely untouched -- which
means the honesty has to be mechanical, not a promise.

Three properties, borrowed from the kill switch because they are the same
problem:

**The window is in config, fixed before any result is known.** Choosing the
holdout after seeing which window flatters a hypothesis is the oldest way to
cheat at this, and it does not feel like cheating at the time.

**In-sample is the default everywhere.** `in_sample()` is what analysis reads;
getting at the held-out rows takes a different function, an explicit argument
and a reason. A default that silently includes the holdout would be spent
within a week and nobody would notice.

**Every opening is recorded, permanently, before the rows are handed over.** A
holdout is a one-shot resource: once a hypothesis has been adjusted in light of
it, it is in-sample forever. So the ledger is append-only and the count is
printed by `status` -- you cannot claim to have looked once unless looking is
written down.

What this module does NOT do is decide whether the test is worth running. As of
2026-09-28 it is not: see `docs/hypotheses.md`, where the power analysis says
31 symbols cannot settle any of the four pre-registered claims no matter how
long the window is, because the limit is the number of symbols and not the
number of trades. Sealing it is still right. Spending it would not be.
"""
import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd                                        # noqa: E402

from core.config import CONFIG, project_path               # noqa: E402
from core.timestamps import now, utc                       # noqa: E402

log = logging.getLogger("analysis.out_of_sample")

HOLDOUT = CONFIG["backtest"]["out_of_sample"]
STAMP = "entry_timestamp"


class Sealed(Exception):
    """Raised when held-out rows are asked for without saying why."""


def starts():
    """The first moment that belongs to the holdout."""
    return pd.Timestamp(HOLDOUT["starts"], tz="UTC")


def ledger_path():
    return project_path(HOLDOUT["ledger"])


def openings():
    """Every time the holdout has been opened, oldest first."""
    path = ledger_path()
    if not path.exists():
        return []
    return [line for line in path.read_text().splitlines()
            if line.startswith("| 20")]


def sealed_symbols():
    """Names held out entirely. The stronger seal, and empty until one is downloaded."""
    return {name.upper() for name in HOLDOUT.get("symbols", [])}


def split(frame, column=STAMP, symbol_column="symbol"):
    """(what may be studied, what may not).

    A row is held out if it falls inside the date window OR belongs to a held-out
    symbol. The two seals answer different failure modes: the date protects
    claims made from now on, and unseen symbols are the only clean test for
    claims that were formed while looking at the whole cached range -- which the
    ones in docs/hypotheses.md were.
    """
    if frame is None or frame.empty:
        return frame, frame
    withheld = frame[column] >= starts()
    names = sealed_symbols()
    if names and symbol_column in frame:
        withheld = withheld | frame[symbol_column].str.upper().isin(names)
    return frame[~withheld], frame[withheld]


def in_sample(frame, column=STAMP, quiet=False):
    """The only rows analysis is allowed to read. This is the default path."""
    studied, withheld = split(frame, column)
    if not quiet and withheld is not None and len(withheld):
        names = sealed_symbols()
        log.info(f"out-of-sample: {len(withheld):,} rows withheld "
                 f"(from {HOLDOUT['starts']} onward"
                 f"{', and ' + ', '.join(sorted(names)) if names else ''}); "
                 f"{len(studied):,} rows in sample")
    return studied


def held_out(frame, reason=None, confirm=False, column=STAMP):
    """The held-out rows -- which costs the holdout, so it is recorded first.

    Refuses without a reason and an explicit confirmation, and writes the
    opening to the ledger BEFORE returning anything, so an opening that crashes
    half way through is still on the record. A holdout you can open by accident
    is not a holdout.
    """
    if not confirm or not reason:
        raise Sealed(
            f"The window from {HOLDOUT['starts']} is sealed. Opening it spends it: once a "
            f"hypothesis has been adjusted in light of these rows they are in-sample "
            f"forever. Pass reason= and confirm=True, and expect it in {HOLDOUT['ledger']}."
        )
    _, withheld = split(frame, column)
    record(reason, 0 if withheld is None else len(withheld))
    return withheld


def record(reason, rows, at=None):
    """Append one opening to the ledger, creating it if this is the first."""
    from db.provenance import git_state

    commit, dirty, _, _ = git_state()
    path = ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(
            "# Out-of-sample ledger\n\n"
            "Every time the held-out window has been opened. Append-only by hand and by\n"
            "`analysis/out_of_sample.py`; a line here means those rows are in-sample from\n"
            "then on. An empty table is the healthy state.\n\n"
            "| when (UTC) | rows | commit | reason |\n|---|---|---|---|\n")
    stamp = utc(at or now())
    mark = f"{commit[:12] if commit else 'no-git'}{'+dirty' if dirty else ''}"
    with path.open("a") as ledger:
        ledger.write(f"| {stamp} | {rows} | {mark} | {reason} |\n")
    log.warning(f"OUT-OF-SAMPLE OPENED: {rows:,} rows, reason {reason!r}, written to {path}")


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="The held-out window, and whether it is intact.")
    parser.add_argument("command", choices=["status", "open"])
    parser.add_argument("--reason", default=None, help="why the holdout is being spent")
    parser.add_argument("--confirm", action="store_true")
    arguments = parser.parse_args()
    setup_logging()

    from analysis.sweep_report import load

    frame = load(include_held_out=True)
    log.info("=" * 78)
    log.info(f"OUT-OF-SAMPLE WINDOW: {HOLDOUT['starts']} onward")
    log.info("=" * 78)
    if frame is not None:
        studied, withheld = split(frame)
        log.info(f"in sample : {len(studied):,} signals  "
                 f"({studied[STAMP].min():%Y-%m-%d} to {studied[STAMP].max():%Y-%m-%d})")
        log.info(f"held out  : {len(withheld):,} signals  "
                 f"({withheld[STAMP].min():%Y-%m-%d} to {withheld[STAMP].max():%Y-%m-%d})")
    used = openings()
    names = ", ".join(sorted(sealed_symbols()))
    log.info(f"symbols   : {names or 'NONE held out yet — the claims in docs/hypotheses.md need some'}")
    log.info(f"openings  : {len(used)} — {'INTACT' if not used else 'SPENT'}")
    for line in used:
        log.info(f"    {line}")
    log.info(f"reason it is sealed: {HOLDOUT['why']}")

    if arguments.command == "open":
        if frame is None:
            log.error("no sweep to open")
            return
        rows = held_out(frame, reason=arguments.reason, confirm=arguments.confirm)
        log.warning(f"{len(rows):,} held-out rows released. They are in-sample from now on.")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "out_of_sample")
