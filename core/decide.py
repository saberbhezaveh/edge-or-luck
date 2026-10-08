"""The one path from bars to a decision. Nothing else may build a plan.

A backtest is only evidence about the live system if it IS the live system with
different bars. Until now it nearly was: the entry rules, the alignment and the
risk gate were already shared functions, which is the hard half. What was not
shared was the plumbing around them -- how the bars available at a moment are
chosen and handed to the engines -- and that had drifted into four versions:

  1. `analysis/mtf_technical.py::analyze_timeframes` -- the LIVE path. No
     point-in-time slice at all: it trusts the `is_complete` column, and it
     SKIPS a timeframe whose frame is empty.
  2. `analysis/backtester.py::_results_as_of` -- sliced by completion time, its
     own 1D rule, refuses the moment if any timeframe is empty, no history bound.
  3. `analysis/backtest_sweep.py::results_as_of` -- (2) plus a warmup bound.
  4. `data/multi_timeframe.py::completed_bars` -- the market-context engines'
     slice, with the 1D rule that reads a daily bar as complete at its session
     close rather than at midnight.

Three of those differences were invisible and one was not. The visible one:
**the live path would trade on fewer timeframes than the backtest ever
measured.** `build_mtf_alignment` renormalises by the weight actually present,
so a missing 1Min frame does not weaken the score, it reweights it -- and the
decision is taken on a basis no backtest number describes. MEASURED over the
cache: 5 of 1,225 evaluation points across five symbols had an empty timeframe,
and all five were the first bar of the symbol's history, where no intraday bar
had completed yet. So on the cache the permissive policy almost never bites.
That measurement does NOT cover the live case it exists for -- a fetch that
returns an empty frame for one timeframe (a rate limit, an outage, a thin
symbol) is not something cached history can show -- which is the reason the
strict policy is the one kept here: refusing to decide can only reduce risk,
and it needs no backtest to justify.

The 1D rule was unified onto the session-close version (4), the more correct
one, after checking it changes nothing: over 245 regular-session moments on six
symbols the two rules returned the same daily history every time. They can only
differ after the close, and nothing in this system decides after the close.

IMPORT DIRECTION, said out loud because it is the opposite of the rest of
`core/`: config, signal, text and timestamps are leaves that every layer reads,
while this module sits ON TOP of `analysis/` and `data/`. It lives here anyway
because the plan puts the one code path in `core/` and because someone
asking "where is the decision made?" should find one answer, not four files to
choose between. `tests/test_call_sites.py` enforces that.
"""
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.entry_risk import build_entry_risk_plan        # noqa: E402
from analysis.mtf_alignment import build_mtf_alignment       # noqa: E402
from analysis.mtf_technical import analyze_timeframes        # noqa: E402
from core.config import CONFIG                               # noqa: E402
from core.timestamps import now                              # noqa: E402
from data.multi_timeframe import completed_bars              # noqa: E402

log = logging.getLogger("core.decide")

TIMEFRAMES = tuple(CONFIG["data"]["timeframes"])
DAILY = "1D"
# How much history each timeframe keeps behind an evaluation. See
# `completed_bars` for the measurement; it is a speed bound, not a rule.
WARMUP_BARS = int(CONFIG["backtest"]["warmup_bars"])


def results_at(data, at=None, warmup=WARMUP_BARS, timeframes=TIMEFRAMES):
    """Every timeframe analysed on exactly the bars complete at `at`.

    `at=None` means now, which is what makes the live call and the historical
    call the same call rather than two that resemble each other.

    Returns None -- not a partial answer -- when any timeframe has no complete
    bar, or analyses to nothing. A decision taken on five timeframes is not the
    decision this system was measured making on six.
    """
    at = now() if at is None else at
    wanted = (DAILY,) + tuple(name for name in timeframes if name != DAILY)
    sliced = {}
    for name in wanted:
        history = completed_bars(data.get(name), at, name, tail=warmup)
        if history is None:
            return None
        sliced[name] = history
    # The engines are run by `analyze_timeframes` rather than one at a time
    # here, so the decision path has ONE call to `analyze_timeframe` and no
    # second chance to forget the timeframe name or the daily bars -- which four
    # entry points once did, silently, and `tests/test_call_sites.py` exists
    # because of it. (Two calls elsewhere are not on this path and are listed as
    # exemptions in that test: the regime engine asks a different question of a
    # single daily frame, and mtf_technical's own CLI prints one.) The slicing
    # above is what makes the skip inside `analyze_timeframes` unreachable from
    # here: nothing empty ever gets that far.
    results = analyze_timeframes(sliced, timeframes)
    if set(results) != set(timeframes) or any(value is None for value in results.values()):
        return None
    return results


def decide(data, at=None, warmup=WARMUP_BARS, timeframes=TIMEFRAMES, level_timeframe=None):
    """The decision: bars in, plan out. None when the bars cannot support one.

    Every caller -- the backtester, the sweep, the universe scan, the live
    engine and whatever phase 8 adds -- comes through here. The difference
    between a backtest and paper trading is then the bars and the order, which
    is what the plan asked for.

    `timeframes` is here so a test can exercise this path on three frames
    instead of six. Production never passes it: a decision on a subset is not
    the decision this system was measured making.

    `level_timeframe` is which timeframe the entry, stop and targets are read
    off. It exists so phase 8's daily holding horizon can come through THIS
    function rather than a copy of it: the holding horizon and the stop geometry
    have to match, and a twenty-session hold on a 0.2% stop resolves inside the
    first bar. Production passes nothing.
    """
    results = results_at(data, at, warmup, timeframes)
    if results is None:
        return None
    return build_entry_risk_plan(results, build_mtf_alignment(results), level_timeframe)


def for_symbol(symbol, mode="live", at=None, warmup=WARMUP_BARS, engine=None):
    """Fetch one symbol's timeframes and decide. THE live entry point.

    `mode` picks the feed and nothing else: live bars or completed history. It
    is the only thing that differs between a live decision and a historical
    one, which is the whole point of this module.
    """
    from data.multi_timeframe import MultiTimeframeDataEngine

    engine = engine if engine is not None else MultiTimeframeDataEngine()
    data = engine.get_all_timeframes(symbol=symbol, mode=mode)
    plan = decide(data, at, warmup)
    if plan is None:
        missing = why_not(data, at, warmup)
        log.warning(f"{symbol.upper()}: no decision -- no complete bar on "
                    f"{', '.join(missing) or 'any timeframe'}. Deciding on the rest "
                    f"would be deciding on a basis no backtest has measured.")
    return plan


def why_not(data, at=None, warmup=WARMUP_BARS, timeframes=TIMEFRAMES):
    """Which timeframes had no complete bar, for a caller that has to say why.

    `decide` returning None is one answer to several different questions, and a
    live report that prints "no decision" without saying what was absent is the
    kind of silence that hid three of this project's bugs.
    """
    at = now() if at is None else at
    wanted = (DAILY,) + tuple(name for name in timeframes if name != DAILY)
    return tuple(name for name in wanted
                 if completed_bars(data.get(name), at, name, tail=warmup) is None)
