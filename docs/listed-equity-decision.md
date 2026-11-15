# Shares outside the United States, and the table that stayed almost empty

Task `p8c`, 14 November 2026. Also overruled off "waiting for demand".

## What the plan said, and what was true

> Their structure is like America's; only the fee table and the exchange
> holidays differ.

Right about the structure. A share is a share: one unit of price on one share
is one unit of the quote currency, both legs cross a spread, the commission is
in the file. One model serves every such market
(`engine/markets/listed_equity.py`).

Wrong about how easy the table is. The market-specific part is the **statutory
charge** — the tax or duty the state takes on the transaction — and that is a
number that must come from the authority that sets it.

## The rule that kept the table small

**A market is priced only when its statutory rate has been read from the
authority that sets it, verbatim, with the quote and the URL in
`config.toml`.** Anything else is refused by name, and the refusal says which
markets have been read.

Today that is **the United Kingdom** and nothing else.

* **Stamp duty reserve tax, 0.5% on a purchase.** HMRC's Stamp Taxes on Shares
  Manual, STSM031010: "The principal charge to SDRT is at the rate of 0.5% of
  the amount or value of the consideration paid in money or money's worth."
  GOV.UK's own page: "When you buy shares, you usually pay a tax or duty of
  0.5% on the transaction."
* **Nothing on a sale** — because neither page gives a sale-side rate. The only
  thing GOV.UK says about selling is capital gains tax, which is not a
  transaction cost. The zero is the absence of a source, not a decision that
  selling is free, and the config comment says so.
* **Not included**: the 1.5% higher rate, which both pages attach to transfers
  into depositary receipt schemes and clearance services rather than to an
  ordinary exchange purchase; and any growth-market (AIM) exemption, which
  neither page states.

## Why the other markets are not here

**India was looked up and is not in.** The page that carries the rates returned
only its first half as text; the rest arrived as a summary written by a model
rather than as the page. A rate that reached us through a paraphrase is not a
sourced rate, and a cost model is the last place to be relaxed about that. What
is needed is the NSE page's own text, or the Income Tax Department's schedule,
for: the securities transaction tax on a delivery purchase and a delivery sale,
the non-delivery rate, the SEBI turnover fee, the exchange transaction charge
and the clearing-corporation stamp duty, each with the side that pays it.

**France did not load** (impots.gouv.fr returned a client error). A Légifrance
or DGFiP source is needed for the taxe sur les transactions financières.

**Japan, Canada, Australia and Brazil are not in either**, and for three of
them the expected answer is "no transaction tax at all". That is exactly the
answer that must not be guessed. Zero is the most flattering number on offer,
"that country probably has none" is not a source, and a market priced at
nothing because nobody looked it up would flatter every record on it
invisibly.

## What the sheet says

The rate, the side, and where it was read:

> The statutory charge for this market was read as 0.5% on a purchase and
> nothing on a sale, from the authority that sets it (gov.uk/…). Your broker's
> own commission is whatever your file says it was. If this market charges
> something else that your statement shows and this does not, the figure here
> is too low and the sheet is wrong in your favour.

The last sentence is the important one: it names the direction the sheet can be
wrong in, which for a cost is the only direction worth naming.

## The spread is in the units of the price

Not in cents. The US door asks for cents because a cent is what a US trader
observes; there is no minor unit that is true of pence, yen, rupees and reais
at once. The same unit the forex door asks for, for the same reason.

## What this does NOT do

* No exchange holiday calendar. The clustered error groups by the day in the
  file's own clock, and a holiday is a day with no trades in it rather than a
  day that has to be named.
* No currency conversion, and no claim about which currency a record is in.
  Every number on the sheet is a ratio.
* No withholding tax, no financial transaction tax on derivatives, no local
  levy that a broker shows and the authority does not publish. The sentence
  above tells the submitter to look, and says which way the error runs.

## Correction, 14 November 2026: two words on the sheet

Both found by reading the sheet the live page produced.

**The charge was misnamed.** After the sourced sentence naming stamp duty
reserve tax, its rate and the HMRC page it was read from, the shared
commission sentence added: "Exchange and regulatory fees were added on top of
it". A stamp duty is neither an exchange fee nor a regulatory one, and the
sheet had already said exactly what was added. The market now writes that line
itself and names the charge — `SDRT`, out of the same sourced table as the
rate — and says plainly that no exchange or regulatory fee of ours went on
top, because none was read for this market.

**The market line said `uk`.** The sheet prints the model's market beside the
word "Market", and this model returned the bare country. `uk` does not say
that listed shares were priced: the same label would fit a future or a spot
pair in the same country. It now returns the door the submitter chose,
`listed_equity.uk`.

## 15 November 2026: three markets added, and what they cost to add

The table went from one market to four: the United Kingdom, **France**, **Italy**
and **India**. Each rate was read off the page of the authority that sets it,
in that authority's own words, and the quote and the URL sit beside the number
in `config.toml`.

### The failure mode that excluded India the first time happened again

The first attempt at India was thrown out because its rates arrived as a
summary a model had written of the page rather than as the page. Adding France
reproduced that exactly: a fetch of the DGFiP's own English leaflet was
truncated, the rate section was not in the part that came back as text, and the
summary that stood in for it reported **0.3%**.

The authority says **0.4%**. BOFiP `BOI-TCA-FIN-10-30` of 28 May 2025, section
IV: "Le taux de la taxe est fixé à 0,4 %", applying "à compter du 1er avril
2025" under article 98 of the 2025 Finance Act. The summary was a third too
low, in the flattering direction, on the one number the whole model is for.

So the rule is not "be careful with summaries". It is: **a rate goes into this
table only after the page itself has been read**, and the summary of a page is
evidence of nothing, including when it is labelled verbatim.

### A same-day round trip is a different trade in this tax

Three of the four authorities say so themselves, which is why the model now
says it too rather than charging one rate per side per market:

* **France** taxes the *net buying position* at the end of the settlement day.
  `BOI-TCA-FIN-10-30` section III-B is titled "Calcul de la position nette
  acheteuse" and its own worked example ends "Sa PNA aurait en revanche été
  nulle" for a day whose buys and sells cancel.
* **Italy** taxes "il saldo netto di giornata per singolo strumento
  finanziario" — the day's net balance in that one instrument (Agenzia delle
  Entrate, updated 17 March 2026).
* **India** puts a sale settled "otherwise than by the actual delivery or
  transfer" in a row of its own: **0.025%** on the sale, against 0.1% each side
  when the share is delivered, and no purchase-side rate for the squared-off
  case at all (section 98, Securities Transaction Tax chapter).

So a market's table may carry `intraday_buy_rate` and `intraday_sell_rate`, and
a round trip whose two legs fall on one day of the **file's own clock** is
charged at those. **The UK table carries neither, and that is a statement, not
an omission**: no page we read says a share bought and sold the same day
escapes SDRT, so the purchase rate applies however briefly it was held. A test
holds that down, because a day boundary that grows a UK exemption by accident
is exactly the kind of silent discount this project exists to refuse.

**What is read and what is inferred.** All three taxes measure the *settlement*
day, which no fill export carries. A purchase and a sale of one instrument on
one market on one day settle together, so the net is nil wherever the net is
what is taxed — that is the inference, it is the only one, and the sheet
discloses which side of the boundary the record fell on, both ways round.

### What each of the three is wrong about, declared

A cost may be wrong in one direction only, so each market's table carries the
sentences that say where it is:

* **France** reaches only issuers registered in France "dont la capitalisation
  boursière excède un milliard d'euros au 1er décembre précédant l'année
  d'imposition", from a list the administration republishes yearly
  (`BOI-ANNX-000467`). This model does not read that list and charges every
  purchase: too much for a small company, never too little.
* **Italy** exempts issuers whose average November capitalisation was under
  €500m, and halves the rate "per i trasferimenti che avvengono a seguito di
  operazioni concluse in mercati regolamentati". We charge the halved rate
  because the product reads exchange records — **an assumption of ours, named
  on the sheet**, and the one place in these three where the figure can be too
  low: a trade done away from a market pays double.
* **India** here is the securities transaction tax **alone**. The stamp duty on
  the transfer, the SEBI turnover fee, the exchange's own transaction charges
  and the tax on those charges were not read from the authorities that set
  them, so none is included and the figure is known to be lower than what the
  broker charged — not merely possibly lower, as the standard sentence allows.

### India's window is three weeks wide, and that is the honest answer

The Income Tax Department's page states the rates and **carries no date for any
of them**; the brackets in its own text mark amended values without saying
when. So the only thing read from the authority is that these were the rates on
the day the page says it was last reviewed — 25 October 2026 — and that is
where the window starts. An Indian record from 2024 is refused by date rather
than priced on a rate nobody checked for its period. Widening it means reading
the amending Finance Act in the Gazette of India. Until someone does, India is
sourced and nearly unusable, and those are two different facts.

### Japan, Canada, Australia and Brazil are still out, and why that is hard

For three of them the expected answer is "no transaction tax at all" — and that
is the answer that may not be guessed, because zero is the most flattering
number on offer. The obstacle is structural rather than a matter of effort:
**an authority publishes the tax it levies and does not publish the taxes it
does not levy.** There is no page at a revenue service that says "there is no
transaction tax on shares here", so sourcing an absence is harder than sourcing
a rate, not easier. What would settle it is a repealing instrument naming the
tax it abolished, or an official schedule of transaction charges whose own
scope statement excludes one. Neither was found in the time this task had.
Until then those markets are refused by name, which costs a user a sheet and
costs nobody a wrong number.
