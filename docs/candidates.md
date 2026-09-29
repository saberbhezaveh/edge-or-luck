# Tools noticed before they were needed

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
