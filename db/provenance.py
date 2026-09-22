"""Exactly which code, config and libraries a run used -- and how to get them back.

    python db/provenance.py show --decision 42           what made decision 42
    python db/provenance.py show --run 7 --config        a run, with its config text
    python db/provenance.py rebuild --run 7 --into DIR   the exact source tree of run 7

Captured when a run starts (db.journal.start_run):
  * the git commit, and whether the tree had uncommitted changes
  * if it had, the patch against that commit: tracked changes and untracked
    files, never git-ignored ones (.env, data/, logs/), so no secret or data file
    can enter the record
  * the exact bytes of the config file the process parsed, by sha256
  * Python, platform, SQLite and the library versions that change numbers

Commit + patch + config rebuild the tree byte for byte; `rebuild` does it and
verifies the config against its hash.
"""
import argparse
import hashlib
import importlib.metadata
import io
import json
import logging
import platform
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core import config as config_module  # noqa: E402
from core.config import CONFIG  # noqa: E402

log = logging.getLogger("db.provenance")

JOURNAL = CONFIG["journal"]
PACKAGES = ("pandas", "numpy", "alpaca-py", "pyarrow", "python-dotenv", "pytest")


class ProvenanceError(RuntimeError):
    pass


def sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Provenance:
    commit: str | None
    dirty: bool
    patch: str
    files: tuple
    config_path: str
    config_bytes: bytes
    environment: dict = field(default_factory=dict)

    @property
    def config_hash(self):
        return sha256(self.config_bytes)

    @property
    def patch_hash(self):
        return sha256(self.patch) if self.dirty else None


# ---------------------------------------------------------------- capturing

def _git(root, *args, ok=(0,)):
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if result.returncode not in ok:
        raise ProvenanceError(f"git {' '.join(args)} failed: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def _forbidden(path):
    """Secrets must never enter the record, even if someone un-ignores them."""
    name = Path(path).name
    return name == ".env" or (name.startswith(".env.") and name != ".env.example")


def git_state(root=PROJECT_ROOT):
    """(commit, dirty, patch, files) of the tree at `root`; commit is None outside git."""
    try:
        commit = _git(root, "rev-parse", "HEAD").decode().strip()
    except (ProvenanceError, FileNotFoundError):
        return None, False, "", ()

    tracked = _git(root, "diff", "HEAD", "--binary", "--no-color", "--no-ext-diff").decode("utf-8", "surrogateescape")
    untracked = [name for name in _git(root, "ls-files", "--others", "--exclude-standard", "-z").decode().split("\0") if name]
    changed = [name for name in _git(root, "diff", "HEAD", "--name-only", "-z").decode().split("\0") if name]

    parts = [tracked]
    for name in untracked:
        # a new file as a patch against /dev/null; exit status 1 means "differs"
        parts.append(_git(root, "diff", "--no-index", "--binary", "--no-color", "--", "/dev/null", name, ok=(0, 1))
                     .decode("utf-8", "surrogateescape"))
    patch = "".join(parts)
    files = tuple(sorted(set(changed) | set(untracked)))

    leaked = [name for name in files if _forbidden(name)]
    if leaked:
        raise ProvenanceError(f"refusing to record a patch that contains secrets: {leaked}")
    return commit, bool(files), patch, files


def environment():
    def version(name):
        try:
            return importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            return None

    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "sqlite": sqlite3.sqlite_version,
        "packages": {name: version(name) for name in PACKAGES},
    }


def _relative_config_path(path):
    path = Path(path).resolve()
    try:
        return path.relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def _pin():
    try:
        return git_state(PROJECT_ROOT)
    except ProvenanceError as error:            # e.g. an un-ignored secret: surfaced at capture
        return error


# The code this process runs is the code it loaded, not whatever is on disk
# later: a `git pull` or an edit under a running live loop must not rewrite its
# record. So the project's git state is pinned once, when the journal is first
# imported, and every run of this process is recorded against the pin.
PINNED = _pin()


def _project_state():
    if isinstance(PINNED, ProvenanceError):
        raise PINNED
    return PINNED


def capture(kind, root=PROJECT_ROOT, config_path=None, config_bytes=None):
    """Everything needed to say, and rebuild, exactly what this run executes."""
    if Path(root).resolve() == PROJECT_ROOT.resolve():
        commit, dirty, patch, files = _project_state()
        if git_state(root) != (commit, dirty, patch, files):
            message = "the code on disk changed after this process started"
            if kind in JOURNAL["require_clean_tree"]:
                raise ProvenanceError(f"{message}; restart it before a {kind} run")
            log.warning("%s; recording the code it loaded", message)
    else:
        commit, dirty, patch, files = git_state(root)

    if kind in JOURNAL["require_clean_tree"]:
        if commit is None:
            raise ProvenanceError(f"a {kind} run needs a git checkout, so its code can be named")
        if dirty:
            raise ProvenanceError(
                f"a {kind} run needs committed code; uncommitted: {', '.join(files[:8])}"
                + (" ..." if len(files) > 8 else "")
            )
    if len(patch.encode("utf-8", "surrogateescape")) > int(JOURNAL["max_patch_bytes"]):
        raise ProvenanceError(f"the uncommitted changes are larger than [journal].max_patch_bytes; commit them first")

    return Provenance(
        commit=commit,
        dirty=dirty,
        patch=patch,
        files=files,
        config_path=_relative_config_path(config_path or config_module.CONFIG_PATH),
        config_bytes=config_bytes if config_bytes is not None else config_module.CONFIG_BYTES,
        environment=environment(),
    )


def store(connection, provenance):
    """Write the config and patch rows a run points at (idempotent by hash)."""
    connection.execute(
        "INSERT OR IGNORE INTO configs (hash, content) VALUES (?, ?)",
        (provenance.config_hash, provenance.config_bytes.decode("utf-8")),
    )
    if provenance.dirty:
        connection.execute(
            "INSERT OR IGNORE INTO code_patches (hash, patch, files) VALUES (?, ?, ?)",
            (provenance.patch_hash, provenance.patch, json.dumps(list(provenance.files))),
        )


# ---------------------------------------------------------------- reading it back

def run_provenance(connection, run_id):
    row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise ProvenanceError(f"no run {run_id}")
    config = connection.execute("SELECT content FROM configs WHERE hash = ?", (row["config_hash"],)).fetchone()
    patch = connection.execute("SELECT patch, files FROM code_patches WHERE hash = ?", (row["code_patch_hash"],)).fetchone()
    return {
        "run_id": row["id"],
        "kind": row["kind"],
        "started_at": row["started_at"],
        "git_commit": row["git_commit"],
        "git_dirty": bool(row["git_dirty"]),
        "patched_files": json.loads(patch["files"]) if patch else [],
        "patch": patch["patch"] if patch else "",
        "config_hash": row["config_hash"],
        "config_path": row["config_path"],
        "config": config["content"] if config else None,
        "environment": json.loads(row["environment"] or "{}"),
    }


def decision_provenance(connection, decision_id):
    row = connection.execute("SELECT run_id, symbol, decided_at, action FROM decisions WHERE id = ?",
                             (decision_id,)).fetchone()
    if row is None:
        raise ProvenanceError(f"no decision {decision_id}")
    return {"decision_id": decision_id, "symbol": row["symbol"], "decided_at": row["decided_at"],
            "action": row["action"], **run_provenance(connection, row["run_id"])}


def reconstruct(connection, run_id, destination, repo=PROJECT_ROOT):
    """Rebuild the exact source tree a run executed, into an empty directory."""
    info = run_provenance(connection, run_id)
    if not info["git_commit"]:
        raise ProvenanceError(f"run {run_id} was not started from a git checkout; its code cannot be rebuilt")

    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise ProvenanceError(f"{destination} is not empty")

    archive = _git(repo, "archive", "--format=tar", info["git_commit"])
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(destination, filter="data")        # no absolute paths or links out of the tree
        else:
            tar.extractall(destination)

    if info["git_dirty"]:
        # a private repository, so the patch applies relative to `destination`
        # and never to any repository that happens to contain it
        subprocess.run(["git", "init", "-q", str(destination)], check=True, capture_output=True)
        with tempfile.NamedTemporaryFile("w", suffix=".patch", delete=False, encoding="utf-8",
                                         errors="surrogateescape") as handle:
            handle.write(info["patch"])
        try:
            _git(destination, "apply", "--binary", "--whitespace=nowarn", handle.name)
        finally:
            Path(handle.name).unlink()
            shutil.rmtree(destination / ".git")

    # The config the run parsed is the truth, even where the tree's copy differs
    # (a TRADING_AI_CONFIG override, or an edit between loading and pinning).
    config_path = Path(info["config_path"] or "config.toml")
    target = destination / config_path if not config_path.is_absolute() else destination / config_path.name
    if info["config"] is not None:
        used = info["config"].encode("utf-8")
        if target.exists() and target.read_bytes() != used:
            log.warning("%s in the rebuilt tree differs from the config run %d used; writing the one it used",
                        config_path, run_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(used)
        if sha256(target.read_bytes()) != info["config_hash"]:
            raise ProvenanceError(f"run {run_id}: the stored config does not match its hash")
    return destination


# ---------------------------------------------------------------- command line

def main():
    from db.database import open_database

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    show = sub.add_parser("show", help="the provenance of a decision or a run")
    target = show.add_mutually_exclusive_group(required=True)
    target.add_argument("--decision", type=int)
    target.add_argument("--run", type=int)
    show.add_argument("--config", action="store_true", help="also print the config text")
    show.add_argument("--patch", action="store_true", help="also print the uncommitted changes")
    rebuild = sub.add_parser("rebuild", help="rebuild a run's exact source tree")
    rebuild.add_argument("--run", type=int, required=True)
    rebuild.add_argument("--into", required=True)
    for command in (show, rebuild):
        command.add_argument("--backtest", action="store_true", help="the backtest database")
    args = parser.parse_args()

    connection = open_database(backtest=args.backtest)
    if args.command == "rebuild":
        path = reconstruct(connection, args.run, args.into)
        log.info("Rebuilt run %d into %s", args.run, path)
        return

    info = decision_provenance(connection, args.decision) if args.decision else run_provenance(connection, args.run)
    if args.decision:
        log.info("Decision %d: %s %s at %s", info["decision_id"], info["action"], info["symbol"], info["decided_at"])
    log.info("Run %d (%s) started %s", info["run_id"], info["kind"], info["started_at"])
    log.info("Code   : commit %s%s", info["git_commit"] or "(no git)",
             f" + uncommitted changes to {', '.join(info['patched_files'])}" if info["git_dirty"] else " (clean)")
    log.info("Config : %s sha256 %s", info["config_path"], info["config_hash"])
    env = info["environment"]
    if env:
        packages = ", ".join(f"{k} {v}" for k, v in env.get("packages", {}).items() if v)
        log.info("Runtime: Python %s, SQLite %s, %s | %s", env.get("python"), env.get("sqlite"), env.get("platform"), packages)
    if args.config and info["config"]:
        log.info("\n%s", info["config"])
    if args.patch and info["patch"]:
        log.info("\n%s", info["patch"])


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "provenance")
