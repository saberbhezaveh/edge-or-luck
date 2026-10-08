# What would be enough?

Phase 8, task 1. Written **before any candidate's code exists**, and that order is
the point: an effect below the bar cannot clear it however the test comes out, so
the hypothesis is cheaper to kill here than in a module. Walk-forward's P1 was
predictable before the run because somebody did this sum first; this is that sum
for the five candidates in `WAYS.md`.

Reproduce every number here with:

    python analysis/power.py                  # the table
    python analysis/power.py --record         # ... and log the looks

Measured on the in-sample panel only: **32,961 symbol-sessions, 31 symbols, 1,064
sessions**, 2021-09-22 to 2025-12-31. The seal is enforced, not trusted —
`_assert_sealed` raises if a held-out symbol or a sealed date reaches the
measurement. Ledger at the time of writing: **318 trials, Šidák bar 3.77**, luck
floor 2.91.

## Two bars, and which one binds is the whole question

**The statistical bar.** A single result must clear |t| = 3.77. So the smallest
effect worth coding is `3.77 × SE`. The standard error is not a property of the
hypothesis — it is a property of this universe's correlation structure, which is
measurable now, without knowing whether any effect exists. That is why this
measures variances and not means.

**The cost bar.** An effect can be real, significant and worth nothing. The
measured round trip is **1.78bps** and it is paid per share whatever the horizon,
so the second number is what the smallest *significant* effect is **worth**:
required |r| × sd(outcome). The ratio of worth to cost is the margin the
candidate has to live in.

## The table

Clustering is two-way (symbol × day) throughout, the same estimator the rest of
the project reports. "worth" is what an effect at exactly the bar would earn
gross; "cost" is that candidate's own legs, priced from the measured spread
table — the opening bucket where it enters at the open, the plain bucket
otherwise.

| # | candidate | unit | n | independent units | SE (2-way) | **need \|r\|** | sd(outcome) | worth | cost | **margin** | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | intraday momentum (9:30–10:00 → 15:30–16:00) | symbol-session | 32,961 | 1,064 days / 31 symbols | 0.0196 | **0.074** | 35bp | 2.6bp | 1.78bp | **1.5×** | testable, but see below |
| 2 | end of day (9:30–15:00 → 15:00–16:00) | symbol-session | 32,961 | 1,064 / 31 | 0.0374 | **0.142** | 48bp | 6.7bp | 1.78bp | 3.8× | testable, low prior |
| 3 | gap fade (overnight gap → session) | symbol-session | 32,930 | 1,063 / 31 | 0.0264 | **0.100** | 146bp | 14.6bp | 3.37bp | 4.3× | **testable — best of the four** |
| 4 | conditional reversal (big move + volume → next session) | symbol-session | 2,500 | 727 / 31 | 0.0470 | **0.179** | 234bp | 41.7bp | 3.37bp | 12.4× | **dead on paper** |
| 5 | PEAD | event | 288 | 16 **symbols** | 37.5bp | **143–212bp** of abnormal return | 859bp | — | ~3bp | — | **dead on paper** |
| 6 | the daily-horizon lever (close → 20 sessions) | symbol-session | 32,310 | 1,043 / 31 | 0.0157 | **0.060** | 807bp | 48.2bp | 3.37bp | **14.3×** | testable, and the cheapest thing here |

## There is no single required correlation, and three of us were wrong about it

The plan said **0.115**. `WAYS.md` said anything under **0.05** is dead. A
reviewer said two-way clustering should push it to about **0.15**. Measured, the
requirement runs from **0.060 to 0.179** — and the spread is not noise, it is the
candidates differing in clustering unit and effective n.

- **0.05 is too low for every candidate**, including the most generous. The
  lowest requirement measured anywhere is 0.060.
- **0.115 is the wrong number for every candidate individually** — too high for
  momentum (0.074) and the daily lever (0.060), too low for end of day (0.142)
  and conditional reversal (0.179). It came from the textbook t-formula at
  n = 1,073 days, which is not the standard error of any test we would run.
- **The reviewer's instinct was sound and the stated reason is not there.** They
  expected two-way clustering to inflate the requirement over day-clustering
  alone. Measured, two-way / day-only is **0.94× to 1.09×** — within ±9%, and
  *below* 1.0 for three of the five, because the two-way variance subtracts the
  intersection and the symbol dimension adds little once the day is accounted
  for. The inflation that is really there is against the **naive** error:
  **1.88× to 3.46×**. So anyone computing a requirement from an iid formula is
  out by two to three and a half times, which is the mistake `WAYS.md` made.

The general statement, which is the part worth keeping: **the required effect is
a property of the candidate, not of the project.** It has to be recomputed per
hypothesis, and `analysis/power.py` is where.

## What this changes in the phase

**The within-task-5 order changes.** Intraday momentum was put first for three
reasons — its data is on disk, it trades at the close where there is no spread
effect, and it fires once per name per day. All three hold. But its margin is
**1.5×**, the thinnest of all five: an effect at exactly the bar earns 2.6bp
gross against a 1.78bp round trip, leaving 0.8bp. Its canvas is a 35bp standard
deviation, and the cost model's own uncertainty is a meaningful share of that. So
momentum is first **only once the daily-horizon work (task 2) exists**; at its
native half-hour horizon it is the worst-conditioned candidate in the phase.

**Gap fade moves up**, for two measured reasons. Its requirement is 0.100 against
end of day's 0.142, and the plan's cost objection against it was overstated:
I wrote that its cost floor is "about 2.8× higher", double counting the opening
bucket. Only its **entry** is in the first bar; the exit is not. Measured, it
pays **1.89×** the pooled round trip, not 2.79×.

**Task 2 is confirmed quantitatively.** The daily-horizon row has both the lowest
requirement (0.060) and the largest margin (14.3×). Nothing in the phase is
cheaper on either bar, which is why it is task 2 and not task 5.

**Corrected 2026-10-08, when task 2 implemented it.** This row was first priced
rest/rest at 1.78bp, giving a margin of 27.0×. The backtester then implemented the
signal and a decision at one session's close fills at the **next session's open** --
the widest book of the day -- so the honest round trip is first/rest at 3.37bp and the
margin is 14.3×. Two answers to one question is worse than either, so the table
follows the implementation. It is still the largest margin in the phase by a distance,
and measured in R rather than basis points the gain is bigger than this row shows:
cost per trade falls from 0.0537 R at the two-hour horizon to 0.0031 R at the daily
one, a factor of 17, because the daily stop is twenty-five times wider. See
`docs/daily-horizon.md`.

**Two of five candidates die here, for free.** That is what task 1 is for, and
the stopping rule in task 6 should be written knowing it.

### Candidate 4, conditional reversal: dead on paper

Required |r| = **0.179** on 2,500 observations. Stated without the statistics:
the signal would have to move the expected next-session return by
0.179 × 234bp = **42bp**, which is a quarter of a typical daily move, from one
standard deviation of a two-indicator score. **The condition is what kills it.**
Unconditional, the same close-to-close → next-session question needs only 0.060;
selecting the days where the move is large *and* the volume is high cuts n from
32,000 to 2,500 and triples the requirement. The thing that makes it a story is
the thing that removes the power to test it.

Not coded. The only route back is to loosen the condition until n recovers — at
which point it is no longer the hypothesis that was proposed, and it should be
pre-registered as a different one.

### Candidate 5, PEAD: dead on paper, and not for the reason I gave

The plan parked PEAD behind the announcement-date problem, and yesterday I
argued the route out: the **8-K with Item 2.02** carries the earnings release as
an exhibit and is customarily furnished the same day, unlike the 10-Q. That is
still true. **It is also beside the point**, and this arithmetic is what says so.

The binding constraint is not the date, it is the **clustering unit**. Our
universe holds **16 single names** — the other 15 are index products with no
earnings — and for an event study the clusters are the names, not the days: the
symbol-clustered error (39.6bp) is what the two-way error (37.5bp) is made of,
while the day dimension contributes almost nothing because 288 events spread
over 191 dates are nearly singletons. **This is the opposite of every intraday
candidate**, where the day binds and more history buys power. PEAD's power
problem cannot be solved by more history at all. Only by more names.

So a PEAD study here needs **143bp** of abnormal return over 20 sessions on the
two-way error, or **212bp** on the conservative one. Against the published
record: PEAD was about 5% over a full quarter for extreme-decile hedge
portfolios in the 1980s–90s, about 3% by the late 2010s, and after 2017 the
hedge-portfolio abnormal return is *indistinguishable from zero* — and it
disappeared **earliest in larger firms**, persisting mainly in microcaps
([Why Has PEAD Declined Over Time?][pead]). We would need roughly its historical
maximum, in the size segment where it died first, from 16 names instead of
deciles of thousands, over a window a third as long.

**Consequence: the 8-K work is not bought.** It was a good route to a problem
that is not the binding one. This is the second time in two weeks that this
method has killed an idea of mine before it cost anything — the overnight
premium was the first — and both are worth more than the ideas were.

PEAD is reconsidered when the universe is wide enough to cluster on names, which
is phase 16, not now. The route is written down so nobody re-derives it.

[pead]: https://business.columbia.edu/sites/default/files-efs/imce-uploads/CEASA/Events%20Page/PEAD_Declined_over_time.pdf

## What this document is not

**It is not a result.** No candidate has been tested. The standard errors here
are measured from the data's correlation structure, which needs no effect to
exist, and that is the only reason this could be done before pre-registration.

**The observed correlations were seen anyway, and are in the ledger.** The script
printed them beside the standard errors, which the arithmetic did not need. Six
looks, recorded as trials 313–318 rather than quietly dropped: momentum −0.0107
(t −0.55), end of day +0.0466 (+1.25), gap fade −0.0372 (−1.41, the sign a fade
wants), conditional reversal +0.0045 (+0.09), the daily lever +0.0018 (+0.12),
and the simulated-calendar event mean +41.2bp (+1.10). **None clears the bar and
none is close.** That is a real prior and it is not a verdict: each candidate's
actual form is conditional, and a crude unconditional correlation is the weakest
version of every one of them. It is recorded because it was seen, which is the
rule.

**The event calendar is simulated.** Four reports a year, one date per name per
season, laid over the real return covariance. It answers how precisely this
universe *could* measure such a study. It says nothing about PEAD, which needs
real dates. The first version of it used `hash()`, which is salted per process,
and the answer moved 40bp between two runs of the same script; the offset is now
arithmetic on the ticker, and a test holds it still.

**One suspicion of mine was wrong and the bootstrap said so.** The PEAD row's
effective n came out at 593 of 288 events, which looked like the cluster-robust
formula breaking down at 16 clusters. A Rademacher wild cluster bootstrap over
4,000 draws agrees with the formula to **within 1–2% in every case** — on both
dimensions, for the intraday candidates and for the event study. The formula is
fine. An effective n above the row count is what genuinely negative
within-cluster correlation looks like, not a bug, and `effective_n` now says so
in its docstring.
