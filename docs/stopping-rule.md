# The stopping rule

Phase 8 task 6. The plan's criterion for this task is that the rule **is written
and committed before the candidates are tested**, "because if these two numbers are
written after seeing the results they justify any result".

## It is late, and that cannot be undone

**Candidates 1 and 2 were tested before this document existed.** Each had its own
pre-registration committed before its own code, so each *verdict* was scored against a
threshold written down first — but the **phase-level** numbers, how many candidates must
die and what counts as promising enough to continue, were not written down, and candidate
2 has just produced exactly the attractive case they were meant to adjudicate. So this
rule is being written by someone who already knows that one candidate looks good and
cannot be proven.

What can be done about that, and is: write it **now**, before candidate 3; state plainly
what is already known so a future reader can discount it; and derive every threshold from
something that existed before this task rather than choosing it today. **Not one number
below was picked for this rule.**

## The correction this rule forces on my own last conclusion

I called candidate 2 **"unprovable"** and presented that as a third verdict beside alive
and dead. **That was wrong, and it is the kind of wrong that costs money.** There are two
independent axes:

- **Evidence** — what the data says about this candidate.
- **A power gap** — a property of the **sample**, true whether or not any effect exists:
  is there a range of effect sizes that would be worth having and that this data could
  never prove?

Candidate 2's evidence state is **`nothing`**. Its \|t\| of 1.39 is below **2.946**, which
is what the luckiest of 353 looks scores when nothing at all is there. It *separately* has
a power gap. Conflating the two turns *"our test was too weak to settle a range we care
about"* into *"there is probably something there"*, and those are not the same sentence.

## The evidence axis

All three thresholds come from the trials ledger, so none of them is a choice:

| state | condition | at 353 trials |
|---|---|---|
| **`nothing`** | \|t\| < `expected_best_t(k)` | below **2.946** |
| **`noted`** | between the two | 2.946 – 3.799 |
| **`alive`** | \|t\| ≥ `sidak_threshold(k)` on **both** the two-way and the per-symbol test, **and** the mirror agrees in sign, **and** net > 0 after measured cost | ≥ **3.799** on both |

**`nothing` is the important one and it is new here.** Being below the bar is ordinary;
being below `expected_best_t(k)` means the number is smaller than what an **empty search**
of this size returns. It is not weak evidence. It is not evidence.

**`alive` needs all four conditions** because each is blind to what the others catch: four
hundred trades in one symbol can carry a two-way test, one vote each can bury an effect
that only lives in the liquid names, the mirror is what caught beta three separate times
in this project, and an effect can be real, significant and worth nothing.

**And searching more is not free.** The bar at 353 trials is 3.799; at 500 it is 3.884 and
at 1,000 it is 4.050. Every additional look makes whatever survives harder to prove, which
is an argument for stopping that needs no judgement at all.

## The power axis

A gap exists when the **economic** threshold sits **below** the statistical one. The
economic threshold is the \|r\| at which a form would earn **the benchmark gate G2 is
already defined against** — "better than Buy & Hold after costs", taken as the
like-for-like row phase 7 called the verdict: SPY held at this account's own 3.9% exposure
with the rest in T-bills, **+19.8% over 4.3 years = +4.29% a year**. Plain SPY was
+12.59%/yr and T-bills alone +3.86%/yr; the middle row is the one that compares like with
like, and `analysis/benchmarks.py` already prints it.

Everything feeding that threshold is read off the form itself or off the Risk Engine: the
firing rate from the form's own n ÷ days, the position size from `max_position_pct`, the
trade cap from `max_trades_per_day`, the cost from the measured spread table at that
candidate's own buckets.

**Closing a gap** needs `days_held × (required ÷ economic)²` sessions, because a standard
error falls as one over the square root of n. The most in-sample intraday history the
vendor has is about **2,608 sessions** (Alpaca's SIP 5Min starts in 2016; the seal starts
2026-01-01) against the **1,064** we hold.

**A closable gap is not a validated candidate, and the module says so out loud.** It means
that *if* an effect worth the benchmark existed, enough history would let us see it. The
effect actually observed can still be far below the economic threshold — in which case
closing the gap changes nothing about that candidate. Candidate 2 form A is exactly this
case, and "closable" looks like hope.

## The decision

> **Continue only on evidence. A power gap never justifies continuing.**

- If any form is **`alive`**, we continue — and "continue" means one specific thing: **the
  out-of-sample seal may be opened once, on those forms only.** Not "keep searching".
- If no form is `alive`, we **stop**.
- A power gap justifies **recording a reopening condition** with its data factor named, so
  nobody has to guess later. It does not justify another candidate, another cut, or a
  position.

**What stopping means, written now so it is not reinterpreted later:** no further candidate
is written for this arena, the seal stays shut, and what remains is the measuring
apparatus — the risk engine, the portfolio simulator, the measured cost model, the seal,
the ledger, the benchmarks and the report. The honest reading of that outcome is that **a
small retail account trading US equities on this data has no edge it can capture**, which
is a result, not a failure. It is also not nothing: the apparatus is what turned that from
a mood into a measurement.

## The rule applied, 2026-10-09

`python analysis/stopping.py`. Seven measured forms across candidates 1 and 2.

| form | \|r\| | stat bar | econ bar | net | evidence |
|---|---|---|---|---|---|
| c1 D top-third range | 0.0252 | 0.1197 | 0.1801 | −2.79bp | **nothing** |
| c1 … market-neutral | 0.0080 | 0.1085 | 0.3291 | −1.59bp | **nothing** |
| c1 D' top-third volume | 0.0246 | 0.1325 | 0.1979 | −2.37bp | **nothing** |
| c1 … market-neutral | 0.0021 | 0.1008 | 0.3428 | −1.51bp | **nothing** |
| c2 A panel, raw | 0.0372 | 0.1002 | **0.0893** | −1.17bp | **nothing** |
| c2 C market-neutral | 0.0148 | 0.0711 | 0.1274 | −2.84bp | **nothing** |
| c2 D top third \|gap\| | 0.0557 | 0.1525 | **0.0609** | +3.02bp | **nothing** |

**Every form is `nothing`. Not one reaches even `noted`.**

**Candidate 1 has no power gap anywhere** — its statistical bar is the easier of the two
in all four forms, so everything it could have afforded to trade it could also have
proven. That is a clean death with nothing left over.

**Candidate 2 has two gaps.** Form D's is **not closable** — 6,539 sessions needed against
2,608 obtainable, short by 2.5×. Form A's **is** closable — the gap runs from \|r\| 0.0893
to 0.1002, a narrow band, and 1,339 sessions would close it. **And it would not help:** the
observed \|r\| is 0.0372, **0.42× the economic threshold**, so a closed gap would still
leave this estimate not worth the benchmark. The gap is narrow because the two bars nearly
touch, not because the effect is nearly provable.

**Decision as of today: STOP, unless candidate 3 comes back `alive`.** Nothing measured so
far gives any reason to continue, and candidate 2 — the attractive one — is below what an
empty search returns.

## Recorded decisions, with dates and reasons

- **2026-10-09 — the rule is written before candidate 3 and after candidates 1 and 2**, out
  of order, because the plan's own criterion for this task is that it precede the
  testing and I was already two candidates late. Writing it after candidate 3 as well
  would have made it worthless.
- **2026-10-09 — "unprovable" is withdrawn as a verdict.** It describes a power gap, which
  is a property of the sample, and candidate 2's evidence state is `nothing`.
- **2026-10-09 — candidate 2 is not traded, and the reason is not reluctance**: \|t\| 1.39
  is below the 2.946 an empty search of 353 looks returns, its conditioner was mine rather
  than a paper's, and conditioning raised the requirement by exactly the factor it raised
  the estimate, so the conditioned form is no closer to its bar than the raw one.
- **2026-10-09 — the one reopening condition on record**: candidate 2's **market-neutral**
  form is the only hypothesis in this project where more **names** buy power, because
  demeaning removes the day-clustering that binds every intraday candidate (its SE is
  0.0187 against the raw panel's 0.0264). A universe wide enough to cluster on names —
  phase 16 — is therefore a real route for that form specifically. **Not bought**: form C
  needs 23× our sample, 9.4× the most obtainable history, so a wider universe would have to
  supply the power through names alone. The condition is recorded with that factor so the
  next person does not have to rediscover it.

## What this rule does not do

- It does not say how many candidates must die, because with three testable candidates
  that number is forced and stating it would be theatre. The content is in what `alive`
  requires, not in a count.
- It judges **forms**, not candidates. A candidate with one `alive` form continues on that
  form only.
- It is silent on paper trading and live trading, which are gates G3 and G5 and have their
  own criteria.
- `benchmark_annual_return` is an annualisation of figures measured over **4.3 years of
  in-sample history**. If the benchmark period changes, the floor changes, and the rule
  reads the config rather than a number typed into it.
