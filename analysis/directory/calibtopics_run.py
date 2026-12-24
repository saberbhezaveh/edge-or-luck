"""Count the first (or the next) edition of the calibration by topic.

    python -m analysis.directory.calibtopics_run [--until ISO]

The first edition reads the window fixed in the pre-registration; a later one
starts where the last ended and runs to `--until` (now by default). Writes
`data/directory/calibration/topics.json`. Posts nothing.
"""
import argparse
import datetime as dt

from analysis.directory import calib, calibtopics as T, calibtopics_plan as P


#: A later edition is counted once this many days have passed since the last
#: one ended (the pre-registration says: after three months).
AFTER_DAYS = 90


def due(editions, now: dt.datetime) -> bool:
    """The first edition is by hand (its window is fixed in the plan); each later
    one is due when AFTER_DAYS have passed since the last ended."""
    if not editions:
        return False
    last = calib.parse_time(editions[-1]["window_to"])
    return now >= last + dt.timedelta(days=AFTER_DAYS)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--until")
    ap.add_argument("--auto", action="store_true",
                    help="count only if %d days have passed since the last "
                         "edition ended" % AFTER_DAYS)
    args = ap.parse_args(argv)
    from analysis.pbc import fetch
    state = T.load()
    editions = list(state.get("editions", []))
    if args.auto and not due(editions, dt.datetime.now(dt.timezone.utc)):
        print("not yet: the next edition is counted {} days after the last "
              "one ended".format(AFTER_DAYS))
        return 0
    if editions:
        since = calib.parse_time(editions[-1]["window_to"])
        until = calib.parse_time(args.until) if args.until else dt.datetime.now(
            dt.timezone.utc)
    else:
        since, until = calib.parse_time(P.FIRST_FROM), calib.parse_time(P.FIRST_TO)
    entry = T.run(fetch.get, since, until,
                  progress=lambda line: print(line, flush=True),
                  quick=lambda url, params: fetch.get(url, params, tries=3))
    T.save({"editions": editions + [entry]})
    out = T.report(entry)
    print("{} listed, {} counted; groups reported alone: {}; cells compared: {}; "
          "sum of groups {} vs total {}".format(
              entry["listed"], entry["counted"],
              [g["group"] for g in out["groups"]], out["cells_compared"],
              out["counted_at_one_day_by_groups"],
              out["counted_at_one_day_total"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
