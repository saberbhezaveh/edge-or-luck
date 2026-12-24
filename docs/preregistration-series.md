# Pre-registration: the mini-series "At the two ends of the scale"

**Written before the counts it uses were read.** Task `ser1`. 24 December 2026.

This is the first of a kind of post: a question, then its answer, from a study
that is already pre-registered, told in a few short posts instead of one long
one. It adds no analysis the topic study did not already fix; it reads two bins
of the same table.

## Who decides, and what that means

The owner has decided, on 24 December 2026, that **nobody is asked before a
post of a series goes out**. So the conditions that a person would have checked
are written here and enforced by the code: every word is a fixed template filled
with counts (nothing is written by a model when a post goes out); the rules of
neutrality are those of `docs/preregistration-calibration-topics.md`; and a post
that cannot be said as this document says is **held**, meaning not posted, and
the run says why. Holding costs nothing and needs nobody.

## The series, fixed now

The data are the counts of `docs/preregistration-calibration-topics.md`: the
Polymarket markets the weekly calibration counts, in the window of its first
edition, given to the topic groups of its Amendment 1, at the **one-day**
horizon.

1. **Question, Monday.** *"When a Polymarket market was at least 90% sure a day
   before it closed, how often did it still get it wrong?"* A poll with the
   choices **Under 2%, 2% to 5%, 5% to 10%, Over 10%**, open 72 hours. The
   choices are the same for both questions and were fixed before any result.
2. **Answer, Thursday.** Of the markets priced **90% or more** (the top bin,
   [0.9, 1]) a day before they closed: how many resolved the other way, as a
   share and as "1 in N", beside what the prices implied (one minus their
   average price), with the Wilson 95% range, pooled and for each topic.
3. **Question, the next Monday.** *"When a Polymarket market gave something 10%
   or less a day before it closed, how often did it happen anyway?"* The same
   poll.
4. **Answer, the next Thursday.** Of the markets priced **under 10%** (the
   bottom bin, [0, 0.1)): how many resolved Yes, as a share and as "1 in N",
   beside the average price, with the Wilson 95% range, pooled and per topic.

A post is called **more often than the prices said** only if the whole 95%
range is above what the prices implied, **less often** only if it is wholly
below, and **about as often as the prices said** otherwise. No other judgement
is made, about the pooled result or about any topic.

## The conditions, enforced by the code

* A topic is shown at an end only with at least **100** markets in that bin.
  The pooled row (all topics) is shown whenever it has at least 100; if it does
  not, that end is not said and its posts are held. (Amendment 1 changed the
  rule that at least **3** topics must qualify.)
* The topics add up to the total, or nothing is said.
* No post goes out without its picture.
* Every text says where the data come from ("Polymarket"), carries no address
  and fits the platform's limit.
* An answer goes out on its day, or up to **3** days later; a question on its
  day, or on any day before its answer; never after. A late answer is
  standalone: it repeats its question.
* Platforms: Telegram (a picture, then a poll under it), Mastodon (the poll
  alone, because a post cannot carry both), Bluesky (a picture and an
  invitation to reply with a guess), Dev.to (the answers only, as an article).
* What has been said is never said twice.

## The rules for sensitive topics

Those of the topic study apply unchanged: groups, never subjects; no market is
shown or quoted; the politics group is reported in the same words as every other
group; no claim about who is right; no endorsement, advice or forecast; small
groups are not reported. The series says "the venue's own labels" in each post.

## When it starts

The series starts on the first Monday on which the counts by topic exist and the
conditions above hold for at least one end. The date is recorded once and never
moves.

## What is published whichever way it goes

If a topic stands out at an end, that is said in the words above, with the range
and the number of markets, and with a line in the page that topics are compared
several at a time so one standing out can be luck. If none does, the answer says
what the pooled rate was and that the prices were about right. A dull answer is
published.

## What this does not say

That a price is wrong, that a gap could have been traded (fees, spreads and the
market's own movement are not in it), or anything about a person, a party or an
outlet. Not advice.

## Amendment 1, 24 December 2026: the number of topics required

**What was seen, and when.** The counts by topic finished on 24 December 2026.
Before the first post, the counts of the top and bottom bins were read once to
check that the series could run, and **their outcomes were visible at that
moment**: this is declared here because it is the reason the rule below was
changed after the counts existed. At the one-day horizon the top bin holds 349
markets, of which only one topic (crypto) reaches 100, and the bottom bin holds
824, of which two topics (crypto, politics and elections) do. Under the rule
written above, that no topic count reached three, both ends would have been
held.

**The change.** At least three topics are no longer required: the pooled row
stands alone when it has 100 markets, and each topic that has 100 in that bin is
shown beside it. The change is the same whatever the outcomes were: it does not
mention a direction, a topic or a result, and the rule that a topic needs 100
markets to be shown is unchanged. A post says "Topics with fewer than 100
markets here are not shown", and the page says that some topics are missing from
each table.

**What did not change.** The question, the two ends, the wording of every verdict
(`more often`, `less often`, `about as often`), the poll choices, the rules for
sensitive topics, and the rule that a dull answer is published.

## The queue: one series after another, for good

The owner wants the series to continue without end, one starting when the
previous is over. So they are kept in a queue (`analysis/directory/seriesqueue.py`),
in this order, and **the next starts on the first Monday after the previous one's
last day and its days of grace**. A series whose posts the plan cannot say yet
(its counts are not there) does not hold up those after it. The first series
above is first; the one below is second.

More series are added to the end of the queue as they are pre-registered and
built, each with its own section in this document, written before its data are
read. When the queue is empty the Monday and Thursday slots are empty; nothing
is made up to fill them.

## Series 2: "How much did the prices know?"

**Written before the Brier scores of the topic study were read.** 24 December
2026. The data are the counts of `docs/preregistration-calibration-topics.md`,
nothing else.

**The measure, fixed now.** *How much the prices knew* is 1 minus the Brier score
over 0.25, in percent: **0%** is a price that always said 50%, **100%** a perfect
price. It is a description with its number of markets. It is **not a ranking and
not a verdict**: topics differ in difficulty and in the mix of markets (many
crypto markets are short-term and near 50%), every post says so, and the rows
are always in the fixed order of the topic plan, never sorted by value. No range
is given, because per-market scores are not kept; a row shows its *n*.

1. **Question, Monday.** *"How much did Polymarket's prices know a day before
   markets closed, over all topics?"* Poll: **Under 25%, 25% to 50%, 50% to 75%,
   Over 75%**, open 72 hours.
2. **Answer, Thursday.** The pooled value, and each topic with at least **100**
   markets at the one-day horizon, in the fixed order, as a chart of bars.
3. **Question, the next Monday.** *"Did Polymarket's prices know more a day
   before markets closed than a week before?"* Poll: **A lot more, A little more,
   About the same, Less**.
4. **Answer, the next Thursday.** The pooled value a week before and a day
   before, and the same for each topic with at least 100 markets at both
   horizons, as a chart of paired dots. The words for the pooled change, in
   points: **A lot more** is 10 points or more, **A little more** is 2 to under
   10, **About the same** is within 2 points either way, **Less** is under -2.

The conditions, the platforms, the days, the grace and the rules for sensitive
topics are those of the first series. It is held if the pooled row has fewer than
100 markets.

## Rounds: the series go on for good

**Written before the second edition of the counts exists.** 24 December 2026.

When every series in the queue has run, the queue starts again from the top with
the **next edition** of the counts by topic: a *round*. The first round reads the
first edition (25 October to 20 December 2026), the second the three months that
follow it, and so on. A later edition is counted by itself, on the 2nd of a month,
once **90 days** have passed since the last one ended; until then nothing starts,
and nothing already said is said again. Everything a round makes carries its
number in its names (`series-nineties-r2-...`, a page `...-r2.html`), so an
earlier round is never overwritten.

Nothing else changes: the questions, the choices, the thresholds, the groups, the
words for sensitive topics and the rule that a post the plan cannot say is held are
those written above, and they apply to every round without being read again. A
round whose pooled row has fewer than 100 markets is held, like any other.
