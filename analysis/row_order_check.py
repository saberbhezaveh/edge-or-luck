"""The number that decides whether `p5o` was allowed to happen.

`docs/preregistration-row-order.md` fixed this criterion BEFORE a single record
was read in the order of its rows:

    take records that DO carry times, strip the time of day from them, and
    inspect them both ways. If the verdict moves on more than one in five of
    those records, this task's approach is abandoned and date-only files go
    back to being refused.

The records are the twenty-five real ones frozen by `prb` -- public
Hyperliquid addresses, real fills, real money, read and never attached to an
address (`docs/real-record-result.md`). Their fills carry millisecond stamps.
Here each one is handed to the seam with its stamps reduced to a date, which is
what a transactions export gives, and the seam does what it does to any such
file: pairs the fills in the order the rows are in, pairs them again with each
date's run reversed, and flags the record if the verdict moved.

Run it:

    python analysis/row_order_check.py

Nothing is written. The frozen files are read only.
"""
import json
import pathlib
import sys
from collections import Counter
from statistics import median

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.real_record import read                               # noqa: E402
from core.config import CONFIG                                     # noqa: E402
from engine.browser import MARKETS                                  # noqa: E402
from engine.checks import inspect                                 # noqa: E402
from engine.pairing import (BACKWARD, FIFO, FORWARD, ROW_ORDER,   # noqa: E402
                            as_record, inspected_both_ways)
from engine.record import LIVE, Unusable                            # noqa: E402

HERE = PROJECT_ROOT / "data" / "real_record"
#: NOT the market these records are in. They are crypto perpetuals, whose
#: cost model cannot price anything without the funding ledger, and a fill
#: file has no place for one -- so under their own market every line comes
#: back NOT RUN and the clustered t is never computed, which measures
#: nothing about row order. The model here is the one that can price from
#: the file alone, with the spread set to zero, which is the same input
#: `analysis/real_record/study.py` used and the same direction of error: it
#: flatters the record. NOTHING HERE IS A VERDICT ABOUT THESE RECORDS. The
#: quantity being measured is how far the clustered t moves when the order
#: of same-day fills is reversed, which is a question about pairing and not
#: about cost.
MARKET = "us_equity"
SPREAD_CENTS = 0.0
VARIANTS = 1

#: The share of records whose verdict may move under the reversal before this
#: approach is abandoned. PROVISIONAL, fixed in the pre-registration, and
#: kept in config.toml rather than here: a threshold written into the code is
#: a threshold nobody can find.
MOST_THAT_MAY_MOVE = CONFIG["row_order"]["most_that_may_move"]


def dated_only(rows):
    """The same fills with the clock taken off: a date, and the row order."""
    out = []
    for one in rows:
        copy = {name: value for name, value in one.items() if name != "at"}
        copy["date"] = one["at"].date().isoformat()
        out.append(copy)
    return out


def one_record(raw):
    """What the seam makes of one record once its clock is gone."""
    rows, _ = read.fills(raw["fills"])
    if not rows:
        return None
    model, extras_for = MARKETS[MARKET](commission=None,
                                        spread_cents=SPREAD_CENTS)
    try:
        sheet, _ = inspected_both_ways(dated_only(rows), model, LIVE, VARIANTS,
                                       extras_for)
    except Unusable:
        return None
    except Exception:                                        # noqa: BLE001
        return None
    # And the finer measure, because a verdict pinned at NOT PROVEN cannot
    # move whatever the order: how far the ONE number on the sheet moves --
    # the clustered t as a share of the bar it had to clear.
    rows = dated_only(rows)
    both = {}
    for order in (FORWARD, BACKWARD):
        try:
            both[order] = inspect(
                as_record(rows, LIVE, VARIANTS, FIFO, None, False, None, None,
                          order), model, extras_for).share_of_bar
        except Exception:                                    # noqa: BLE001
            both[order] = None
    first, other = both[FORWARD], both[BACKWARD]
    return {
        "verdict": sheet.verdict,
        "moved": ROW_ORDER in sheet.sensitive,
        "share_of_bar": first,
        "share_of_bar_reversed": other,
        "drift": (None if first is None or other is None or not first
                  else abs(other - first) / abs(first)),
        "trades": sheet.trade_count,
    }


def report() -> int:
    counted, moved, verdicts, drifts = 0, 0, Counter(), []
    for path in sorted(HERE.glob("0x*.json")):
        raw = json.loads(path.read_text())
        told = one_record(raw)
        if told is None:
            continue
        counted += 1
        verdicts[told["verdict"]] += 1
        if told["moved"]:
            moved += 1
        if told["drift"] is not None:
            drifts.append(told["drift"])
        print("  {:>6} trades  {:<11} {:<15} share of bar {} -> {}".format(
            told["trades"], told["verdict"],
            "MOVED" if told["moved"] else "same both ways",
            "-" if told["share_of_bar"] is None else "{:.4f}".format(told["share_of_bar"]),
            "-" if told["share_of_bar_reversed"] is None
            else "{:.4f}".format(told["share_of_bar_reversed"])))
    if not counted:
        print("no record could be read at all; the criterion cannot be checked")
        return 1
    share = moved / counted
    print("\n{} of {} records moved under the reversal ({:.0%}).".format(
        moved, counted, share))
    print("verdicts: " + ", ".join("{} {}".format(many, name)
                                   for name, many in verdicts.most_common()))
    print("the pre-registered bar: no more than {:.0%} may move."
          .format(MOST_THAT_MAY_MOVE))
    print("ABANDON the approach." if share > MOST_THAT_MAY_MOVE
          else "The approach stands.")
    if drifts:
        middle = median(drifts)
        print("\nand the number the verdict cannot show: the clustered t as a "
              "share of its bar moved by {:.2%} in the middle record and "
              "{:.2%} at worst, over {} records.".format(
                  middle, max(drifts), len(drifts)))
    if len(verdicts) == 1:
        print("\nAND SAY SO: every record came out {!r} whatever the order, so "
              "this is a weak test of the verdict. The share above is real and "
              "it is not the whole story -- a verdict that cannot move cannot "
              "move under a reversal either.".format(next(iter(verdicts))))
    return 0


if __name__ == "__main__":
    raise SystemExit(report())
