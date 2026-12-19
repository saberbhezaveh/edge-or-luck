"""Run the bulk directory, in pieces a workflow can spread over machines.

    python -m analysis.directory.bulk_run plan backfill|monthly [--today D]
    python -m analysis.directory.bulk_run chunk FIRST LAST --out FILE
    python -m analysis.directory.bulk_run check --out FILE
    python -m analysis.directory.bulk_run assemble DIR --out FILE [--check FILE]

Nothing here posts. A result is counts and is checked for anything shaped like
an address before it is written.
"""
import argparse
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

from analysis.directory import bulk, bulk_plan as P
from analysis.real_record import fetch

GB = 1e9


def _today(text: str = None) -> dt.date:
    return dt.date.fromisoformat(text) if text else dt.datetime.now(
        dt.timezone.utc).date()


def cmd_plan(args) -> int:
    today = _today(args.today)
    last = bulk.last_complete_month(today)
    if args.mode == "backfill":
        months = bulk.months_through(last)
        chunks = bulk.chunks_for(months)
        read = [m for c in chunks for m in bulk.months_through(c["last"], c["first"])]
    else:
        months = [bulk.previous(last), last]
        chunks = [{"first": months[0], "last": months[1]}]
        read = months
    con = bulk.connect()
    total = 0
    for month in read:
        urls, missing = bulk.present(con, bulk.days_of(month))
        if missing:
            print("::error::{} is missing {} day(s) in the archive".format(
                month, len(missing)), file=sys.stderr)
            return 1
        total += bulk.bytes_to_read(con, urls)
    budget = P.BYTES_BUDGET_GB[args.mode]
    print("columns to read: {:.1f} GB; budget {} GB".format(total / GB, budget),
          file=sys.stderr)
    if total / GB > budget:
        print("::error::over budget; nothing was started", file=sys.stderr)
        return 1
    print(json.dumps({"chunks": chunks, "last": last, "mode": args.mode}))
    return 0


def cmd_chunk(args) -> int:
    months = bulk.months_through(args.last, args.first)
    con = bulk.connect()
    work = Path(os.environ.get("BULK_WORK") or tempfile.mkdtemp())
    result = bulk.chunk_of(months, con=con, workdir=work,
                           progress=lambda line: print(line, flush=True))
    Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")
    return 0


def cmd_check(args) -> int:
    con = bulk.connect()
    got = bulk.source_check(con, lambda p: fetch.ask(p)[0], _today(args.today))
    bulk.check(got)
    Path(args.out).write_text(json.dumps(got, indent=1), encoding="utf-8")
    print("source check: {} of {} matched ({})".format(
        got["matched"], got["compared"], got["status"]))
    return 0


def cmd_assemble(args) -> int:
    parts = [json.loads(p.read_text(encoding="utf-8"))
             for p in sorted(Path(args.dir).glob("chunk-*.json"))]
    source = None
    if args.check and Path(args.check).exists():
        source = json.loads(Path(args.check).read_text(encoding="utf-8"))
    result = bulk.assemble(parts, source)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("wrote {} ({} months, {} pairs)".format(
        out, len(result["months"]), len(result["pairs"])))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("plan")
    a.add_argument("mode", choices=["backfill", "monthly"])
    a.add_argument("--today")
    b = sub.add_parser("chunk")
    b.add_argument("first")
    b.add_argument("last")
    b.add_argument("--out", required=True)
    c = sub.add_parser("check")
    c.add_argument("--out", required=True)
    c.add_argument("--today")
    d = sub.add_parser("assemble")
    d.add_argument("dir")
    d.add_argument("--out", required=True)
    d.add_argument("--check")
    args = ap.parse_args(argv)
    return {"plan": cmd_plan, "chunk": cmd_chunk, "check": cmd_check,
            "assemble": cmd_assemble}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
