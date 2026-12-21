# Pre-registration: the directory

**Written before any line of the code it describes, and before one byte of
data was fetched for it.** Task `pdir`. 15 December 2026.

## Why this exists

`docs/preregistration-real-record.md` put twenty-five real public records
through the pipeline once, to find what the pipeline gets wrong. That was a
single look at a single moment. A directory is the same question asked again
on a schedule, so that what is published is a series with dates, and so that
nobody has to take our word for a number measured once.

## What is being asked

**Not** whether any trader is good. The question each run answers is:

> Of the public records of one venue that were readable end to end, how many
> did not pass the inspection even under the most generous assumptions, and
> how many did?

"Pass" is the sheet's own verdict, unchanged: every gate and every check
cleared. Where each record stopped -- too little data, below the luck floor,
cleared luck but below the bar -- is reported beside it, so that the count is
never mistaken for a single question about luck.

## The assumptions, stated because they decide the answer

Two things are supplied that no submitter is here to supply, exactly as in
`analysis/real_record/study.py`:

* **The spread is zero.** Nobody can be asked what they crossed. Zero is the
  assumption that makes a record look best, so a record that fails anyway
  fails under the kindest possible pricing. The reverse does not hold: a
  record that passes under zero spread has **not** been shown to pass under
  the spread it really paid. The directory therefore reports "did not pass
  even at zero spread" as the firm count and "passed at zero spread" as an
  upper bound, and says which is which.
* **One version was tried.** The most generous bar there is. Any other number
  would be a claim about somebody who cannot be asked.

## The selection rule, fixed now

* **Source.** One at the start: Hyperliquid, for the reason the earlier
  document gave -- fills and funding are both public and need no
  authentication. A second source is added only by a new document, never by an
  edit to this one.
* **Window.** Ten minutes of the public BTC trades stream, opening when the
  run starts and recorded to the second in UTC. A run that cannot open the
  stream is recorded as failed and **not retried by moving the window**.
* **Addresses.** The first 25 distinct addresses in order of appearance. No
  leaderboard: a leaderboard selects winners, which is a fine way to test the
  happy path and a bad way to find what breaks.
* **History.** 180 days of fills and funding for each.
* **Usability filter.** Fewer than 50 fills is not a record. It is about size
  and never about profit; the number dropped is reported.
* **Cadence.** Weekly, Sundays at 14:00 UTC. The schedule is a commitment
  made here; a missed run is recorded as missed.

## When a run is published and when it is not

* A run with fewer than 10 usable records is recorded as **too few** and
  nothing is posted about it.
* A run in which fewer than half of the usable records were read end to end
  is published as **a failure of the pipeline, not as a finding about
  traders**, in those words.

## The line that is not crossed

These are strangers' records. Reading public data to test software is
ordinary; writing down what our sheet thinks of an identified person is not.

* No address appears in any file, page or post. A check refuses to save a run
  that contains anything shaped like one.
* No verdict, rank, score or name is attached to any address, and there is no
  list of "best" or "worst". The directory holds counts across a whole sample
  and nothing finer. *(Replaced for records that pass by "The watch list"
  below, written on 16 December 2026: a pseudonym and a score may be attached
  to a record, never to an address, and the address behind it is never
  readable. The earlier wording is in the repository's history.)*
* Raw records are never committed. They exist in memory and in a temporary
  folder for the length of one run.

## What is posted, and where

*This section replaces the earlier wording of it, which said only that each
run produced one short text. It is written before the code that does what it
says, and the earlier wording is in the repository's history.*

**One story, four voices, one article.** Each published run is said on
Bluesky, Mastodon, Dev.to and Telegram, each in its own register and all with
the same numbers, and once more, in full, as an article on the site. The four
posts are for a reader who has never heard of the project; the article is for
one who wants to check it.

* **Every number is the run's own count.** A number in a text or a chart is
  equal to the number the run recorded, because both are built from the
  recorded entry by a fixed template. No model writes anything while the
  pipeline runs. A text or a chart whose numbers do not match its entry is
  not sent.
* **Charts.** Two are made from the entry: where the records stopped, and how
  the count that passed has moved from the first look to this run. Bars start
  at zero, a bar of zero is still drawn, and each chart says how many records
  it stands on and under which assumptions. Each carries a text description.
* **Data source.** No number is given without saying where the data came
  from: every post, every chart and the article name the source (for now
  Hyperliquid's public API) and say in a sentence what was taken from it. A
  text that does not name its source is not sent.
* **Voices.** Plain words, the number first, the caveat always: the zero
  spread, the small sample, and that passing is an upper bound. Nobody is
  named. No text gives advice or promises anything, and none uses the words of
  a sales pitch. The same finding is said with the same facts everywhere.
* **Links.** Every post links to the article. The article lists every post it
  is about. Posts also link to one another: where a platform lets a post be
  edited (Mastodon, Telegram, Dev.to) a line is added after all four exist,
  and on Bluesky, which cannot edit, a reply carries the links. The order is
  Telegram, Mastodon, Dev.to, Bluesky. The links are kept in
  `data/directory/posts.json`, which holds addresses of posts and nothing
  else.
* **When something fails.** A platform that failed is tried again in the next
  scheduled run, for the two most recent runs, at most three attempts in all,
  and never with different words. The run is recorded before anything is
  posted, and one platform failing does not stop another.
* **Off until it is on.** The default is a dry run that prints what would be
  sent. A text that fails a sanity check -- a count that does not add up, a
  number out of range, an address-shaped string, a chart too large for a
  platform -- is not sent, and the run is still recorded.
* **The article** is a static page with no script. It shows the method with
  the numbers, both charts, the ten lines, what the run does not say, and the
  exact words that were sent to each platform.

## More numbers, and a running total (written before the code that does it)

*This section is added after the first run was said, and before any run that
uses it. It changes nothing already recorded: the earlier runs simply do not
have these numbers, and are not given them afterwards, because the records
they came from were not kept.*

**Volume.** From the next run on, an entry also holds how much was read, as
four whole numbers across the records that were read end to end: the total
number of fills (`fills_total`), the total number of completed round trips
(`trades_total`), the median number of round trips per record
(`trades_median`), and the median span of a record in days
(`span_days_median`). Totals and medians only. No minimum, no maximum and no
spread is kept, because each of those would describe one record, and the
allow-list refuses any key that is not one of these four.

**Running total.** A post and the article may also say how many records have
been inspected since the first look in October 2026, in how many samples, and
how many passed. The samples are different draws and no address is kept, so a
wallet that appears in two of them is counted twice. That is said in the same
sentence as the total, every time. The total is the first look plus every
published run up to and including the one being said, so the sentence a run
was said with never changes when later runs arrive.

**Not in the short posts.** The volume and the running total go in the
Telegram message, the Dev.to article and the article page. Bluesky and
Mastodon keep their short form.

## The watch list (written before the code that does it)

*This section is added after the first run was said, and before any run that
uses it. It changes nothing already recorded.*

**Why.** A count says how many passed. It cannot say whether a record that
passed was lucky, because nothing was ever asked of it a second time. A record
that is looked at again, on data that did not exist when it passed, answers
that. So a record that passes stays under inspection, and the directory shows
how it has fared.

**Who joins.** A record that is read end to end and passes in a weekly run
(every gate and every check, at zero spread, one version) gets a pseudonym,
"Trader 1", "Trader 2" and so on in the order they join, and joins the watch
list. Passing in the run it was drawn in is a **discovery, not evidence**: it
was picked out of a sample, so it earns no score. A Trader that is found again
in a later sample is not added twice. At most 200 Traders are followed; if
there were more, the extra are not added and that is said, and nobody already
on the list is dropped to make room.

**What is kept, and how it is kept.** The address is sealed (encrypted) with a
key that exists only as a secret of the repository's workflow
(`DIRECTORY_KEY`) and in the owner's hands. The sealed address is **not** in
this repository at all: it lives in a **private repository** that only the
owner can read (the workflow reaches it with a token that is also a secret),
and this repository holds only the pseudonym, the run it came from, and the
results of its tests -- nothing from which the address can be read, sealed or
not. Everything the inspection says about a Trader, at its discovery and at
every test, is kept in the same private place, sealed in a file of its own, so
that the owner can read all of it and nobody else can (`scripts/open_watch.py`
opens it on the owner's own computer and writes it to a folder git ignores).
If the key is not set, or the private repository cannot be reached, nobody
joins and nobody is followed, and the run says so: a sealed address is never
put in the public repository instead. If the key is lost the list cannot be
tested further; it is not rebuilt from anything.

**The test.** Every weekly run fetches, for each Trader, the public fills and
funding **since the end of its last test** (since the discovery, for its
first) and nothing before. Each stretch of data is therefore used once, and
the tests of one Trader never overlap. The stretch starts at each coin's first
fill that began from a flat position, so that a position opened before the
stretch cannot be read as something it was not. The stretch is put through the
same inspection a run's records get, under the same assumptions. A test is
**taken** only when the new data is enough for the inspection to give an
answer: at least 50 fills, the inspection not stopping at "too little data" or
at "a line could not be read", and the venue answering without trouble. Until
then the Trader is **waiting**, the stretch keeps growing, and nothing counts
for or against it. A taken test is a **pass** if every gate and every check
clears, and a **fail** otherwise. A Trader that fails stays on the list, with
its record "passed k of n". Nobody is removed for failing.

**The score.** Out of 1000: 1000 times the lower end of the Wilson interval
(z = 1.96) for the share of its taken tests that it passed, rounded to a whole
number. A Trader with no taken test has no score. The lower end is used so
that a short record cannot outrank a long one: one pass in one test scores
about 200, five in five about 570, ten in ten about 720, and any failure pulls
the score down. The list is ordered by score, then by the number of tests,
then by the number of the Trader. The score says how sure we can be that a
Trader's passing was not luck. It is **not** a measure of profit and says
nothing about money: no return, no profit or loss and no size is shown, and
the list is not a list of "best" traders.

**What is shown.** A page for the list and a page for each Trader, on the
site: the pseudonym, the run it was found in, its score and "passed k of n",
and for each taken test the date it ended, the result, the number of round
trips and the number of days it covers. Nothing else, and no address and
nothing that picks the wallet out on the venue. A run's posts say how many
Traders joined from that run and link the list; no short post names one.

**What to expect, said now.** The more Traders are followed, the likelier it
is that one passes several tests by luck alone: a Trader that does well is
what the list is *supposed* to contain whether or not any skill is there, so
the list is never a recommendation and nobody should trade on it. A Trader
whose record cannot be read is not counted against it. Anyone who believes
a Trader is theirs and wants it gone may ask in the repository; it is then
removed from the list and from the current file, though its sealed text stays
in the repository's history.

## What would show this is wrong

* If the pipeline cannot read half of what it is given, week after week, the
  series says so in its own first line, and it is the pipeline that is on
  trial, not the traders.
* If a count moves because of the usability filter alone, the filter is
  reported alongside, so the reader can see how much of a change is selection.

## What this does not claim

Nothing here is a statement about any trader's net result. Nothing here says
a record is good because it cleared. The directory is a measurement of how
much of what is publicly visible can be told apart from luck, under stated
assumptions, and of how well the instrument reads it.

## Amendment (19 December 2026, before the first scheduled run)

The run time moves from 00:00 UTC to 14:00 UTC on the same weekday. The owner
lives in Houston and wants the three sources to go out on Sunday, Wednesday and
Friday by Houston's calendar, in the morning (14:00 UTC is 8 am in winter, 9 am
in summer). The sampling window opens when a run starts, so it now opens at
14:00 UTC, when more of the venue's traders are awake than at midnight; the
wallets taken can therefore differ from those a midnight run would take. Nothing
else about the method changes.

## Amendment, 21 December 2026: the watch list for the other two sources

*Written before any run uses it. It changes nothing already recorded, and
nothing about Hyperliquid's list.*

**What changes.** The two sources that read public wallets, **Polymarket**
(Wednesdays) and **Hyperliquid's builder-deployed markets, HIP-3** (Fridays),
each get a watch list built by the rules above, with these differences only.
The sources that hold no wallets, the weekly calibration and the monthly whole
of Hyperliquid, get none: the first reads markets, not people, and the second
keeps no address by design.

* **One list for each source**, with its own numbers: "Trader N" on
  Hyperliquid (as before), "Bettor N" on Polymarket, "HIP-3 Trader N" on HIP-3.
  Each has its own public file (`data/directory/traders-polymarket.json`,
  `data/directory/traders-hip3.json`), its own sealed file in the private
  repository, the same key, the same cap of 200, the same score out of 1000
  and the same rule that a failed test is kept and nobody is removed. A wallet
  on two lists is two Traders; the lists are never joined.
* **Who joins:** a wallet of that source's weekly run that is read end to end
  and passes, in a run that is released (a source that is still held follows
  and shows nobody). A held source has no page, not even an empty one.
* **The test on HIP-3** is exactly Hyperliquid's: a HIP-3 record is a wallet's
  Hyperliquid history, so a stretch is read and inspected the same way.
* **The test on Polymarket** is the stretch of the wallet's public trades since
  its last test, put through the Polymarket inspection of its own document
  (zero fee, one version, closed positions). To keep a stretch from opening
  mid-position, every trade of an outcome token before the first purchase of it
  in the stretch is dropped. A test is **taken** only with at least 50 trades,
  a stretch small enough to read, an inspection that gives an answer, and no
  more than a tenth of what was opened still open (that is *not graded*, as in
  the weekly run); otherwise the Bettor waits and nothing counts.
* **What is shown** is the same and no more: pseudonym, run found in, score,
  "passed k of n", and for each taken test its date, result, round trips and
  days. No address, no size, no profit, no market or outcome.
* **What the posts say** is the same sentence as Sunday's, about the list of
  the source the run belongs to, with the link to that list.

**What to expect.** Polymarket is the likeliest to see wallets that keep
passing for reasons that are not skill (a wallet that buys near-certain
outcomes passes often): the list is never a recommendation, and the
benchmark's chance ceiling for Polymarket stays next to it wherever it is shown.

## Amendment, 21 December 2026: what a Trader's page shows

*Written before any test that uses it. It changes what is shown, never what is
tested, scored or kept private.*

The owner asked that a Trader's page say how the wallet trades, short of the
address. The risk is real and is why the rule below exists: a page that said
the size, the market, the exact time and the profit of each trade would be a
pattern anyone could search for in the venue's public data, and the wallet
would be found; the page would then publish the address by another route. So a
page shows **coarse aggregates only**:

* For the stretch the Trader was found in (marked *found, not scored*) and for
  each taken test: the number of round trips, the **win rate** (the share whose
  price moved the way the wallet traded), the **sum of the trades' percentage
  moves** and the **median hold time**, and a **band** for the typical size of a
  trade (under $100, $100 to $1,000, $1,000 to $10,000, $10,000 to $100,000,
  over $100,000).
* Over the taken tests together: the round trips, the share of wins and the sum
  of the moves, and a small running curve of that sum at the end of each test.
* Said once, from the latest stretch: what it trades (BTC and ETH only, mostly
  BTC and ETH, mostly other coins, builder-deployed markets, prediction markets
  or mixed), and a **band** for how many different markets (1 to 2, 3 to 10, 11
  to 30, more than 30).
* Every percentage is of the price move of a round trip in the direction traded,
  **before any cost**, the kindest reading: it is not an account's return, no
  dollar figure is shown, and it is not advice. The page says so.

**Never shown:** an address; a dollar amount; the size or time of one trade; the
name of a market or an outcome; a list of trades; the venue's own identifiers.
A profile with any other key, or a value that is not a number or one of the
fixed phrases above, is refused (`analysis/directory/profile.py`,
`traders.check`), as an address is.

A Trader found before this amendment has no profile for its first stretch and
the page says "not recorded"; its tests from the next week on have one.

The same caution holds as before: more Traders followed means more that pass by
luck, so the list is never a recommendation, and a Trader that did well is what
the list is supposed to contain whether or not there is skill.

**Addendum, same day.** A Trader found before this amendment is given the
profile of the stretch it was found in by reading the same public history again
(the 180 days before its discovery), with the key, inside the workflow, by hand
(`watch-refill`) or at the start of any run that follows a list. The address is
opened only in memory and never printed. If the second reading no longer passes,
the profile is still the profile of what was read, and the run says how many.

## Amendment, 21 December 2026: the watch list's own post

*Written before the first run that says it (Wednesday 23 December 2026). It
changes nothing about what is tested, scored or kept private.*

The list is the most interesting thing the directory makes, and a line about it
inside a run's post is easy to miss. So every run of a source that has a list
(Hyperliquid on Sundays, Polymarket on Wednesdays, HIP-3 on Fridays) says its
usual post, unchanged, and **immediately under it** a second post about the
list. Runs opened before 22 December 2026 are left as they were.

* **Where:** a reply in the same thread on Bluesky and Mastodon, and a reply to
  the same message on Telegram. On Dev.to it is **one evergreen article per
  list, edited in place** every week with the new counts, not a new article each
  time; the first run makes it.
* **What it says:** what the list is and why (passing once can be luck), how
  the score works (out of 1000, the lower end of a 95% range, with the examples
  of about 200, 570 and 720), how many are followed and how many tests have been
  taken, what a page shows and never shows, the caution that the more are
  followed the likelier one passes by luck alone, and the links to the list and
  to this document. It never names a Trader and never gives an address, a
  dollar figure or a single trade.
* **The picture:** one, with alternative text. Until three Traders have a score
  it is a diagram of how the list works with the score of a record that never
  fails and today's counts; from three it is the ranking of the scores by rank
  only. Each carries the caution above in its footer. It is drawn once per run
  and never redrawn.
* **When:** after the run's own post is said and the site is up, from the same
  workflow. It is said only if the run's own post exists on that platform, and
  never twice. A dry run unless `DIRECTORY_POST` is `live`.
* **The words** are a fixed template filled with counts. Nothing writes text at
  run time.

**Addendum, same day, at the owner's request.** The first run that says it is
the Hyperliquid run of 21 December 2026 (the one that gave the list its first
Trader), not 23 December; runs before that are left as they were. That one is
said by hand, once, by the workflow `post-watch`.

**Addendum, 21 December 2026.** In the picture of the watch list's own post, one
line of the steps ran under the plot. From now on the steps are laid out by
measuring them: wrapped and sized, widest and largest first, each placed under
the one before it, and the first layout that stays left of the plot is kept. A
longer noun or sentence makes the text smaller; it never makes an error and
never puts a line under the plot. Pictures already posted are left as they were.

**Addendum, 21 December 2026.** The list page and every Trader page now say, in
a section "What this page does not show, and why", what is never shown (the
address, money amounts, exact times, market names, single trades) and the reason
for each. It changes no number and no rule; it states the whitelist that
`profile.check` already enforces.
