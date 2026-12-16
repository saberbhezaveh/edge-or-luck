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
* **Cadence.** Weekly, Sundays at 00:00 UTC. The schedule is a commitment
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
  and nothing finer.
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
