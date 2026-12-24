# Pre-registration: are Polymarket's prices equally calibrated on every topic?

**Written before any code for it, and before one price or one outcome was
looked at by topic.** Task `pcalt`. 24 December 2026.

What was looked at before writing it, and nothing else: that the venue lists
topic words for its markets is *assumed* from its documentation, which does not
say where they sit. So the first thing done is a probe that prints topic words
and counts, never a question, an id or a price (`scripts/probe_topics.py`,
workflow `probe-topics`). No outcome has been compared with any price by topic.

## Why this exists

The weekly calibration says whether Polymarket's price is a fair probability
over all markets together. A reader's obvious next question is whether that
holds for politics as well as for sports as well as for crypto. It is the same
question about the same markets, cut by the topic the venue itself gives, and it
extends the directory from trading records to **public claims**: a market price
is a public claim about the future, and this checks it for luck against the
outcomes. It is about the prices, never about the people who trade them and
never about the people or parties the markets are about.

## What is asked

> **Q.** Among the binary markets that the weekly calibration counts, in each
> topic group, what share resolved yes when the price a week before, and a day
> before, the market closed was in each tenth of the range?

The same table as the weekly calibration, once per topic group.

## The rules for sensitive topics, fixed now

A topic such as elections is where a careless sentence costs most. So:

1. **Groups, never subjects.** The unit is the venue's own topic word (for
   example "politics", "sports", "crypto"), folded into a short fixed list.
   Never a person, a party, a candidate, a country, a court case, an outlet or a
   single market. No sub-group of politics by party or by side is made or
   reported.
2. **No market is ever shown.** No question, slug, id, price or name of any
   market appears in any post, page or file the study keeps. A study that cites
   an example market is a study that has taken a side.
3. **No claim about who is right.** A price that sits below its share says the
   price under-stated how often markets of that kind resolved yes. It does not
   say which side should win, who is biased, who is wrong, or what anyone should
   do. The words are fixed before the result: "markets in this group resolved
   yes more often than their price implied" / "less often" / "no difference
   this sample can tell from chance". No other adjectives about a group.
3b. **No endorsement, no advice, no forecast.** Nothing here supports or
    opposes a party or candidate. It forecasts nothing.
4. **The same words for every group.** The politics group is reported in
   exactly the sentences, chart and order of every other group.
5. **Small groups are folded.** A group with fewer than **100** counted markets
   at the one-day horizon is folded into "other topics" and not reported alone.

## What is fixed now, and what is fixed after the probe

Fixed now: the question; the markets (the same eligibility and the same window
rules as `docs/preregistration-calibration-weekly.md`, nothing changed); the
horizons (7 days and 1 day); ten bins; the Wilson 95% interval; the rules of the
previous section.

Fixed by a dated amendment **after the probe and before any outcome is joined to
any price by topic**: (a) the short list of groups and which venue words fold
into each; (b) the order in which a market with several topic words is given to
one group (every market is counted once); (c) what happens to a market with no
topic word (it is counted in "unlabelled", reported only as a count). The
amendment is made from the probe's counts alone, and a test reads it.

## What is reported

For each group and horizon: markets, average price, share that resolved yes
with its Wilson interval, and the gap. A bin of a group is called **above its
price** or **below its price** only if it has at least **100** markets (higher
than the weekly study's 30, because there are several groups and so several
chances of an accident) and its interval excludes the average price. The Brier
score of each group beside the 0.25 of always saying 50%. A line states how many
group-bin cells were compared, so that a reader can see how many chances there
were for one to look unusual by luck.

## Data and cadence

The weekly state keeps bin counts only and no market identifier, and cannot be
cut by topic after the fact. So the study keeps, from the day the code is
applied, the same bins **per group** beside the existing total, and reads once
the same window as the first edition (25 October to 20 December 2026) to start
from the same place. Counts only; nothing that names a market.

**One edition now, one more after three months**, each posted once as a study
(not weekly), with a chart: the groups' reliability side by side. A study is
posted only if at least three groups have 100 markets at the one-day horizon;
otherwise it waits and says so.

## The falsification clause

If the groups are not told apart from each other and from the whole by this
sample, that is what is published: *"No group of markets stood out from the
others in this sample."* The sentence is fixed now and is not softened by a
result.

## What this does not say

It does not say that any price is wrong, that any market can be beaten, that
any group is easy or hard to predict, or anything about a person, a party or an
outlet. Calibrated or not, a price is not a recommendation.

## Amendment 1, 24 December 2026: the groups, fixed from the probe's counts

**What was looked at.** The probe (`scripts/probe_topics.py`) printed topic words
and counts only. It found that a market carries no topic word itself; its event
does (every one of 600 recent events had tags). Of 546 markets the weekly
calibration would count, drawn from eight days spread over eighty, every one
had an event with tags, and the words were led by crypto (245), sports (142),
politics and elections (99 and under 50 for each election word), geopolitics
and world (27 each), finance (16), technology (22), culture (24). Many words
are about format, not subject ("recurring", "daily", "5m", "hide from new",
"hit price"); those are not topics and are ignored. No outcome was compared
with any price by topic.

**How a market is read.** A market's topic words are those of the event it
belongs to (its first event), taken from the venue's `tags` and lower-cased.

**The groups.** A market is given to the **first** group, in the order below,
that has at least one of its words among that group's words. Every market is
counted once.

1. **Crypto**: `crypto`, `crypto prices`.
2. **Sports**: `sports`, `games`.
3. **Politics and elections**: `politics`, `elections`, `global elections`,
   `us election`, `midterms`.
4. **World affairs**: `geopolitics`, `world`, `middle east`, `military actions`.
5. **Finance**: `finance`, `stocks`, `equities`.
6. **Technology**: `tech`, `ai`, `big tech`, `ai releases`.
7. **Culture**: `culture`, `gaming`.
8. **Other topics**: a market with words, none of them above.
9. **Unlabelled**: a market whose event has no word, or none could be read.
   Counted and reported as a number only, never as a group.

The order puts the groups that the venue splits most finely first, and it was
fixed from the counts above, not from any outcome. A group of fewer than **100**
counted markets at the one-day horizon is folded into "Other topics" when
reported (rule 5).

**The window.** The first edition reads exactly the window of the weekly
calibration's first edition, from 25 October 2026 18:15:52 UTC to 20 December
2026 18:15:52 UTC, so that the groups can be added up and compared with that
table (4,044 markets counted). Any difference is stated, not smoothed. The
second edition, after three months, starts where the first ended.

**What is kept.** Bin counts per group and per horizon, the number of markets
listed, counted and unlabelled, and the window. No market, event or tag
identifier, no question text.

## Amendment 1: the later editions count themselves

**24 December 2026, before the second edition exists.** The second edition, and
each one after it, is counted by the workflow without anybody starting it, on the
2nd of a month, once 90 days have passed since the last edition ended; it starts
where the last ended and runs to the moment it is counted. Nothing in the groups,
the rules or the report changes. The series (`docs/preregistration-series.md`,
"Rounds") say each edition in turn.
