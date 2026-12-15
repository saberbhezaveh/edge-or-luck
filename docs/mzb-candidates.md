# The candidate list, committed before any paper was read

Task `mzb`, 2 November 2026. Produced by the procedure in Amendment 1
of `docs/preregistration-benchmark-critique.md`, which was committed before
these searches were run (`40300b6`).

**Nothing in this file is a fact about any paper's contents.** Titles are as the
search returned them and may be wrong; every one of them is checked against the
paper itself. The only properties used here are the arXiv identifier and the
date it encodes, which are properties of the document's identity.

## What the four queries returned

First four distinct arXiv identifiers per query, in the order returned,
deduplicated, first appearance kept, capped at ten. The cap was reached.

| # | arXiv | posted | from query | title as returned |
|---|---|---|---|---|
| 1 | 2510.02209 | 2025-10 | 1 | StockBench: Can LLM Agents Trade Stocks Profitably In Real-world Markets? |
| 2 | 2602.00082 | 2026-02 | 2 | Design and Empirical Study of a Large Language Model-Based Multi-Agent Investment System for Chinese Public REITs |
| 3 | 2605.16895 | 2026-05 | 2 | The Alpha Illusion: Reported Alpha from LLM Trading Agents Should Not Be Treated as Deployment Evidence |
| 4 | 2607.15414 | 2026-07 | 2 | (title not returned) |
| 5 | 2606.29771 | 2026-06 | 3 | CLQT: A Closed-Loop, Cost-Aware, Strategy-Consistent Benchmark for Diagnostic Evaluation of LLM Portfolio-Management Agents |
| 6 | 2608.09988 | 2026-08 | 3 | OpenPM: Auditable Point-in-Time Evaluation for LLM Portfolio-Management Agents |
| 7 | 2511.03628 | 2025-11 | 3 | (title not returned) |
| 8 | 2608.18099 | 2026-08 | 3 | (title not returned) |
| 9 | 2605.12532 | 2026-05 | 4 | AgenticAITA: A Proof-Of-Concept About Deliberative Multi-Agent Reasoning for Autonomous Trading Systems |
| 10 | 2412.18174 | 2024-12 | 4 | INVESTORBENCH: A Benchmark for Financial Decision-Making Tasks with LLM-based Agent |

Every identifier encodes a month inside the window `2024-01-01` to
`2026-10-31`, so none is excluded on date.

One link was returned without a retrievable arXiv identifier — a review page
for a paper called "When Agents Trade: Live Multi-Market Trading Benchmark for
LLM Agents". It is **not** in the list, because the procedure takes arXiv
identifiers and that link did not carry one. Recorded here so the omission is
visible rather than silent.

## The thing to read first, and why it may shrink this whole exercise

Candidate 3's title, as returned, is *"The Alpha Illusion: Reported Alpha from
LLM Trading Agents Should Not Be Treated as Deployment Evidence"*.

**If that paper says what its title suggests, somebody has already published
our argument** — and path T's contribution becomes at most a number added to
an existing result, rather than a result. That would be a finding about us, it
would have to be said plainly in `mzd`, and it would be a reason to make this
exercise smaller rather than to press on as though nothing had been found.

So candidate 3 is read first. Not because the procedure ranks it first — the
procedure ranks by reported advantage, and that needs reading — but because
**what we are allowed to claim depends on it.**

Candidate 5's title says "Cost-Aware", which if true means it does charge
trading costs and is excluded by filter §2.2(b) rather than being a target.
A benchmark that already does the thing we are measuring the absence of is not
a counterexample to us; it is the comparison we should be measured against.

## What has to happen before a single number is computed

The PDFs are read as files, by Claude Opus 5.5, from this machine — Amendment 1 §1.2,
which records that the subagent route was tried and refused for facts. Until a
paper is on disk and has been read, it contributes nothing, and a paper that
cannot be obtained is UNCOMPUTABLE under §5.4 and is reported, not replaced.
