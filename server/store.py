"""Where an issued sheet is kept, and what is not kept beside it.

One file per report, named by its number, holding the payload and the
signature and nothing else. No database: the thing being stored is a few dozen
numbers per report, it is written once and never updated, and a file somebody
can open in a text editor is a file somebody can audit.

The store refuses to overwrite. A number is issued once; a second write under
the same number would mean either a collision (sixty bits say no) or a sheet
being quietly replaced after somebody was given its number.

What is NOT here: the record. `server/issue.py` holds the submitted rows for
as long as it takes to measure them and hands this module a payload, which has
no field a trade could go in.
"""
import json
from pathlib import Path
from typing import Mapping, Optional

from server.numbers import looks_like_a_number


class AlreadyIssued(Exception):
    """That number has a sheet under it already. It is not replaced."""


class NotFound(Exception):
    """No sheet was issued under that number."""


class Store:
    def __init__(self, directory):
        self.directory = Path(directory)

    def _path(self, number: str) -> Path:
        if not looks_like_a_number(number):
            raise NotFound("{!r} is not the shape of a report number".format(number))
        return self.directory / "{}.json".format(number)

    def put(self, number: str, payload: Mapping, signature: str,
            public_key: str) -> Path:
        path = self._path(number)
        self.directory.mkdir(parents=True, exist_ok=True)
        if path.exists():
            raise AlreadyIssued(
                "report {} has already been issued and is not replaced".format(number))
        # Written to a temporary name and moved, so a reader never sees half a
        # report, and opened with "x" so two writers cannot both think they won.
        temporary = path.with_suffix(".part")
        with open(temporary, "x", encoding="utf-8") as handle:
            json.dump({"payload": payload, "signature": signature,
                       "public_key": public_key}, handle,
                      ensure_ascii=False, sort_keys=True)
        temporary.replace(path)
        return path

    def get(self, number: str) -> Mapping:
        path = self._path(number)
        try:
            with open(path, encoding="utf-8") as handle:
                return json.load(handle)
        except FileNotFoundError:
            raise NotFound("no report was issued under {}".format(number))

    # --- which report grew out of which --------------------------------
    #
    # A hint and never a proof. The successor's own payload carries a SIGNED
    # `continues`, and that is what `server/history.py` checks; this file only
    # says where to look, so that an old report's page can find the later one
    # without reading every report ever issued.

    def _next_path(self, number: str) -> Path:
        return self._path(number).with_suffix(".next")

    def link(self, previous: str, successor: str) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        self._next_path(previous).write_text(str(successor), encoding="utf-8")

    def next_after(self, number: str) -> Optional[str]:
        try:
            return self._next_path(number).read_text(encoding="utf-8").strip()
        except (FileNotFoundError, NotFound):
            return None

    def holds(self, number: str) -> bool:
        try:
            return self._path(number).exists()
        except NotFound:
            return False


__all__ = ["Store", "AlreadyIssued", "NotFound"]
