"""The queue of series: when one is over, the next one starts, for good.

    python -m analysis.directory.seriesqueue   # draw, and start the next one

The series, in order, are listed in `modules()`. A series runs its posts on
Mondays and Thursdays; when it is over (its last day and the days of grace have
passed) the next one in the list whose posts the plan can say starts on the next
Monday. When the list has been gone through, it starts again from the top with
the next edition of the counts (a new *round*, see `seriesround`): what was said
before is never said again, because every round has its own names and its own
data. A series that cannot be said yet does not block the ones after it. Nothing
here asks anybody: every condition is in each series' plan.
"""
import datetime as dt
from typing import Iterator, List, Mapping, Tuple

from analysis.directory import charts, links, series, seriesround as R

#: A guard only: no round beyond this is ever looked for.
MOST_ROUNDS = 400


def modules() -> List:
    from analysis.directory import seriestopics
    return [series, seriestopics]


def rounds_of(mod) -> int:
    return getattr(mod, "rounds", lambda: 1)()


def runs(mods: List, how_many: int = None) -> Iterator[Tuple]:
    """(round, module, key in the state), the round first: every series once,
    then every series again on the next edition."""
    top = max([rounds_of(m) for m in mods] + [1]) if how_many is None else how_many
    for k in range(min(top, MOST_ROUNDS)):
        for mod in mods:
            if k < rounds_of(mod):
                yield k, mod, R.key(mod.SLUG, k)


def _first(key: str, state: Mapping) -> dt.date:
    return dt.date.fromisoformat(state[key]["start"])


def finished_on(mod, state: Mapping, key: str = None) -> dt.date:
    return _first(key or mod.SLUG, state) + dt.timedelta(
        days=mod.DAYS[-1] + mod.LATE_DAYS)


def _ready_in(k: int, mod) -> bool:
    with R.use(k):
        return any(p.ready() for p in mod.posts_of())


def next_state(today: dt.date, state: Mapping, mods: List = None) -> Mapping:
    """Start the next series if nothing that has started is still running."""
    mods = modules() if mods is None else mods
    for k, mod, key in runs(mods):
        if state.get(key, {}).get("start"):
            if today <= finished_on(mod, state, key):
                return state                    # still running: wait
            continue
        if _ready_in(k, mod):
            return series.start(today, state, True, slug=key)
        # not ready: it does not hold the others back
    return state


def due(today: dt.date, state: Mapping = None, mods: List = None) -> list:
    """The posts due today, of every series that has started."""
    mods = modules() if mods is None else mods
    state = series.load_state() if state is None else state
    out = []
    for k, mod, key in runs(mods):
        begun = state.get(key, {}).get("start")
        if not begun:
            continue
        day0 = dt.date.fromisoformat(begun)
        with R.use(k):
            for post_ in mod.posts_of():
                date = day0 + dt.timedelta(days=mod.DAYS[post_.number])
                if post_.kind.startswith("question"):
                    last = day0 + dt.timedelta(days=mod.DAYS[post_.number + 1] - 1)
                else:
                    last = date + dt.timedelta(days=mod.LATE_DAYS)
                if date <= today <= last and post_.ready():
                    out.append(post_)
    return out


def refresh_charts(held: Mapping = None, mods: List = None) -> List[str]:
    """The pictures carry the name of the brand (`charts.BRAND`). When the name
    has changed since they were drawn, the pictures of posts that have not been
    said yet are drawn again (a picture already posted stays as it was). A stamp
    in the charts folder remembers which name the pictures carry."""
    mods = modules() if mods is None else mods
    stamp = charts.CHARTS / "brand.txt"
    if stamp.exists() and stamp.read_text(encoding="utf-8").strip() == charts.BRAND:
        return []
    held = links.load() if held is None else held
    gone = []
    for k, mod, _ in runs(mods):
        if not hasattr(mod, "chart_path"):
            continue
        with R.use(k):
            for post_ in mod.posts_of():
                said = any(links.record(held, post_.ID, platform).get("id")
                           for platform in links.PLATFORMS)
                target = mod.chart_path(post_.ID)
                if not said and target.exists():
                    target.unlink()
                    gone.append(post_.ID)
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(charts.BRAND + "\n", encoding="utf-8")
    return gone


def main(argv=None) -> int:
    mods = modules()
    for one in refresh_charts(mods=mods):
        print("{}: drawn again, with the new name".format(one))
    for k, mod, _ in runs(mods):
        with R.use(k):
            mod.main()
    state = series.load_state()
    today = dt.datetime.now(dt.timezone.utc).date()
    new = next_state(today, state, mods)
    if new != state:
        series.save_state(new)
        for _, _, key in runs(mods):
            if new.get(key) != state.get(key):
                print("series {} starts on {}".format(key, new[key]["start"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
