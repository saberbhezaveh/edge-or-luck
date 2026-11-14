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
