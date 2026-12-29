"""Run one week of the calibration.

    python -m analysis.directory.calib_run [--now ISO]

Writes `data/directory/calibration/state.json`. Posts nothing.
"""
import argparse
import datetime as dt

from analysis.directory import calib, recent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--now")
    args = ap.parse_args(argv)
    from analysis.pbc import fetch
    opened = calib.parse_time(args.now) if args.now else dt.datetime.now(
        dt.timezone.utc)
    state = calib.load()
    was = recent.within([w.get("opened_at") for w in state.get("weeks", [])[-1:]], opened)
    if was:
        print("the week was already counted at {}; it is not counted again (a rerun only says what is unsaid)".format(was))
        return 0
    entry = calib.run(fetch.get, opened, state,
                      progress=lambda line: print(line, flush=True),
                      quick=lambda url, params: fetch.get(url, params, tries=3))
    calib.save(calib.record(state, entry))
    one = entry["horizons"]["1"]
    print("{}: {} listed, {} counted, {} in the table at 1 day ({})".format(
        entry["id"], entry["listed"], entry["counted"], one["counted"],
        entry["status"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
