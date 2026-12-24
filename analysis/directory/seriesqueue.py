"""The queue of series: when one is over, the next one starts, for good.

    python -m analysis.directory.seriesqueue   # draw, and start the next one

The series, in order, are listed in `modules()`. A series that has started
runs its posts on Mondays and Thursdays; when it is over (its last day and the
days of grace have passed) the first series after it in the list whose posts the
plan can say starts on the next Monday. A series that cannot be said yet (its
counts are not there) does not block the ones after it. Nothing here asks
anybody: every condition is in each series' plan.
"""
import datetime as dt
from typing import List, Mapping

from analysis.directory import series


def modules() -> List:
    from analysis.directory import seriestopics
    return [series, seriestopics]


def _first(mod, state: Mapping) -> dt.date:
    return dt.date.fromisoformat(state[mod.SLUG]["start"])


def finished_on(mod, state: Mapping) -> dt.date:
    return _first(mod, state) + dt.timedelta(days=mod.DAYS[-1] + mod.LATE_DAYS)


def next_state(today: dt.date, state: Mapping, mods: List = None) -> Mapping:
    """Start the next series if nothing that has started is still running."""
    mods = modules() if mods is None else mods
    for mod in mods:
        if state.get(mod.SLUG, {}).get("start"):
            if today <= finished_on(mod, state):
                return state                    # still running: wait
            continue
        if any(p.ready() for p in mod.posts_of()):
            return series.start(today, state, True, slug=mod.SLUG)
        # not ready: it does not hold the others back
    return state


def due(today: dt.date, state: Mapping = None, mods: List = None) -> list:
    """The posts due today, of every series that has started."""
    mods = modules() if mods is None else mods
    state = series.load_state() if state is None else state
    out = []
    for mod in mods:
        begun = state.get(mod.SLUG, {}).get("start")
        if not begun:
            continue
        day0 = dt.date.fromisoformat(begun)
        for post_ in mod.posts_of():
            date = day0 + dt.timedelta(days=mod.DAYS[post_.number])
            if post_.kind.startswith("question"):
                last = day0 + dt.timedelta(days=mod.DAYS[post_.number + 1] - 1)
            else:
                last = date + dt.timedelta(days=mod.LATE_DAYS)
            if date <= today <= last and post_.ready():
                out.append(post_)
    return out


def main(argv=None) -> int:
    for mod in modules():
        mod.main()
    state = series.load_state()
    today = dt.datetime.now(dt.timezone.utc).date()
    new = next_state(today, state)
    if new != state:
        series.save_state(new)
        for mod in modules():
            if new.get(mod.SLUG) != state.get(mod.SLUG):
                print("series {} starts on {}".format(
                    mod.SLUG, new[mod.SLUG]["start"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
