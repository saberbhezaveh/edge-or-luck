# The economic bar does not need R

**Written 1 November 2026, BEFORE the code was changed and before the study was
re-run.** Task `p1h`.

`prb` reported that `C3` — "better than doing nothing", the line that asks the
only commercially interesting question — did not run on a single one of 25 real
records. The reason given, which is the reason in the code, was: *the bar is
expressed in R, R needs a stop, and no fill export carries a stop.* That
reading was wrong, and it was wrong in our own arithmetic, not in the data.

## 1. The bar was never in R

`analysis.stopping.economic_threshold` is this:

```python
needed_net = target / (trades * RISK["max_position_pct"]) * BASIS_POINTS
return (needed_net + cost_bps) / per_r_bps
```

Every quantity above the last line is **basis points of notional**. `target` is
the benchmark's annual return, `trades` the record's own firing rate capped by
our overtrading rule, `max_position_pct` our own position cap. The derivation
is: if you take `trades` positions a year, each at `max_position_pct` of equity,
and each keeps `x` bps, then your year earns `trades * max_position_pct * x`.
Set that equal to the benchmark and you get `needed_net`. **No stop appears
anywhere in it.**

The final division by `per_r_bps` — the average stop width — is a **unit
conversion**, applied so that the bar could be compared with a research number
that happened to be quoted in R. It is not part of the question.

## 2. And in R it is the wrong quantity, not merely a different unit

Measured, on a record whose stops vary between about 1% and 5% of entry price
(24 trades, `/tmp` probe, reproduced in the test added with this change):

| | bps |
|---|---|
| mean `net_bps` — what each trade kept per unit of capital | 93.12 |
| mean `net_r` × mean `stop_bps` — what the R route compares | 168.88 |

**81% apart.** Dividing each trade by its own stop and then averaging weights
tight-stopped trades up. That weighting has a meaning for the *statistical*
lines — cost is charged per share while the result is against the stop, which
is why the research measured in R — but it has no meaning for the question "did
this earn more than the index". That question is about money against capital.

And note the direction: the R route came out **more generous** here, not more
conservative. So this is not an error in the only direction we allow.

## 3. A second, separate error found while checking the first

The bar includes `+ cost_bps`, which makes it a bar for a **gross**
measurement. `analysis/stopping.py` compares it against a gross figure, which
is correct there. `engine/checks.py:c3_beats_doing_nothing` compares it against
`measure(frame, "net_r")`, which is **net of cost**. Measured on the ordinary
test record:

```
bar  x mean stop_bps = 13.5351 bps   = needed_net (12.7679) + cost (0.7672)
got  x mean stop_bps = 93.1199 bps   = mean net_bps exactly
```

The two sides are the same quantity in the same unit, and the left one carries
the cost twice. **C3 has been charging every record its costs twice since the
line was written.** It has never been caught because no real record ever
reached C3, and no test pinned which side of the cost each figure sits on.

Here that inflates the bar by 6%. It is in the permitted direction — it makes a
record look worse — but a threshold that double-counts is not a conservative
choice, it is a mistake with a lucky sign.

## 4. The change

* `analysis/stopping.needed_net_bps(n, days, target=None)` is extracted, and
  `economic_threshold` is rewritten to call it. **The research function's value
  does not change** — `analysis/reproduce_phase_8.py --strict` must still give
  1.26e-13 or better, and that is the gate on this task, exactly as it was for
  `p4c`.
* `C3` measures **`net_bps`, always**, whatever unit the rest of the sheet uses,
  and compares it against `needed_net_bps`. No cost term on either side: both
  are net.
* So `C3` runs on a record with no stops, and gives the same answer on a record
  whose stops are present as on the same record with the stop column removed.
  That last property is the sharpest test of this whole document and it is
  written as one.
* The sheet's standing note about missing stops must stop naming C3 among the
  checks it disables.

## 5. What this does NOT fix

* **It does not give anybody a stop.** `net_r` still needs one, and the
  statistical lines still fall back to bps without it. The reason the research
  preferred R is unchanged and is still the right reason for those lines.
* **It does not validate any threshold.** The standing line from `p3d` — that
  our thresholds have never been validated against what happened after a sheet
  was issued — applies to this bar exactly as before. `pbc` is still
  UNDERPOWERED.
* **It changes verdicts.** Records that were `not_proven` because a line could
  not run may now be graded, in either direction.

## 6. The disclosure that matters

**This change was decided AFTER seeing that 2 of the 25 real records failed no
line at all and were held back only by C3's `not_run`.** That is the definition
of a motivated change, and pretending otherwise would be worse than the bug.

Three things are offered against it, and the reader may weigh them:

1. **The argument is arithmetic and checkable without any record.** Section 1 is
   a reading of six lines of our own code; section 3 is an identity between two
   printed numbers (`got x per_r == mean net_bps`) that a test now pins. Neither
   depends on the 25 records, and both would have been true in May.
2. **The direction was not chosen.** Removing the double-charged cost makes the
   bar *easier*; moving from R to bps made the measured side *smaller* in the
   probe above (93.12 against 168.88), which is *harder*. The net effect on any
   given record was not known when this was written and is not predicted here.
3. **This document is committed before the study is re-run**, and the re-run
   reports every record's C3 outcome, not a count chosen afterwards.

What is predicted, and will be wrong if it is wrong: **C3 will run on 25 of 25**
(C1 priced 25 of 25, so every record has a net). **How many pass is not
predicted.** If 2 of 25 come out graded, that number is reported together with
this disclosure, in the same sentence, forever.

The pre-registration permits this re-run: *"If our code crashes we may fix it
and re-run against the stored data — the data is not re-rolled, only the code is
fixed"* (`docs/preregistration-real-record.md`, "One look"). The window is not
re-fetched and the selection is not re-run.
