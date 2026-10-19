"""The calibration study: does our verdict predict anything? One look, run once.

    python -m analysis.pbc.study

It refuses to run unless `docs/pbc-data-manifest.json` is committed and every
file it names still hashes to what it says. That commit, made by
`analysis.pbc.fetch` before this file ever reads a record, is the evidence that
no record was dropped after its verdict was seen.

Everything it does is fixed in `docs/preregistration-calibration.md`.
"""
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from analysis.pbc import design
from analysis.pbc.fetch import DATA, MANIFEST, ROOT, read_lines, sha256
from analysis.pbc.positions import records
from engine.checks import inspect, to_frame
from engine.markets.prediction import PolymarketCost
from engine.pairing import FIFO, LIFO
from engine.sheet import FAIL, NOT_RUN, PASS

RESULT_JSON = ROOT / "docs" / "pbc-result.json"



class NotFrozen(Exception):
    pass


# --- the freeze, checked ---------------------------------------------------

def check_frozen(root=ROOT, manifest=MANIFEST, data=DATA):
    relative = str(manifest.relative_to(root))
    logged = subprocess.run(["git", "log", "--format=%H", "--", relative], cwd=root,
                            capture_output=True, text=True).stdout.split()
    if not logged:
        raise NotFrozen("the manifest has never been committed. Run "
                        "`python -m analysis.pbc.fetch --stage 5` first")
    changed = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", relative], cwd=root)
    if changed.returncode != 0:
        raise NotFrozen("the manifest differs from its committed version")
    told = json.loads(manifest.read_text())
    for name, digest in told["files"].items():
        if sha256(data / name) != digest:
            raise NotFrozen("{} no longer matches its committed hash".format(name))
    return told, logged[-1]


# --- the separator ---------------------------------------------------------

def passed(sheet) -> bool:
    """Amendment 2: every gate and check that can run on this venue passed."""
    for finding in sheet.gates + sheet.checks:
        if finding.outcome == PASS:
            continue
        aside = design.SET_ASIDE.get(finding.code)
        if (finding.outcome == NOT_RUN and aside is not None
                and finding.says.startswith(aside)):
            continue
        return False
    return True


def set_aside(sheet) -> List[str]:
    return [f.code for f in sheet.gates + sheet.checks
            if f.outcome == NOT_RUN and f.code in design.SET_ASIDE
            and f.says.startswith(design.SET_ASIDE[f.code])]


# --- one wallet --------------------------------------------------------------

@dataclass
class Wallet:
    address: str
    passed: Optional[bool] = None
    passed_lifo: Optional[bool] = None
    in_sample: Optional[float] = None
    after_days: Optional[np.ndarray] = None
    after_bps: Optional[np.ndarray] = None
    before_count: int = 0
    after_count: int = 0
    excluded_because: Optional[str] = None
    set_aside: tuple = ()
    dropped: Optional[dict] = None


def one_wallet(address, lines, markets, model) -> Wallet:
    told = Wallet(address)
    if lines[-1].get("prescreened_out"):
        told.excluded_because = "fewer than {} before the cut".format(design.BEFORE_AT_LEAST)
        return told
    trades = [l["row"] for l in lines if l["kind"] in ("pre", "post")]
    activity = [l["row"] for l in lines if l["kind"] == "activity"]
    fifo = records(trades, activity, markets, FIFO)
    told.before_count, told.after_count = fifo.before_count, fifo.after_count
    told.dropped = fifo.dropped.as_dict()
    if fifo.before_count < design.BEFORE_AT_LEAST:
        told.excluded_because = "fewer than {} before the cut".format(design.BEFORE_AT_LEAST)
        return told
    if fifo.after_count < design.AFTER_AT_LEAST:
        told.excluded_because = "fewer than {} after the cut".format(design.AFTER_AT_LEAST)
        return told

    sheet = inspect(fifo.before, model)
    told.passed = passed(sheet)
    told.set_aside = tuple(set_aside(sheet))
    lifo = records(trades, activity, markets, LIFO)
    if lifo.before is not None:
        told.passed_lifo = passed(inspect(lifo.before, model))

    before = to_frame(fifo.before, model)
    after = to_frame(fifo.after, model)
    told.in_sample = float(before["net_bps"].mean())
    told.after_days = np.array([d.toordinal() for d in after["date"]])
    told.after_bps = np.array([float(v) for v in after["net_bps"]])
    return told


# --- LIFT and its interval -------------------------------------------------

def halves(in_sample: Dict[str, float]):
    """Top floor(n/2) by in-sample mean, ties by address; the middle goes down."""
    ordered = sorted(in_sample, key=lambda w: (-in_sample[w], w))
    top = len(ordered) // 2
    return set(ordered[:top]), set(ordered[top:])


def _gap(means: Dict[str, float], first: set, second: set) -> float:
    a = [means[w] for w in first if w in means]
    b = [means[w] for w in second if w in means]
    if not a or not b:
        return 0.0          # a constant verdict separates nothing
    return float(np.mean(a) - np.mean(b))


def lift(wallets: List[Wallet], means: Optional[Dict[str, float]] = None):
    if means is None:
        means = {w.address: float(np.mean(w.after_bps)) for w in wallets}
    yes = {w.address for w in wallets if w.passed}
    no = {w.address for w in wallets if not w.passed}
    top, bottom = halves({w.address: w.in_sample for w in wallets})
    ours = _gap(means, yes, no)
    naive = _gap(means, top, bottom)
    return ours - naive, ours, naive


def bootstrap(wallets: List[Wallet], replicates=design.REPLICATES, seed=design.SEED):
    """Resample the UTC days the after-cut positions opened on; groups stay fixed."""
    days = sorted({int(d) for w in wallets for d in w.after_days})
    column = {d: i for i, d in enumerate(days)}
    sums = np.zeros((len(wallets), len(days)))
    counts = np.zeros((len(wallets), len(days)))
    for row, w in enumerate(wallets):
        for d, bps in zip(w.after_days, w.after_bps):
            sums[row, column[int(d)]] += bps
            counts[row, column[int(d)]] += 1
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(replicates):
        weight = np.bincount(rng.integers(0, len(days), len(days)), minlength=len(days))
        total, n = sums @ weight, counts @ weight
        means = {w.address: total[i] / n[i] for i, w in enumerate(wallets) if n[i] > 0}
        draws.append(lift(wallets, means)[0])
    tail = (1 - design.LEVEL) / 2
    return float(np.quantile(draws, tail)), float(np.quantile(draws, 1 - tail))


def reading(value, low, high):
    if low <= 0 <= high:
        return "underpowered"
    return "separates" if value > 0 else "does not separate"


# --- the run -----------------------------------------------------------------

def run():
    manifest, commit = check_frozen()
    markets = {}
    for name in ("markets_frame.jsonl.gz", "markets_history.jsonl.gz"):
        for market in read_lines(DATA / name):
            markets.setdefault(market.get("conditionId"), market)

    from analysis.pbc.fetch import frame_wallets
    model = PolymarketCost()
    every = []
    for address in frame_wallets():
        lines = list(read_lines(DATA / "wallets" / "{}.jsonl.gz".format(address)))
        try:
            every.append(one_wallet(address, lines, markets, model))
        except Exception as error:                       # counted, never silent
            every.append(Wallet(address, excluded_because="could not be read: {}"
                                .format(type(error).__name__)))
    study = [w for w in every if w.excluded_because is None]

    reasons = {}
    for w in every:
        if w.excluded_because:
            reasons[w.excluded_because] = reasons.get(w.excluded_because, 0) + 1
    out = {
        "manifest_commit": commit,
        "combined_sha256": manifest["combined_sha256"],
        "wallets_in_frame": len(every),
        "wallets_in_study": len(study),
        "excluded": reasons,
        "passed": sum(1 for w in study if w.passed),
        "not_passed": sum(1 for w in study if not w.passed),
        "verdict_differs_under_lifo": sum(1 for w in study
                                          if w.passed_lifo is not None
                                          and w.passed_lifo != w.passed),
        "g3_set_aside": sum(1 for w in study if "G3" in w.set_aside),
        "c3_set_aside": sum(1 for w in study if "C3" in w.set_aside),
    }
    if study:
        value, ours, naive = lift(study)
        low, high = bootstrap(study)
        out.update(lift=value, ours=ours, naive=naive, interval=[low, high],
                   level=design.LEVEL, reading=reading(value, low, high))
        out["published_sentence"] = design.FALSIFIED if value <= 0 and high < 0 else None
    else:
        out.update(lift=None, reading="no wallet met the inclusion rule")
    RESULT_JSON.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(json.dumps(out, indent=1, sort_keys=True))
    return out


if __name__ == "__main__":
    try:
        run()
    except NotFrozen as why:
        print("refused:", why, file=sys.stderr)
        sys.exit(2)
