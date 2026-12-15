# Pre-registration: re-pricing published AI-trading claims

Task `mza`, path T. **Written and committed before a line of the code
that will do it, and before any cost arithmetic on any paper.** Dated
2 November 2026.

Path T exists for one reason, written in the plan before any of this:
**our credibility is zero.** Nobody has heard of us, and a sheet that tells a
stranger their record proves nothing is a hard thing to be told by nobody. The
answer is not a louder claim about ourselves; it is a piece of arithmetic
anybody can check, about numbers somebody else published.

## 0. What this is NOT

**It is not an exposé, and it will not be written as one.** Several of these
benchmarks say in their own text that they do not model trading costs, and at
least one peer benchmark states plainly that most prior ones ignore them. **So
the omission is not our discovery and will not be presented as a discovery.**

What is missing is a **number**: how large the omitted cost is against the
advantage the paper reports. That is the contribution, and it is the only
contribution claimed.

It is also not a re-run of anybody's agent. We cannot run their models and will
not pretend to. **We re-price the figures they published, under our own
measured cost model.** Everything below inherits that limit, and the report
will say so in its own first paragraph rather than its last.

And it is a criticism of arithmetic, never of people. Papers are named and
quoted; authors are not characterised. No private correspondence is published.
No claim is made about which model is better than which.

## 1. The question

> For a published benchmark that reports an agent beating its own baseline, and
> that does not charge trading costs: **how big is the cost we measure, against
> the advantage they report?**

The answer is a ratio with an interval, never an adjective.

## 2. The selection rule, fixed before any claim is chosen

`mzb` picks the claims. It picks them with this rule and no judgement:

1. **Universe.** Papers on arXiv with an evaluation of an LLM or agent trading
   a financial market, posted between `2024-01-01` and `2026-10-31`, that
   report a portfolio return, Sharpe or Sortino for an agent *and* for a
   baseline of their own choosing.
2. **Keep only those where all of:**
   a. the paper reports a **numeric advantage** over its own stated baseline;
   b. the main body charges **no trading cost** — tested by searching the full
      text for a fixed word list, committed here so it cannot be tuned later:
      *commission, fee, fees, slippage, spread, transaction cost, trading cost,
      market impact, turnover*;
   c. the **decision frequency and the universe are stated**, so turnover can
      be bounded;
   d. the figures are in the paper as numbers, not only in a chart.
3. **Rank the survivors by the SIZE OF THE REPORTED ADVANTAGE, descending, and
   take the top three.**

Point 3 is the important one and it is deliberately against our own interest.
**The biggest claims are the hardest for our thesis**, because a large edge is
the one most likely to survive a cost charge — and they are also the ones
people quote. A rule that let us take the weakest papers would be the same sin
we are measuring: searching until the answer comes out the way we wanted.

**The candidate list and the ranking are committed before any cost is
computed.** If a selected claim turns out to be uncomputable (§5), it is
reported as uncomputable and **not replaced**. Substituting a paper after
looking at it is selection.

## 3. What is computed, and in whose favour

For each selected claim:

* **Turnover**, in this order, and the order is fixed here:
  1. from the paper's own released trade logs, if the repository is public;
  2. from figures stated in the paper;
  3. otherwise the claim is **UNCOMPUTABLE** and is dropped with that label.
* **Cost**, from `engine/markets/us_equity.py` and the spreads measured in
  `docs/cost-model.md` — a measurement of ours, not a number chosen for this
  task. Where the market is not US equities, the matching model in
  `engine/markets/` is used and named.
* **Every uncertainty is resolved in the paper's favour**, and the list is
  fixed now: the lowest turnover consistent with what they describe, the
  lowest spread in the measured distribution for instruments of that kind,
  zero commission, and no market impact. **If the claim survives that, it
  survives.**

The direction is not a courtesy. It is the only way the result is worth
publishing: a claim we erase only by charging it generously is a claim we have
not erased.

## 4. The three outcomes, named before the numbers exist

Let `advantage` be the paper's reported agent-minus-baseline figure and
`cost_low`, `cost_high` the ends of our measured cost interval for the same
period and turnover.

* **ERASED** — `cost_low > advantage`. The cost exceeds the whole reported
  advantage even under the assumptions most favourable to the paper.
* **SURVIVES** — `cost_high < advantage`. The advantage is larger than the cost
  under every assumption we are willing to make.
* **UNDETERMINED** — anything else. Reported as undetermined, in those words,
  with both ends printed. **Not "probably erased".**

A second, separate arm, because a surviving advantage can still be luck:

* **Their own luck floor.** The bar comes from **their own trial count** — the
  number of models and seeds *they* report — through `sidak_threshold` and
  `expected_best_t`, never from our ledger. This is the same rule the product
  applies to a submitter and it is applied to a paper unchanged.
* Computing it needs the dispersion of their results. Where a paper does not
  report enough dispersion to form a t, this arm is **UNCOMPUTABLE** and says
  so. It is not replaced by a dispersion we assume.

## 5. What would mean we are wrong

Stated now, so it cannot be renegotiated later:

1. **SURVIVES on any selected claim** means our standing position — that
   published AI-trading results do not survive their own trading costs — is
   **false for that claim**, and the report says so in the same sentence as the
   number.
2. **If all three survive**, the position is false as a generalisation and path
   T has refuted us rather than anybody else. It is published exactly as
   loudly.
3. **If the costs turn out to be small against the advantages**, we publish
   that the omission did not matter to those headlines — which is the opposite
   of the point we set out to make.
4. **If every selected claim is UNCOMPUTABLE**, the finding is that these
   papers do not report enough to be re-priced by a reader. That is a
   publishable result about reproducibility and **not** a licence to go looking
   for easier papers.

## 6. The duty that comes from how this one started

The landscape for this document was surveyed with the help of a web reader, and
**not one fact about any paper from that survey may be used as a fact.** Every
number, every quotation and every absence in `mzb` and `mzc` must be read from
the paper itself and quoted verbatim with its section, and a fact that cannot
be found that way is recorded as not found.

This clause is here because the risk is specific and ours: a summary of a paper
is exactly the kind of plausible, unchecked input this whole project exists to
refuse in a trading record, and it does not become acceptable because the
subject is a paper. An absence is the easiest thing in the world to get wrong
by reading a summary — the claim "this paper charges no costs" is a claim about
every page of it, including the appendices.

Two specific traps, named in advance:

* **Versions.** A paper can have several arXiv versions with different numbers.
  The version read is cited, with its date, and a later version is treated as a
  different paper rather than a correction to be merged.
* **Appendices.** "No cost model anywhere" requires the appendices. If they
  cannot be retrieved, the claim becomes "no cost model in the main body, and
  the appendices could not be read", with the list of what was unreachable.

## 7. Publication

`mzd` publishes the result **whichever way it comes out**, with:

* the verbatim claims and the version and date of each paper read;
* our arithmetic, in full, with the inputs, so it can be redone against us;
* every UNCOMPUTABLE, including the ones that stopped us;
* the limit from §0 — that we re-priced published figures and did not re-run
  anybody's agent — at the top, not the bottom.

Nothing is sent to any author for comment before publication and nothing is
withheld after it. If an author shows our arithmetic is wrong, the correction
is published in the same place with the same prominence.

---

## Amendment 1 — how the candidates are enumerated, and how the papers are read
### Committed 2 November 2026, before any candidate list was produced and before any paper was read

Two things §2 left executable only in principle.

### 1.1 The enumeration

The universe in §2.1 is "papers on arXiv with an evaluation of an LLM or agent
trading a financial market". That is a description, not a procedure. The
procedure, fixed here:

* **Four queries, written from the task and not from any result**, run as web
  searches:
  1. `LLM agent stock trading benchmark return baseline`
  2. `large language model trading agent backtest Sharpe baseline arXiv`
  3. `LLM portfolio management agent benchmark evaluation returns`
  4. `AI agent trading benchmark outperforms buy-and-hold`
* From each, **the first four distinct arXiv identifiers in the order
  returned**. Not the most cited, not the most relevant-looking: the order the
  search gives.
* Deduplicate by identifier, keep only arXiv (a versioned document that a
  reader can fetch at the same version we did), and **cap the list at ten**.
* **The candidate list is committed before any paper is read**, so a candidate
  cannot be dropped later for being inconvenient. A candidate that fails a
  filter in §2.2 is recorded with the filter it failed.

If the queries return fewer than three usable candidates the whole exercise is
reported as that, and no fifth query is invented.

### 1.2 How the papers are read, and a route that was tried and refused

§6 forbids using any fact that came from a summary, "including an AI reading of
it". **That clause binds this project's own tools, and it bit immediately.**

In this session Claude Opus 5.5 has no page-fetching tool of its own. The only route to
a page is a subagent, whose output is prose it wrote after reading — which is
exactly what §6 excludes. It was tried: the subagent fetched
`arxiv.org/pdf/2510.02209` successfully, and reported that the PDF had been
**converted to text inside the fetch and no file was left behind**, so nothing
of the paper reached Claude Opus 5.5 except the subagent's own words.

That route is therefore refused for facts, and the refusal is recorded here
rather than quietly worked around:

* **The PDFs are downloaded by the user, in a browser, into a folder on his
  machine, and Claude Opus 5.5 reads them itself** — its file reader renders PDF pages.
  A quotation in `mzb` or `mzc` comes from a page Claude Opus 5.5 has looked at.
* The subagent's earlier survey stands as what §6 already says it is: the
  reason the rule could be written about papers that exist, and **not a source
  of any fact.**
* One further reason to keep it that way, observed in the same test: the text
  extracted from that PDF arrived with an unrelated block of instructions
  appended to it, which the subagent said it ignored. Fetched text is input,
  not instruction — and a fact laundered through a reader that has just been
  handed someone else's instructions is worth even less than an ordinary
  summary.

**Nothing in `mzb` or `mzc` may cite a paper Claude Opus 5.5 has not read as a file.**
If a PDF cannot be obtained, that candidate is UNCOMPUTABLE under §5.4 and is
reported, not replaced.
