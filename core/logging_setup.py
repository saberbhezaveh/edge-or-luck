"""Structured logging for every entry point.

Console: INFO lines exactly as the reports read (stdout); WARNING and above go
to stderr with the level name.
File: logs/<prefix>_<UTC date>.log with UTC ISO timestamp, level, run id and
module on every line, including tracebacks of crashes.

Library modules only do ``log = logging.getLogger("<package.module>")``.
Scripts call ``run_main(main, "<name>")`` (or ``setup_logging`` once).
"""
import logging
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone

from core.config import CONFIG, DEFAULT_CONFIG_PATH, project_path

LOG_CONFIG = CONFIG["logging"]
RUN_ID = uuid.uuid4().hex[:8]
_DECORATION = re.compile(r"^[\s=\-]*$")
_configured = False


class _UTCFormatter(logging.Formatter):
    converter = time.gmtime

    def formatTime(self, record, datefmt=None):
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S", self.converter(record.created))
        return f"{stamp}.{int(record.msecs):03d}Z"


class _RunContext(logging.Filter):
    def filter(self, record):
        record.run_id = RUN_ID
        return True


class _SkipDecoration(logging.Filter):
    """Keep blank lines and ==== / ---- rulers out of the log file."""

    def filter(self, record):
        return not (record.levelno == logging.INFO and _DECORATION.match(record.getMessage()))


class _MaxLevel(logging.Filter):
    def __init__(self, level):
        super().__init__()
        self.level = level

    def filter(self, record):
        return record.levelno < self.level


def log_file_path(now=None):
    now = now or datetime.now(timezone.utc)
    return project_path(LOG_CONFIG["dir"]) / f"{LOG_CONFIG['file_prefix']}_{now:%Y-%m-%d}.log"


def setup_logging(run_name="trading-ai", console=True):
    """Configure the root logger once per process; returns the run logger."""
    global _configured
    run_log = logging.getLogger("run")
    if _configured:
        return run_log

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    path = log_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(path, encoding="utf-8")
    file_handler.setLevel(LOG_CONFIG["file_level"])
    file_handler.setFormatter(_UTCFormatter(
        "%(asctime)s | %(levelname)-7s | run=%(run_id)s | %(name)s | %(message)s"
    ))
    file_handler.addFilter(_RunContext())
    file_handler.addFilter(_SkipDecoration())
    root.addHandler(file_handler)

    if console:
        console_level = logging.getLevelName(LOG_CONFIG["console_level"])
        stdout_handler = logging.StreamHandler(sys.stdout)
        stdout_handler.setLevel(console_level)
        stdout_handler.addFilter(_MaxLevel(logging.WARNING))
        stdout_handler.setFormatter(logging.Formatter("%(message)s"))
        root.addHandler(stdout_handler)

        stderr_handler = logging.StreamHandler(sys.stderr)
        stderr_handler.setLevel(max(logging.WARNING, console_level))
        stderr_handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
        root.addHandler(stderr_handler)

    for name in LOG_CONFIG["quiet_libraries"]:
        logging.getLogger(name).setLevel(logging.WARNING)

    logging.captureWarnings(True)
    _configured = True
    run_log.debug(
        "start %s | python %s | config %s | log %s",
        run_name, sys.version.split()[0], os.getenv("TRADING_AI_CONFIG") or DEFAULT_CONFIG_PATH, path,
    )
    return run_log



def run_main(main, run_name):
    """Run a script's main() with logging, timing and a logged traceback on crash."""
    run_log = setup_logging(run_name)
    started = time.monotonic()
    try:
        main()
    except KeyboardInterrupt:
        run_log.warning("%s interrupted by user", run_name)
        raise SystemExit(130)
    except Exception:
        run_log.exception("%s failed", run_name)
        raise SystemExit(1)
    finally:
        run_log.debug("end %s | %.2fs", run_name, time.monotonic() - started)
