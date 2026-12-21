"""Twenty-five real records, through the pipeline, and what it got wrong.

    cd ~/trading-ai && .venv/bin/python -m analysis.real_record.study

The point of the whole exercise. Everything before this -- the
pre-registration, three fetches, two misses -- was to get a record that real
money made in front of the thing this project has spent its life building.

WHAT IS REPORTED AND WHAT IS NOT. The document fixed this before anything was
fetched: no verdict is attached to any address, here or anywhere. What comes
out is whether the pipeline COPED -- how much of each file it could read, what
it refused, what it crashed on -- and the verdicts only as a count across the
whole set.

TWO THINGS ARE SUPPLIED THAT NO SUBMITTER IS HERE TO SUPPLY, and both are
stated rather than buried:

* **The spread is zero.** There is nobody to ask what they crossed, and the
  model will not invent one. Zero is the assumption that makes a record look
  BEST, which is the one direction a cost may not be wrong in -- so every
  sheet here carries the model's own sentence saying the book was taken as
  locked and that this was supplied, not measured. Nothing in this study is a
  statement about any trader's net result.
* **The variant count is one**, the most generous bar there is. Any other
  number would be a claim about somebody we cannot ask.
"""
import json
import pathlib
from collections import Counter

from analysis.real_record import plan, read
from engine.browser import MARKETS, measure_rows
from engine.mapping import ROUND_TRIP
from engine.markets.crypto import FUNDING_PAID, SPREAD_BPS
from engine.pairing import FIFO, pair, read_fills, with_funding
from engine.record import LIVE, Unusable
from engine.record import read as read_record
from engine.sessions import NAMED as BOUNDARY

HERE = pathlib.Path(__file__).resolve().parents[2] / "data" / "real_record"

MARKET = "crypto_perpetual"
SPREAD = 0.0
VARIANTS = 1


def one_record(raw) -> dict:
    """Everything the pipeline has to say about one file, and nothing about
    the person whose file it is."""
    told = {"broke": [], "notes": []}
    rows, left_out = read.fills(raw["fills"])
    told["fills"] = len(rows)
    told["not_perpetual"] = dict(left_out)
    agreed, checked = read.sign_is_right(raw["funding"])
    told["funding_sign_agrees"] = "{} of {}".format(agreed, checked)

    paid, said = read.payments(raw["funding"])
    told["payments"] = len(paid)
    told["notes"].extend(said[:3])
    if not rows:
        told["broke"].append("no perpetual fills in the file at all")
        return told

    model, _ = MARKETS[MARKET](None, SPREAD)
    try:
        fills, problems = read_fills(rows, model.rebates_are_real)
        told["notes"].extend(str(one) for one in problems[:3])
        closed, left_open, opened = pair(fills, FIFO)
        told["closed"] = len(closed)
        told["left_open_share"] = round(left_open / opened, 4) if opened else 0.0
        if not closed:
            told["broke"].append("nothing in the file closed a position")
            return told
        charged, trouble = with_funding(closed, paid)
        told["notes"].extend(str(one) for one in trouble)

        record = read_record(charged, provenance=LIVE, variants_tried=VARIANTS,
                             extras_columns=(FUNDING_PAID,))
        told["trades"] = len(record.trades)
        told["from"] = str(min(t.entry_at for t in record.trades).date())
        told["to"] = str(max(t.exit_at for t in record.trades).date())
        told["symbols"] = len({t.symbol for t in record.trades})
        from analysis.directory import profile
        told["profile"] = profile.of(record.trades)

        # Through the seam, not through `inspect` directly, so that the
        # session-boundary clause (`p7b`) runs on these records the way it
        # would on a submitted one. The first version of this study called
        # `inspect` and quietly skipped a pre-registered falsification.
        # The open share goes in, because this study pairs the fills itself and
        # so takes the round-trip door, where nothing else could know it. The
        # rule that withholds a grade above 10% lives in the seam, not here.
        measured = measure_rows(charged, LIVE, VARIANTS, MARKET, None,
                                ROUND_TRIP, SPREAD, (left_open, opened))
        sheet = measured.sheet
        told["verdict"] = sheet.verdict
        told["stage"] = sheet.stage
        told["gradeable"] = sheet.gradeable
        told["sensitive"] = list(sheet.sensitive)
        told["priced"] = sheet.by_code("C1").outcome
        told["lines"] = {one.code: one.outcome for one in sheet.findings}
        told["sheet_notes"] = list(sheet.notes)
    except Unusable as refused:
        told["broke"].append("refused: " + " | ".join(
            str(one) for one in refused.problems[:3]))
    except Exception as broke:                  # noqa: BLE001
        told["broke"].append("{}: {}".format(type(broke).__name__, broke))
    return told


def main(argv=None) -> int:
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    out = []
    for number, held in enumerate(manifest["records"]):
        raw = json.loads(
            (HERE / "{}.json".format(held["address"])).read_text(encoding="utf-8"))
        told = one_record(raw)
        told["record"] = number
        told["coverage"] = held["fills"]["covered"]
        out.append(told)
        print("{:3d}  fills {:6d}  closed {:6s}  trades {:6s}  {:>10s}  {}".format(
            number, told.get("fills", 0), str(told.get("closed", "-")),
            str(told.get("trades", "-")), told.get("verdict", "-"),
            ("BROKE: " + told["broke"][0][:80]) if told["broke"] else ""))

    print()
    print("records read end to end:", sum(1 for one in out if not one["broke"]),
          "of", len(out))
    print("verdicts:", dict(Counter(one.get("verdict") for one in out)))
    print("gradeable:", dict(Counter(one.get("gradeable") for one in out)))
    print("sensitive:", dict(Counter(
        tuple(one.get("sensitive") or ()) for one in out)))
    print("C1:", dict(Counter(one.get("priced") for one in out)))
    (HERE / "study.json").write_text(json.dumps(out, indent=1, sort_keys=True),
                                     encoding="utf-8")
    print("written to", HERE / "study.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
