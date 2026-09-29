# Parked: noticed before it was needed

A place for things that look like a good fit for a slot the plan already has,
so they are not forgotten and, more importantly, not adopted early. Nothing here
is a decision. Each entry names the task it belongs to and the measurement that
task already demands, because that measurement — not enthusiasm — is what picks
the winner.

## Laya / laya-mlx -- the ALTERNATIVE for phase 12's sentiment model

Noticed 2026-09-29. **Saber decided the same day: FinBERT is the default for this slot,
Laya is the challenger.** That is the order of work — build the sentiment task with
FinBERT, and reach for Laya only if FinBERT is measurably not enough. Do not open with
Laya and do not evaluate them as equals.

What would make us reach for it: FinBERT answers one question, positive / negative /
neutral. If phase 12 turns out to need the other two questions in its own task list —
which event category a headline belongs to, and how material it is — that is the
trigger, because those are typed questions FinBERT has no head for. Until that shows up
as a real gap, it does not.

- Upstream: <https://github.com/NandhaKishorM/laya> (Convai Innovations), weights on
  Hugging Face as `convaiinnovations/laya`.
- Apple Silicon port: <https://github.com/mizorewww/laya-mlx>, Apache-2.0.

**What it is.** A bidirectional encoder (ModernBERT-large 421M, or mmBERT-base 322M
multilingual) with decision heads. Given a state and a *typed* question it returns
probabilities — over named choices, over ordered rubric levels, or P(true) — in one
forward pass, with no token-by-token decoding and no generated JSON. Reported 7–14 ms
per short decision on an M3 Max, peak allocation under 1 GiB.

**The slot it fits.** Phase 12's sentiment task already asks for a small local
financial model (FinBERT or similar) for volume, with an LLM only for the cases
that matter. That division of labour is already the
plan. Laya is a candidate for the cheap-and-high-volume half of it, alongside FinBERT —
not an addition to the plan and not a companion to the phase-14 LLM.

**Why it might win that slot.** Its output is the currency `core.signal.BrainSignal`
already speaks: a probability over options we define, plus a calibrated confidence,
rather than text that must be parsed and might not be valid. It answers questions we
write ("which event category is this?", "how material?") instead of only the fixed
positive/negative/neutral of a sentiment classifier, and it is multilingual.

**Why it might not.** It has never seen a market. Its training task is support-ticket
triage, and a 421M encoder has no financial reasoning — used here it would be a
classifier over text we hand it, not a source of market insight. FinBERT at least knows
the vocabulary. The MLX port is also one contributor, days old, with no releases, and
only its README has been read, not its code.

**How the choice gets made.** By the criterion phase 12 already sets: a sentiment
score with its accuracy evaluated on a labelled sample. Both candidates go against one labelled
sample and the number decides. Nothing before that.

**Not to be confused with phase 14.** The local LLM's job there is to review setups the
numbers already approved and to add a risk nobody named — it may shrink or veto, never
create. Laya cannot do that job and is not proposed for it.


## A second market — FX — parked 2026-09-29

Saber asked how much of this system a forex trader would share. Agreed then and there
not to start one, and to keep the idea rather than lose it.

**The answer, from counting the modules rather than guessing.** Of ~14,500 lines of
source: roughly half carries over untouched — `core/`, all of `db/`, the whole backtest
harness (backtester, sweep, report, the out-of-sample seal, `fills.py`), five of the
seven technical engines, the kill switch, the breakers, the cache and the data
validator. Roughly a third needs rework: the risk engine, the regime engines, the entry
engine, the data engine, the brains. Roughly a fifth is thrown away: the market
calendar, the sector map, the SEC fundamentals, volume and VWAP, and the broker.

**Five differences that matter more than the percentages.**

1. *A pair is two positions.* Long EURUSD and long GBPUSD is doubly short USD, with
   nothing in this codebase noticing. Sector concentration becomes currency exposure —
   a better-defined problem, but not the same one.
2. *Volume does not exist.* Spot FX has no consolidated tape, so a broker's "volume" is
   its own flow. `volume.py` and `vwap_support.py` — two of seven engines — lose their
   meaning, and RVOL, OBV and MFI go with them.
3. *The market never closes, and this is the invasive one.* RTH rules, day type, the
   daily-loss reset, the session filter, the 78-bar session and its gcd arithmetic, the
   holiday calendar — all of it is built on 09:30–16:00. 24/5 with overlapping Tokyo,
   London and New York sessions has to be thought through, not ported.
4. *Fundamentals out, macro in.* `analysis/fundamental.py` and all of phase 10 are
   worthless for FX; phase 11 (rates, central banks, inflation) stops being a side brain
   and becomes the main one, because the rate differential is what moves a pair.
5. *A different broker and a different cost.* Alpaca does equities, options and crypto,
   not spot FX (checked 2026-09-29). Cost becomes spread plus overnight swap; the spread
   widens at rollover and on news; and your prices are your broker's rather than a
   consolidated tape, so backtest fidelity in FX is inherently worse than in equities.

**What transfers completely is the method**, and it is worth more than the code: the
sealed window, two-way clustering, pre-registered hypotheses, measuring before choosing
a threshold, recording every veto with its rule, the gates. None of that is about
stocks.

**The condition for unparking it.** Not before phase 7 answers whether there is an edge
at all. The ~20% most tempting to copy is the entry logic, which is currently a coin
flip — copying it would be copying a coin. When the question is settled, the defensible
shape is FX as a *second market for this skeleton*, not a second project: one system
that understands two markets beats two half-built ones.

**What this changes today: almost nothing, on purpose.** A parked idea should either
change something now or cost nothing. This one costs nothing, with one cheap exception —
when session, calendar or sizing code is touched, name the equity assumption in a comment
where it is made instead of letting it spread silently. That is free. Anything that is
not free waits for the condition above.
