"""The trading record: one SQLite file, schema managed by numbered migrations.

    python db/database.py              create / upgrade the configured database
    python db/database.py --backtest   the same for the backtest database
    python db/database.py --dump       rewrite db/schema.sql from the migrations

db/migrations/NNNN_name.sql are the source of truth; db/schema.sql is a
generated, readable copy (a test fails if the two drift apart). The schema
version lives in SQLite's own `PRAGMA user_version`. Each migration runs in one
transaction together with its version bump, so a failing migration leaves the
database exactly as it was.
"""
import argparse
import hashlib
import logging
import re
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG, project_path  # noqa: E402

log = logging.getLogger("db.database")

DATABASE = CONFIG["database"]
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"
_MIGRATION_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


class MigrationError(RuntimeError):
    pass


def _version_tuple(text):
    return tuple(int(part) for part in str(text).split("."))


def check_sqlite_version(minimum=None):
    minimum = minimum or DATABASE["min_sqlite_version"]
    if _version_tuple(sqlite3.sqlite_version) < _version_tuple(minimum):
        raise RuntimeError(
            f"SQLite {sqlite3.sqlite_version} is too old; the schema needs {minimum} (STRICT tables)"
        )


def database_path(backtest=False):
    return project_path(DATABASE["backtest_path"] if backtest else DATABASE["path"])


def connect(path=None, backtest=False):
    """Open the database with the settings every connection must have.

    Autocommit mode (isolation_level=None): transactions are explicit, so a
    migration's BEGIN/COMMIT is never interleaved with Python's implicit ones.
    """
    check_sqlite_version()
    path = Path(path) if path is not None else database_path(backtest)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), isolation_level=None, timeout=DATABASE["busy_timeout_ms"] / 1000)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute(f"PRAGMA busy_timeout = {int(DATABASE['busy_timeout_ms'])}")
    if str(path) != ":memory:":
        connection.execute("PRAGMA journal_mode = WAL")      # the stream and the main loop can read at once
        connection.execute("PRAGMA synchronous = NORMAL")
    return connection


def migrations(directory=None):
    """(version, path) for every migration file, in order, with no gaps."""
    directory = Path(directory or MIGRATIONS_DIR)
    found = []
    for path in sorted(directory.glob("*.sql")):
        match = _MIGRATION_NAME.match(path.name)
        if not match:
            raise MigrationError(f"badly named migration {path.name}; expected NNNN_name.sql")
        found.append((int(match.group(1)), path))
    versions = [version for version, _ in found]
    if versions != list(range(1, len(versions) + 1)):
        raise MigrationError(f"migrations must be numbered 1, 2, 3, ... without gaps: {versions}")
    return found


def current_version(connection):
    return connection.execute("PRAGMA user_version").fetchone()[0]


def latest_version(directory=None):
    found = migrations(directory)
    return found[-1][0] if found else 0


def migrate(connection, directory=None):
    """Apply every pending migration; return the versions applied."""
    applied = []
    version = current_version(connection)
    known = latest_version(directory)
    if version > known:
        raise MigrationError(f"database is at version {version}, newer than this code ({known})")

    for number, path in migrations(directory):
        if number <= version:
            continue
        script = path.read_text()
        try:
            connection.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {number};\nCOMMIT;")
        except sqlite3.Error as error:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise MigrationError(f"{path.name} failed and was rolled back: {error}") from error
        log.info("Applied migration %s", path.name)
        applied.append(number)
    return applied


def open_database(path=None, backtest=False):
    """Connect and bring the schema up to date."""
    connection = connect(path, backtest)
    migrate(connection)
    return connection


def schema_text(connection):
    """The schema as SQLite holds it: a stable, comparable text."""
    rows = connection.execute(
        "SELECT type, name, sql FROM sqlite_master "
        "WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' "
        "ORDER BY CASE type WHEN 'table' THEN 0 WHEN 'index' THEN 1 WHEN 'trigger' THEN 2 ELSE 3 END, name"
    ).fetchall()
    return "\n\n".join(f"{row['sql'].strip()};" for row in rows) + "\n"


def generated_schema(directory=None):
    """schema.sql's expected content: the header plus the migrated schema."""
    connection = connect(":memory:")
    migrate(connection, directory)
    body = schema_text(connection)
    version = current_version(connection)
    return (
        "-- GENERATED by `python db/database.py --dump`. Do not edit.\n"
        "-- The source of truth is db/migrations/; this file is the schema they produce,\n"
        f"-- at version {version}, for reading.\n\n" + body
    )


def config_hash(text=None):
    text = text if text is not None else (PROJECT_ROOT / "config.toml").read_text()
    return hashlib.sha256(text.encode()).hexdigest()


def tables(connection):
    return [row["name"] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--backtest", action="store_true", help="the backtest database instead of the trading one")
    parser.add_argument("--dump", action="store_true", help="rewrite db/schema.sql from the migrations")
    args = parser.parse_args()

    if args.dump:
        SCHEMA_FILE.write_text(generated_schema())
        log.info("Wrote %s", SCHEMA_FILE)
        return

    path = database_path(args.backtest)
    connection = connect(path)
    before = current_version(connection)
    applied = migrate(connection)
    names = tables(connection)
    log.info("%s | SQLite %s | schema version %d -> %d | applied %s",
             path, sqlite3.sqlite_version, before, current_version(connection), applied or "nothing")
    log.info("%d tables: %s", len(names), ", ".join(names))


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "database")
