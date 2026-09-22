"""Every decision can be traced to the exact code, config and libraries behind it."""
import json
import subprocess
from pathlib import Path

import pandas as pd
import pytest

import db.provenance as provenance
from db import journal
from db.database import connect, migrate
from db.provenance import Provenance, ProvenanceError, capture, git_state, reconstruct

T0 = pd.Timestamp("2026-07-28 14:00", tz="UTC")


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t",
                           "-c", "commit.gpgsign=false", *args], check=True, capture_output=True).stdout


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "engine").mkdir(parents=True)
    (root / "engine" / "signal.py").write_text("THRESHOLD = 25\n")
    (root / "engine" / "old.py").write_text("print('old')\n")
    (root / "config.toml").write_text("[entry]\nmin_mtf_score = 25\n")
    (root / ".gitignore").write_text(".env\ndata/\n")
    (root / ".env.example").write_text("ALPACA_API_KEY=\n")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    return root


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


def tree(root):
    """{path: bytes} of a tree. In a repository: tracked + untracked, nothing ignored
    (what a rebuild must reproduce). Elsewhere, e.g. a rebuild: every file."""
    if (root / ".git").exists():
        listed = git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z").decode().split("\0")
        return {name: (root / name).read_bytes() for name in listed if name and (root / name).exists()}
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def record(db, kind, repo, config_bytes=None):
    state = capture(kind, root=repo, config_path=repo / "config.toml",
                    config_bytes=config_bytes if config_bytes is not None else (repo / "config.toml").read_bytes())
    return journal.start_run(db, kind, started_at=T0, provenance=state), state


# ---------------------------------------------------------------- what is captured

def test_a_clean_checkout_is_its_commit(repo):
    commit, dirty, patch, files = git_state(repo)
    assert commit == git(repo, "rev-parse", "HEAD").decode().strip()
    assert (dirty, patch, files) == (False, "", ())


def test_every_kind_of_uncommitted_change_is_captured(repo):
    (repo / "engine" / "signal.py").write_text("THRESHOLD = 30\n")        # modified
    (repo / "engine" / "new.py").write_text("NEW = True\n")               # untracked
    (repo / "engine" / "old.py").unlink()                                 # deleted
    (repo / "notes.md").write_text("staged\n")
    git(repo, "add", "notes.md")                                          # staged, not committed
    _, dirty, patch, files = git_state(repo)
    assert dirty
    assert files == ("engine/new.py", "engine/old.py", "engine/signal.py", "notes.md")
    assert "THRESHOLD = 30" in patch and "NEW = True" in patch


def test_ignored_files_and_secrets_never_enter_the_record(repo):
    (repo / ".env").write_text("ALPACA_SECRET_KEY=never-store-me\n")
    (repo / "data").mkdir()
    (repo / "data" / "bars.parquet").write_bytes(b"\x00" * 64)
    (repo / "engine" / "signal.py").write_text("THRESHOLD = 30\n")
    _, _, patch, files = git_state(repo)
    assert files == ("engine/signal.py",)
    assert "never-store-me" not in patch


def test_an_unignored_secret_file_is_refused(repo):
    (repo / ".env.production").write_text("ALPACA_SECRET_KEY=never-store-me\n")
    with pytest.raises(ProvenanceError, match="secrets"):
        git_state(repo)


def test_outside_git_there_is_no_commit(tmp_path):
    assert git_state(tmp_path) == (None, False, "", ())


def test_the_runtime_is_recorded():
    env = provenance.environment()
    assert env["python"] and env["sqlite"] and env["packages"]["pandas"]


# ---------------------------------------------------------------- policy

@pytest.mark.parametrize("kind", ["paper", "live"])
def test_paper_and_live_refuse_uncommitted_code(repo, kind):
    (repo / "engine" / "signal.py").write_text("THRESHOLD = 30\n")
    with pytest.raises(ProvenanceError, match="needs committed code"):
        capture(kind, root=repo)


@pytest.mark.parametrize("kind", ["paper", "live"])
def test_paper_and_live_refuse_code_without_git(tmp_path, kind):
    with pytest.raises(ProvenanceError, match="needs a git checkout"):
        capture(kind, root=tmp_path)


@pytest.mark.parametrize("kind", ["backtest", "research", "scan", "test"])
def test_other_runs_may_be_dirty_and_keep_their_patch(repo, kind):
    (repo / "engine" / "signal.py").write_text("THRESHOLD = 30\n")
    state = capture(kind, root=repo)
    assert state.dirty and state.patch_hash


def test_a_huge_uncommitted_change_is_refused(repo, monkeypatch):
    monkeypatch.setattr(provenance, "JOURNAL", {**provenance.JOURNAL, "max_patch_bytes": 100})
    (repo / "engine" / "big.py").write_text("x = 1\n" * 100)
    with pytest.raises(ProvenanceError, match="max_patch_bytes"):
        capture("research", root=repo)


def test_a_paper_run_is_refused_before_anything_is_written(repo, db):
    (repo / "engine" / "signal.py").write_text("THRESHOLD = 30\n")
    with pytest.raises(ProvenanceError):
        journal.start_run(db, "paper", provenance=capture("paper", root=repo))
    assert db.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0


# ---------------------------------------------------------------- the process runs the code it loaded

def test_code_changed_under_a_running_process_is_caught(monkeypatch):
    pinned = ("a" * 40, False, "", ())
    monkeypatch.setattr(provenance, "PINNED", pinned)
    monkeypatch.setattr(provenance, "git_state", lambda root=None: ("b" * 40, False, "", ()))
    with pytest.raises(ProvenanceError, match="restart it"):
        capture("paper")
    state = capture("research")                                     # recorded, with a warning
    assert state.commit == "a" * 40                                 # the code it loaded, not the disk


# ---------------------------------------------------------------- the record

def test_a_run_records_its_commit_patch_config_and_runtime(repo, db):
    (repo / "engine" / "signal.py").write_text("THRESHOLD = 30\n")
    run_id, state = record(db, "research", repo)
    row = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    assert row["git_commit"] == state.commit and row["git_dirty"] == 1
    assert row["code_patch_hash"] == state.patch_hash
    assert row["config_hash"] == provenance.sha256((repo / "config.toml").read_bytes())
    stored = db.execute("SELECT content FROM configs WHERE hash = ?", (row["config_hash"],)).fetchone()[0]
    assert stored == (repo / "config.toml").read_text()
    assert json.loads(row["environment"])["python"]


def test_the_same_config_and_patch_are_stored_once(repo, db):
    (repo / "engine" / "signal.py").write_text("THRESHOLD = 30\n")
    record(db, "research", repo)
    record(db, "research", repo)
    assert db.execute("SELECT COUNT(*) FROM configs").fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM code_patches").fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 2


def test_a_run_s_provenance_can_never_be_changed(repo, db):
    import sqlite3

    run_id, _ = record(db, "research", repo)
    for column, value in [("git_commit", "c" * 40), ("config_hash", "d" * 64), ("environment", "{}")]:
        with pytest.raises(sqlite3.IntegrityError, match="only status"):
            db.execute(f"UPDATE runs SET {column} = ? WHERE id = ?", (value, run_id))


def test_every_decision_names_its_version(repo, db):
    from db.provenance import decision_provenance

    (repo / "engine" / "signal.py").write_text("THRESHOLD = 30\n")
    run_id, state = record(db, "research", repo)
    plan = {"action": "WAIT", "reasons": ["x"], "risk_plan": None, "mtf": {}, "data_as_of": T0}
    decision_id, _ = journal.record_plan(db, run_id, "AAPL", plan, decided_at=T0)

    view = db.execute("SELECT * FROM decision_provenance WHERE decision_id = ?", (decision_id,)).fetchone()
    assert view["git_commit"] == state.commit and view["config_hash"] == state.config_hash
    assert json.loads(view["patched_files"]) == ["engine/signal.py"]

    info = decision_provenance(db, decision_id)
    assert info["symbol"] == "AAPL" and "THRESHOLD = 30" in info["patch"]
    assert info["config"] == (repo / "config.toml").read_text()


# ---------------------------------------------------------------- and rebuilt, byte for byte

def test_a_clean_run_is_rebuilt_exactly(repo, db, tmp_path):
    run_id, _ = record(db, "research", repo)
    rebuilt = reconstruct(db, run_id, tmp_path / "rebuilt", repo=repo)
    assert tree(rebuilt) == tree(repo)


def test_a_dirty_run_is_rebuilt_exactly(repo, db, tmp_path):
    (repo / "engine" / "signal.py").write_text("THRESHOLD = 30\n")
    (repo / "engine" / "new.py").write_text("NEW = True\n")
    (repo / "engine" / "old.py").unlink()
    (repo / "engine" / "weights.bin").write_bytes(bytes(range(256)) * 4)
    (repo / "config.toml").write_text("[entry]\nmin_mtf_score = 35\n")
    run_id, _ = record(db, "research", repo)

    rebuilt = reconstruct(db, run_id, tmp_path / "rebuilt", repo=repo)
    assert tree(rebuilt) == tree(repo)
    assert not (rebuilt / "engine" / "old.py").exists()
    assert not (rebuilt / ".git").exists()


def test_an_old_run_is_rebuilt_as_it_was_not_as_the_code_is_now(repo, db, tmp_path):
    (repo / "engine" / "signal.py").write_text("THRESHOLD = 30\n")
    run_id, _ = record(db, "research", repo)
    before = tree(repo)

    (repo / "engine" / "signal.py").write_text("THRESHOLD = 99\n")
    git(repo, "commit", "-q", "-am", "later")
    record(db, "research", repo)

    rebuilt = reconstruct(db, run_id, tmp_path / "rebuilt", repo=repo)
    assert tree(rebuilt) == before
    assert (rebuilt / "engine" / "signal.py").read_text() == "THRESHOLD = 30\n"


def test_the_rebuild_uses_the_config_the_run_parsed(repo, db, tmp_path):
    """Even when the file in the tree differs, e.g. edited after it was loaded."""
    used = b"[entry]\nmin_mtf_score = 40\n"
    run_id, _ = record(db, "research", repo, config_bytes=used)
    rebuilt = reconstruct(db, run_id, tmp_path / "rebuilt", repo=repo)
    assert (rebuilt / "config.toml").read_bytes() == used


def test_the_rebuild_needs_an_empty_directory(repo, db, tmp_path):
    run_id, _ = record(db, "research", repo)
    target = tmp_path / "busy"
    target.mkdir()
    (target / "x").write_text("x")
    with pytest.raises(ProvenanceError, match="not empty"):
        reconstruct(db, run_id, target, repo=repo)


def test_a_run_without_git_cannot_be_rebuilt(db, tmp_path):
    state = Provenance(commit=None, dirty=False, patch="", files=(), config_path="config.toml",
                       config_bytes=b"[x]\n")
    run_id = journal.start_run(db, "research", started_at=T0, provenance=state)
    with pytest.raises(ProvenanceError, match="cannot be rebuilt"):
        reconstruct(db, run_id, tmp_path / "rebuilt")


# ---------------------------------------------------------------- the command line

def test_the_show_command(repo, db, monkeypatch, caplog):
    (repo / "engine" / "signal.py").write_text("THRESHOLD = 30\n")
    run_id, state = record(db, "research", repo)
    decision_id, _ = journal.record_plan(db, run_id, "AAPL", {"action": "WAIT", "reasons": [], "risk_plan": None,
                                                              "mtf": {}, "data_as_of": T0}, decided_at=T0)
    monkeypatch.setattr("db.database.open_database", lambda backtest=False: db)
    monkeypatch.setattr("sys.argv", ["provenance.py", "show", "--decision", str(decision_id)])
    with caplog.at_level("INFO", logger="db.provenance"):
        provenance.main()
    text = caplog.text
    assert state.commit in text and "engine/signal.py" in text and state.config_hash in text
