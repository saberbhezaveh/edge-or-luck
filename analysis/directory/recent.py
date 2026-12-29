"""One look is one look: a run that was recorded in the last hours is not recorded again.

The weekly watchers and the weekly calibration each record ONE window per run. When a workflow fails after its run was
recorded (a refused push, a platform down) and is started again by `rerun-failed`, it must say what is left to say
and never record a second window. This is the check that keeps a rerun from doubling a record or its post."""
import datetime as dt
from typing import Iterable, Optional

HOURS = 20


def _when(text: str) -> dt.datetime:
    when = dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    return when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc)


def within(opened: Iterable[str], now: dt.datetime, hours: float = HOURS) -> Optional[str]:
    """The newest of `opened` (ISO times) that lies less than `hours` before `now`, else None."""
    newest = None
    for text in opened:
        if not text:
            continue
        when = _when(text)
        if dt.timedelta(0) <= now - when < dt.timedelta(hours=hours) and (newest is None or when > _when(newest)):
            newest = text
    return newest
