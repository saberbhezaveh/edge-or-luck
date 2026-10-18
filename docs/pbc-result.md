# pbc — the calibration study's one look, and what it found

Run once, on 18 October 2026, against the records frozen in commit `4e27d54`
(combined SHA-256 `4bdf7003…`). The specification it was run under was
committed in full before any record was downloaded:
`docs/preregistration-calibration.md`, with Amendments 1, 2 and 3. The raw
output is `docs/pbc-result.json`.

## The reading: UNDERPOWERED

| | bps per position, after the cut |
|---|---|
| Ours — passed minus not passed | **+2,275** |
| The cheap benchmark — top half minus bottom half by past result | **+4,465** |
| **LIFT = ours − benchmark** | **−2,190** |
| 95% interval, clustered by date, 2,000 replicates | **[−5,102, +407]** |

The interval contains zero. Under the clause registered before the data —
"if the interval for LIFT contains zero, the study is reported as underpowered,
not as a refutation and not as a confirmation" — **this study does not settle
the question in either direction.**

## What must be said in the same breath

The point estimate is **negative**, and not by a little: on these records the
cheap benchmark separated future results about twice as well as our verdict
did. Calling the study underpowered is the registered reading, and it is also
the reading that happens to spare us. So both facts go on the record together,
and neither is reported without the other:

1. The interval spans zero, so **nothing is established**.
2. Everything that was measured points **against** the sheet's statistical
   content adding anything here, and **not one measured thing points for it**.

An underpowered study is not permission to assume the answer we wanted.

## The two clauses that collided, and how it was resolved

The pre-registration contains two rules that this result puts in conflict:

- The **falsification clause**: "if LIFT is not greater than zero, we publish
  that" — with a sentence written out in advance.
- The **inconclusive clause**: an interval containing zero is reported as
  underpowered, never as a refutation.

LIFT is not greater than zero, and the interval contains zero, so both fire.
`study.py` resolved it by reporting `underpowered` and publishing no sentence
(`published_sentence: null`). That is the right call on the narrow question —
the pre-written sentence asserts that our verdict *did not* separate better,
which is a claim about the world that an interval this wide cannot support, in
either direction.

**But the resolution is recorded here rather than left to the code**, because a
researcher who publishes a positive result at face value and retreats to
"underpowered" when the sign goes the other way has not been honest, whatever
the code printed. The disclosure above is what keeps the two clauses from
becoming an escape hatch. **This note was written after the result; it changes
no number and no rule, and the analysis was not re-run.**

## Why the interval is so wide

| | |
|---|---|
| Wallets in the September 2025 frame | 147,590 |
| Fewer than 200 positions before the cut | 145,034 |
| Fewer than 100 positions after the cut | 869 |
| **In the study** | **1,687** |
| Of those, passed | 339 |
| Of those, not passed | 1,348 |

Two things drive the width. The study is 1,687 wallets, of which only 339
passed. And per-position returns on a prediction market are enormous and
skewed — a position bought at 0.02 that resolves YES is +4,900% on its own — so
a handful of days move the group means a long way. Clustering by date, which
the design requires and which is correct, then makes an already wide interval
wider.

The pre-screen in the downloader counted distinct tokens bought before the cut
(145,034 failed it under the study's own position definition, against 144,021
under the looser necessary condition the downloader applied). The looser
condition was deliberate: it could only ever keep wallets the study would later
drop, never drop one the study would have kept.

## What this does and does not change

- **The sheet's thresholds are not validated.** They are also not refuted. They
  remain what they always were: a measurement, with the arithmetic shown.
- **The sheet never claimed to predict.** Nothing on it says a passed record
  will earn more next year, and this result is the reason that stays true.
- **It says nothing about futures or equities.** It did not say so before, and
  it says even less now (task `pbd`).
- **Two lines could not run at all here**: C3 on all 1,687 wallets (no stops
  exist on this venue) and G3 on 1,300 of them (the record is nearly all buys).
  Whatever the sheet's statistical content is worth, this venue could only ever
  test part of it.
- **The verdict flipped under LIFO for 105 of 1,687 wallets (6.2%)**, which is
  reported as the design requires and excludes nobody.

## The ledger

One look was registered. **One look has now been used.** There is no second
run of this study on these records, and the records are frozen by hash. A
different question needs a different pre-registration and a different sample.
