# Decision: two sites, one engine

Task `pba`. Decided by Saber, 2026-10-16.

## The decision

**Two separate sites.** One for the financial markets — futures, equities,
forex, crypto. One for betting and prediction markets.

The reason it was asked at all: a single sheet that covers both the S&P 500 and
Sunday's NFL slate is not taken seriously by the financial audience, whatever
the statistics on it say. That is a fact about how the audience reads a brand,
not about the arithmetic, and no amount of correctness fixes it.

The specimen written for a bettor on 2026-10-14 settled the second half of the
argument. The two audiences do not share a vocabulary: the futures sheet says
"clustered t against the Šidák bar for 40 variants tried", and the betting sheet
has to say "a Sunday where the favourites all cover is one thing happening, not
nine". Those are not two translations of one page. They are two pages.

## What is NOT being split

**The engine.** `engine/` stays one codebase with one cost interface, one
reader, one sheet structure and one renderer. Two sites means two front doors,
two domains and two sets of words. **It does not mean two of anything that
computes a number.**

This has to be said plainly because the failure is easy and quiet: a second site
grows a second copy of the checks "because betting is different", the two copies
drift, and `analysis/reproduce_phase_8.py` — the only independent evidence that
any of this arithmetic is right — is then testing one of them while the other
ships. If a market needs different behaviour it gets a different cost model and
a pre-registered difference in a named line, in the one engine, as futures and
betting both already do.

## What it costs

Two brands to build trust for instead of one, two sets of copy to write and
keep honest, and the sheet's language reviewed twice because
`tests/test_sheet_language.py` has to pass against both vocabularies. Risk
three in the business model — "our credibility is zero" — is paid for twice.

## Recorded with the decision: the betting output will probably be rebuilt

Saber's own words, and this is the part worth having in writing: **the output we
are currently planning will come out strange and close to useless for betting
and prediction markets.** Ten lines, three of which do not transfer cleanly (G3
has to be re-specified, C3 has no benchmark, and R does not exist because a bet
has no stop), delivered to someone who has never read a statistics textbook.

The decision is to **build it as the plan says anyway**, ship it, and keep
the rework for the end — as a change to the betting site only, after the sheet
has been in front of real records. Task `pbz` is at the end of the plan for
exactly that, and it is deliberately the last item rather than a blocker, so
that nothing waits on a redesign we cannot specify yet.

The reason to do it in that order rather than redesign now: the calibration
study (`pbc`) is the only measurement in this whole project that can tell us
whether our verdicts are any good — betting settles in hours where futures
settles in years. Running it needs the sheet as specified, not as improved. A
redesign before the measurement would be a redesign justified by taste.

## What would change this decision

One site, if it turns out the financial audience does not care — which would
show up as paying customers arriving from the betting side and asking for
futures, or the reverse. Nothing short of that: a brand decision reversed on an
opinion is not a decision.
