# What the free tools already do — and where we differ

Task `p0e`. Checked 2026-10-12.

## Why this was asked

The statistical core of our sheet (adjusting a result for how many variants were
tried) is a published academic method — the Deflated Sharpe Ratio, Bailey &
López de Prado — with a Wikipedia page and free online calculators. If traders
wanted it, those calculators would be well known. They are not. This task asks
what they actually give, so we stop guessing.

## What is out there

| tool | input | costs | mirror | clustering | certificate | audience |
|---|---|---|---|---|---|---|
| **auditzk PBO calculator** (free, web) | **summary numbers only** — Sharpe, length, N trials, k settings, skew, kurtosis | no | no | no | no | anyone |
| **backtester.run** | explains DSR; no calculator on the page | — | — | — | — | — |
| **MQL5 article** | code you paste into an EA | — | no | no | no | MT5 developers |
| **overfit-detector** (GitHub) | **trade CSV or MT5 report** | **no model**; reports break-even extra cost per trade instead | **no** | **no** | no (JSON/MD/HTML report) | Python CLI, developers |

`overfit-detector` is the closest thing found: same input shape, Deflated
Sharpe, PBO/CSCV, Monte Carlo, hold-out decay, profit concentration by top
trade / best month / symbol. It had **0 stars, 0 forks and 3 commits** when
checked — new, and unused.

## What this settles

**The statistics are not a differentiator and we must stop treating them as
one.** They are in textbooks, in a free web calculator, in an MQL5 article and
in a public repository that accepts the same file we would.

## What is left to us

1. **A measured cost model.** The free calculator ignores cost entirely.
   `overfit-detector` says plainly that fills, spreads and slippage are outside
   its view and instead asks how much extra cost would break the edge. We
   measured real cost — spread by price band, per-share commission, the dated
   tick rule — so we answer what the result *was* after cost, not how fragile it
   is to a cost nobody measured.
2. **The long/short mirror.** Found nowhere.
3. **Two-way clustering, symbol × day.** Standard in academic finance, found in
   none of these.
4. **A verifiable certificate.** None of them issue anything a third party can
   check.
5. **A non-technical audience.** Every tool found is a web form for summary
   numbers or a Python CLI. None takes a broker file from someone who does not
   write code and returns a verdict they can show a buyer.

## The one sentence

**They compute a statistic; we issue a verdict on a real trade file, after real
measured cost, that a third party can verify.**

## Honest reading of the demand signal

A free calculator exists and is obscure; a free tool with our input shape exists
and has no users. That is weak evidence against demand — or evidence that the
form on offer (a bare number, no cost, no stamp, developers only) is not the
form people want. **Both readings remain open.** No demand test is planned, so
this stays unresolved by decision.
