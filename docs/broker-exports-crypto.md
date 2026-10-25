# Crypto exports: what was verified, and what was not

Task `p7c`, 25 October 2026. The companion to
`docs/broker-exports-futures.md`, and shorter than it, because less could be
established.

## What a crypto record has to carry, and where it lives

| | where it is | confirmed? |
|---|---|---|
| the trades | the venue's trade or closed-position export | partly |
| the **fee** | a column on each fill or each closed position | yes, in description |
| the **funding** | a SEPARATE transaction ledger, never the trade export | yes |
| the spread | nowhere. No export carries it | yes |

The second row of that table is the thing people miss. Funding is not on the
trade. On Binance it is a record in the transaction history with the income
type `FUNDING_FEE`; on Bybit it comes out of the funding account history, a
separate download. So a submitter who exports their trades and stops has a
file with the cost that stops when you trade and not the cost that grows while
you hold.

That is why the page's hint says where to look, and why the model refuses
rather than estimating: `docs/cost-model-crypto.md` has the reasons.

## What could NOT be confirmed: the headers

For futures, four contracts' tick values and exchange fees were each checked
against two independent sources before anything went in a table. Nothing like
that was achievable here in the time this task had.

What was found:

* **Binance** — a third-party export guide describes three downloads: Trade
  History (one row per fill, with "time, symbol, side, price, quantity, fee,
  fee asset and realized P&L"), Order History, and Transaction History (the
  money ledger, "funding fees, commissions, realized P&L, transfers and
  rebates"). The guide states in so many words that it describes the columns
  in plain language and does not give the exact header strings.
* **Bybit** — a tax tool's documentation names the exports (Spot Trade
  History, Derivatives Closed P&L, Funding Account History) and gives exactly
  one verbatim header line, for a format it says is **old and no longer
  supported**:
  `Contracts,Closing Direction,Qty,Entry Price,Exit Price,Closed P&L,Exit Type,Trade Time(UTC+0)`
* **OKX, Deribit, Kraken** — their fee and funding mechanics were read (see
  `docs/cost-model-crypto.md`); their export headers were not found.

**So no venue's current header set is committed to this repository**, and none
is claimed. `engine/mapping.py` was given only words that cannot mean anything
else:

* `funding`, `funding fee`, `funding paid`, `funding cost`, `funding payment`,
  `total funding` -- nothing else in a trading export is called funding;
* `closing direction` and `close direction` for the side -- a closed-position
  export of a perpetual names the leg that closed it, and nothing else is
  called that. (The spelling comes from the old Bybit line above, which is
  why it is a *lookup entry* and not a *fee table*: a wrong guess here costs
  one click in a step the submitter was already going to confirm.)

And deliberately NOT given:

* **`fee` and `fees` for the commission.** In crypto that is the whole charge
  and mapping it would be right. On a futures export "Fees" is as likely to be
  the exchange's, which that model adds separately, and charging it twice is
  worse than asking. The lookup does not know which market a file came from,
  so the crypto submitter points at their fee column by hand.

The mapping step is what makes this safe: every column in the file is shown,
our guess is shown beside it with the first row's value, and nothing is read
until the submitter confirms. A lookup that is merely helpful can afford to be
incomplete.

## What this task did not establish

**No real crypto export has been seen.** The flow is tested against a file
*shaped* like a closed-position export, which is not the same thing, and
`tests/test_crypto_upload.py` says so where somebody reading it will see it.
Getting one real export in front of this is what would close `G3` -- the first
stamped sheet for a record somebody actually traded -- and it is the reason
crypto was built before the B2B phase at all.

**A perpetual submitted as a FILL export cannot be priced for funding.**
Pairing (`engine/pairing.py`) turns fills into closed positions, and there is
no funding ledger joined to the result, so funding is absent and the sheet
comes back with its cost lines unmeasured. Joining a ledger to positions our
own pairing rule invented is a decision about somebody's money that we would
be making for them, and it is not made here.
