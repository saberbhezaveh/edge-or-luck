# Pre-registration: insiders' open-market trades, once (SEC Form 4)

**Written before any line of the code it describes, and before one insider's
record was put through the inspection.** 19 December 2026. This is a single
study, not a weekly source: the SEC publishes the data quarterly, and a
sample drawn from a pool this thin does not make a series.

## Why, and what was looked at first

A look at the data on 19 December 2026 (counts only, no name) found that of
33,437 reporting persons with an open-market purchase or sale in the twelve
newest quarters, 880 had 50 or more such fills and 137 had 10 or more closed
round trips (a purchase later sold, shares matched first in first out). The
inspection needs hundreds or thousands of trades to settle most results, so the
expectation written here, before the result, is that **most of these records
will be told apart from nothing**: "too little data" will be the most common
stage. That is the finding if it comes out that way, and it is not a failure of
the study.

## What is asked

Of the insiders whose open-market trades in the last three years make at least
ten closed round trips, how many pass the directory's inspection, how many do
not, and how many cannot be told either way. The same question as the directory,
asked once of a population, not a sample.

## The population and the rule, fixed now

* **Source.** The SEC's Insider Transactions Data Sets, the twelve newest
  quarterly files that exist on the day of the run, downloaded from sec.gov
  with a User-Agent that names a contact, no faster than one request a second.
* **Rows.** Table I (non-derivative) rows of filings of form **4** only (not
  amendments, so that nothing is counted twice) whose transaction code is `P`
  (open-market or private purchase) or `S` (sale), with a positive number of
  shares and a positive price per share. Grants, option exercises, tax
  withholding, gifts and every other code are not trades and are left out.
* **Who.** A reporting person is identified by the CIK of the **first**
  reporting person listed on a filing; a filing with several owners is counted
  for that first one only. This is declared: a joint filing is attributed once.
* **A record.** All of one person's rows, matched first in first out per issuer
  and per security title. On one date purchases are taken before sales. A sale
  with no purchase on the market to close (shares that came as a grant or an
  exercise) opens nothing and is never invented as a short; the number of
  people who sold more shares than they bought on the market is reported.
* **Who is in.** Every person with **at least 10 closed round trips**. Nobody is
  chosen among them.
* **Inspection.** The directory's own (`engine.browser.measure_rows`, US
  equities, both legs crossing, one version tried), with **a spread of one cent**
  a share, the median measured in `docs/cost-model.md`. The cost model refuses
  zero as below the legal tick, so this is the lowest it allows. It understates
  the cost of a thinly traded stock, and that is declared. Commission is zero.
* **Passed** means the sheet's verdict is "proven", as for the other sources. A
  record that left more than a tenth of what it opened still open is not
  graded, and is counted apart, as for Polymarket.
* **Nothing identifying is kept.** Names, addresses, titles, tickers and company
  names are read and dropped on arrival; the CIK is held in memory to group rows
  and is never written. The output is counts.

## What is reported

The size of the population and of the larger pools (10, 25, 50 and 100 closed
round trips); the counts by verdict and stage; how many were not graded for what
they left open; the median number of round trips; how many people sold more
shares than they bought on the market. Nothing about any person.

## What this does not say

That an insider's open-market trades are the whole of what the person did with
the stock: grants, options and sales under pre-arranged plans are not here and a
position hedged elsewhere looks like what it is not. That insiders' trades are
not informed. The test cannot say so for a record this short, and "too little
data" is the honest word for most of them.
