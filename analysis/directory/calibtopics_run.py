"""Count the first (or the next) edition of the calibration by topic.

    python -m analysis.directory.calibtopics_run [--until ISO]

The first edition reads the window fixed in the pre-registration; a later one
starts where the last ended and runs to `--until` (now by default). Writes
`data/directory/calibration/topics.json`. Posts nothing.
"""
import argparse
import datetime as dt

from analysis.directory import calib, calibtopics as T, calibtopics_plan as P


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--until")
    args = ap.parse_args(argv)
    from analysis.pbc import fetch
    state = T.load()
    editions = list(state.get("editions", []))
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
