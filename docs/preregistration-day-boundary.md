# Pre-registration: the session boundary for 24-hour markets

**Written before any code. Task `p0b`.**

## The problem

Two-way clustering groups observations by symbol and by **day**. A stock market
supplies the day: it opens and it closes. Crypto does not. The boundary is
therefore ours to choose, and the choice changes the clustered standard error,
which changes the verdict. A choice made after seeing results would be a search.

## The quantity

The clustered t-statistic of a submitted record, computed with observations
grouped by symbol and by session, where a session is a 24-hour window.

## The chosen boundary

**00:00 UTC.**

Reason, fixed in advance: it is the boundary the exchanges themselves use for
daily candles and for funding settlement. It is a convention external to us and
external to any particular record, so it cannot have been picked to favour an
outcome.

## The falsification clause

The same t-statistic is also computed at **08:00 UTC** and **16:00 UTC**.

**If the verdict (pass or fail against the record's own bar) is not the same
under all three boundaries, the sheet reports the record as
`boundary-sensitive` and issues NO grade.**

Rationale: if the answer depends on an arbitrary choice of ours, there is no
answer. A grade issued under those conditions would be our artefact, not a
property of the record.

## What this does not do

It does not claim 00:00 UTC is correct in any deeper sense. It claims only that
it was chosen before any result was seen, and that the sheet refuses to grade a
record whose verdict rests on that choice.
