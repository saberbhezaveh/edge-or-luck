# `mzb`: somebody published our argument in May, and the first paper read says so

2 November 2026. The result of the candidate list in `docs/mzb-candidates.md`,
read by the method Amendment 1 fixed.

## 1. How these papers were actually read

The ten PDFs were downloaded **by Saber, in a browser, onto his own machine**,
because the pre-registration's §6 forbids using a fact that came from an AI
reading of a paper and Amendment 1 recorded that the only page-fetching route
available in this session is exactly that. The files were then read by
Claude Opus 5.5: extracted to text with `pdftotext` — a deterministic tool on the
file itself, not a summary — searched for the word list committed in §2.2(b),
and the relevant pages read.

Third-party PDFs are not committed to this repository.

## 2. The word list, counted over all ten

Occurrences of each committed word, whole corpus of each paper. **This is a
screen, not a verdict**: a word can appear in a related-work sentence or in a
limitations note without a cost being charged anywhere.

| arXiv | commission | fee | slippage | spread | transaction cost | trading cost | market impact | turnover |
|---|---|---|---|---|---|---|---|---|
| 2412.18174 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2510.02209 | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 0 |
| 2511.03628 | 0 | 6 | 1 | 1 | 2 | 0 | 0 | 2 |
| 2602.00082 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 4 |
| 2605.12532 | 0 | 5 | 4 | 4 | 4 | 0 | 1 | 0 |
| 2605.16895 | 11 | 1 | 4 | 7 | 0 | 0 | 7 | 0 |
| 2606.29771 | 10 | 8 | 5 | 8 | 3 | 0 | 2 | 21 |
| 2607.15414 | 2 | 3 | 0 | 5 | 4 | 0 | 3 | 0 |
| 2608.09988 | 0 | 1 | 2 | 14 | 1 | 1 | 4 | 21 |
| 2608.18099 | 0 | 1 | 0 | 4 | 1 | 0 | 0 | 31 |

## 3. The finding that ends the exercise as written

Candidate 3 is **`arXiv:2605.16895v1 [cs.CE], 16 May 2026, "The Alpha Illusion:
Reported Alpha from LLM Trading Agents Should Not Be Treated as Deployment
Evidence"`** (Ye, Han, Hu, Bu, Chen, Wen, Mandic, Sun, Yinghui, Xu).

Read first, because `docs/mzb-candidates.md` said what we are allowed to claim
depends on it. It does. Verbatim, from the Abstract:

> "We take a position on that gap: reported alpha from end-to-end LLM trading
> agents should not be treated as deployment evidence."

> "Current public evidence cannot yet distinguish robust predictive ability from
> temporal contamination, unmodeled frictions, short-window Sharpe uncertainty,
> narrative fitting, and parametric priors."

From §2.3, "Real-World Friction: Better Prediction Does Not Imply Higher Net
Return", the gross-to-net decomposition is given as equation (1) with
commission, time-varying spread and an Almgren–Chriss impact term, plus token
cost for LLM systems, and then:

> "Across FinMem, TradingAgents, FinAgent, FinCon, and QuantAgent, 35 of 40
> system × friction-component cells are unmodeled (coverage matrix in Appendix
> B, Figure 4); reported gross Sharpe is therefore an upper bound on any
> deployable net Sharpe."

> "Figure 1 anchors this gap on a one-year, five-ticker reproduction of
> TradingAgents and QuantAgent: charging commission, token cost, spread, and
> market impact (full setup in Appendix B), portfolio Sharpe drops from 0.43 →
> 0.22 for TradingAgents and from −0.96 → −1.15 for QuantAgent, and both agents
> end below buy-and-hold."

And §2.4 is the multiple-comparisons arm, with Lo's Sharpe standard error as
equation (2) and:

> "repeated search over candidate signals, rule sets, and window choices
> inflates the false-positive rate."

They also publish a protocol suite P1–P6 — P5 is "Layered gross-to-net
cleansing" — and a reproduction harness.

**So every arm of path T was published five and a half months ago, by people
who went further than we planned to go.** The pre-registration said we would
re-price *published figures* because we cannot run anybody's agent. They ran
the agents.

*Read so far: the abstract, §1, §2.3, §2.4 and the protocol table of that
paper. Not the appendices. Nothing above is reported as anything but what those
sections say.*

## 4. And the demonstration that §6 was not a formality

Before this task, a subagent was asked to read StockBench and reported, in its
own words:

> "Absent. No sentence in the text read mentions commissions, fees, slippage,
> spread, or market impact. The main body (§1-§6, Tables 2-4) was read in
> full."

**That is false.** Read from the file, StockBench's own §7 Limitations says:

> "In addition, we focus on large U.S. stocks and do not model trading costs,
> slippage, or liquidity limits, which makes trading easier than in real
> markets."

The paper discloses the omission itself, in plain words, in a numbered section.
An absence is the hardest thing to establish from a summary, which is what §6
said in advance — and the very first paper checked proved it. Had `mzc` run on
that summary, it would have accused a paper of hiding something it states on
its own page.

This also settles §0 of the pre-registration beyond argument: **the omission is
not our discovery.** The authors say it, and a position paper had already
assembled the whole case.

## 5. What is left that is ours

Not a critique. At most two small things, and they are additions to somebody
else's result rather than results:

* **A measured spread distribution.** Equation (1) needs an `s_t` and the
  papers that model nothing need a number. `docs/cost-model.md` has one that
  was measured rather than assumed: 1,993 real NBBO quotes, median half-spread
  0.89 bps, 0.22 bps for SPY to 6.35 bps for the thinnest name, 2.79× the rest
  of the day in the first bar. That is a contribution to their P5, offered as
  such.
* **The product.** The sheet is not a critique of papers; it is a per-record
  inspection a stranger can run. This paper's existence **helps** it: the case
  that reported numbers need structural tests before they mean anything is now
  made in the literature by somebody other than us, which is a better answer to
  "our credibility is zero" than a report of our own would have been.

## 6. The recommendation

**Close path T as a citation, not as a critique.** `mzb` has answered the
question path T existed to answer, in the only way that was ever going to be
honest: somebody else answered it first, and the thing to do with that is to
cite them where we would have claimed it.

`mzc` and `mzd` as pre-registered would be a duplicate with a smaller dataset
and no agent re-runs. Writing it anyway would be the thing this project refuses
when a submitter does it: publishing because the plan said to, after the
evidence stopped supporting the plan.

Saber decides. The options as put to him are recorded in the plan entry.

---

## 7. The decision, taken 2 November 2026

Saber was given the three options and handed the choice back. So, stated
plainly:

**Path T closes. `mzc` and `mzd` are not done and will not be done as written.**

What takes their place is three sentences rather than a report:

1. **Where this project would have claimed the argument, it cites
   `arXiv:2605.16895` instead.** The claim "published AI-trading results do not
   survive their own trading costs" is not ours to make first, and the only
   place it was written down as ours was the pre-registration that set out to
   test it.
2. **Risk number three — "our credibility is zero" — is better answered by
   their paper than by ours would have been.** A position paper with a
   reproduction harness, by ten authors across six institutions, arguing the
   premise our product rests on, is an external citation we could not have
   bought. Path T existed to produce exactly that effect and it now exists
   without us.
3. **Our measured spread distribution is offered as an input to their P5, and
   nothing more.** Their equation (1) needs an `s_t`; `docs/cost-model.md` has
   one that was measured rather than assumed — 1,993 real NBBO quotes, median
   half-spread 0.89 bps, 0.22 bps for SPY against 6.35 bps for the thinnest
   name, and 2.79× the rest of the day in the first bar of the session. If
   there is ever a reason to publish it, it is published as an addition to
   their protocol with their citation on it, not as a finding of ours.

**What would change this:** a selected claim whose reported advantage is large
enough that their 35-of-40 coverage matrix does not already cover it, or a
market their reproduction did not touch where we hold measured costs and they
hold none. Neither is in the candidate list, and looking for one *after*
reading their paper would be searching for a gap to fit a plan into — which is
the thing this project refuses.

The nine unread candidates stay unread. That is recorded rather than tidied
away: the exercise stopped because its premise went, not because the papers
ran out.
