# Who sells claims in US betting and prediction markets, and can we score them?

Read 2026-10-14, for tasks `pba`, `pbb`, `pbc`. Every figure below is
the source's own; nothing here is measured by us.

## The short answer

**Yes, the same two species exist.** People who say "I am a winning bettor" and
people who sell picks. The difference from forex and equities is that **a layer
of verification already exists here** — several companies sync a bettor's
sportsbook account and publish the record — and that **our cost model would be
exact rather than assumed.**

## Six kinds of claimant

### 1. Pick sellers — handicappers, cappers

Sold through Discord servers and Whop storefronts, priced roughly $20–50 budget,
$50–150 mid, $150–300 premium, $300+ at the top. A survey of the field (whose
own recommendations carry affiliate links, so read it as an insider's map and
not as a review) describes claims of **guaranteed wins and win rates above 70%**
as "exaggerated or outright fake", and notes that a long-run win rate above
about 55–57% at −110 is rare.

**What they publish:** win rate, units won, screenshots. Sometimes a record with
deleted losers.
**Can we score it?** Only if they hand over a bet history. Their public claim is
usually not a record at all.

### 2. Tipster platforms that log the picks themselves

Tipstrr, Betting Gods, OLBG, Bet2Invest, BettorEdge, Smart Betting Club. Picks
are timestamped by the platform and results computed against market odds, so the
tipster cannot delete a loser. Betting Gods screens a tipster for 16 weeks
before listing and lets members download the bet spreadsheet. Bet2Invest prices
everything against Pinnacle and publishes **ROI, yield, CLV, win rate, drawdown,
sample size**. Subscriptions run about £10–£30 or $35–$60 a month; SBC is
$139.99 a year.

**Can we score it?** **Yes, and without the tipster's cooperation**, wherever
the platform publishes or exports the pick list. This is the sports-betting
equivalent of a public equity curve, except it is a real bet list.

### 3. Bet trackers that sync the sportsbook account

**Pikkit** is the important one: free, syncs bets directly from the user's
sportsbook accounts, and says a bettor "can't hide losing bets". Public profiles
show long-term ROI, win rate and total tracked bets, and it suggests looking for
200+. Juice Reel, Betstamp and BettorEdge do versions of the same. Action
Network, Covers and Betstamp are named by the field itself as the places to
check a handicapper's record.

**Can we score it?** Their records are exactly our input. **They are also the
nearest thing to a competitor in this market** — not on the statistics, which
none of them do, but on the sentence "this record is verified". Our `p0e`
finding needs amending for this arena: here the verification layer is taken, and
what is missing is the luck floor, the variant count and the clustering.

### 4. Polymarket — the one place the record is free and nobody has to agree

Polymarket's **Data API v2 is public with no API key and no login**:
`GET /v2/trades` for a wallet's trades, `GET /v2/positions`, `GET /v2/user-pnl`.
The leaderboard, positions and activity endpoints are what the third-party
scrapers and leaderboard sites (PolyCopy, Merlin, Kairos and the Apify actors)
are built on.

**Can we score it?** **Yes, for anyone, unasked, for nothing.** This is a
different product shape from everything else in the plan: we would not be
inspecting a record somebody submits, we would be inspecting records that are
already public. That is an opportunity and a hazard, and the hazard is in
`pba` — publishing a verdict on a named stranger is not the same business as
handing a verdict to the person who asked for one.

### 5. Kalshi — regulated, exact costs, private records

A CFTC-regulated exchange. The taker fee is published as a formula:
`roundup(0.07 x C x P x (1-P))` — about $1.75 per 100 contracts at 50c, about
$0.07 at the extremes, with 0.035 instead of 0.07 for S&P 500 and Nasdaq-100
markets, and a schedule that changed on 7 July 2026. No settlement, processing
or membership fee; $2 for a bank withdrawal.

**Can we score it?** Yes, from a file the trader exports, and **the cost model
is exact** — the fee is a published formula, not an estimate. But there is no
public per-trader record: the trader has to want the sheet.

### 6. The sportsbooks themselves

**DraftKings and FanDuel have no built-in CSV export.** A third-party Chrome
extension scrapes it, producing columns including bet and settle times, the
selection and market, American odds per bet and per leg, stake, payout, and the
result — with **one row per leg of a parlay**, where only `Primary = 1` rows
carry the stake.

**Can we score it?** Yes, but the file arrives by browser extension rather than
a download button, and the parlay shape is a real parsing problem: a four-leg
parlay is one bet in five rows.

## What transfers from the engine, and what does not

**The cost model becomes exact, and that is a large gain.** In futures, 78% of
the modelled cost of a round trip is an assumed one-tick spread that no
statement shows. In betting, the cost is the vig, and **it is announced before
the bet** — computable to the cent from the two sides' odds. The sheet's biggest
admission disappears in this market.

**Two of the ten lines do not transfer as written, and both need
pre-registering before any code:**

- **G3, the mirror.** Betting the exact opposite of every bet is not an
  independent test: the two sides sum to minus the vig by construction, so the
  mirror can never kill a finding the way it killed four in the research. The
  mirror has to be re-specified as a split that carries information — favourites
  against underdogs, overs against unders, home against away — or it is
  theatre.
- **C3, better than doing nothing.** A bettor who does nothing earns zero, so
  the economic bar collapses into C2 (does the result survive the vig). Either
  C3 becomes the risk-free rate on the bankroll, or it is honestly marked
  NOT_RUN for this market. Pretending it is a separate hurdle would be a gate
  that is not a gate.

**One thing the field already measures that we do not: closing line value.**
CLV is the betting world's own leading indicator of skill and Bet2Invest and
Pikkit both report it. A sheet that ignores it will be dismissed by the
sophisticated end of this market, and it is cheap to compute from data we would
already have. It belongs in the `pbb` pre-registration as a candidate check.

**Clustering has a natural analogue and it bites hard.** Same game, same team
over a season, same slate of games on one day: a bettor's bets are correlated in
exactly the way the two-way clustering was built for. A same-game parlay is the
extreme case -- several legs that are one bet.

## What this does not tell us

Nothing here was measured by us, and the survey of the pick-selling field was
written by somebody earning affiliate commission from the sellers it recommends.
No claim above about anyone's profitability is checked; what is checked is
**where a record can be obtained and in what shape**, which is the only question
`pba` and `pbb` need answered.

Sources: [Pikkit, following
bettors](https://pikkit.com/follow-bettors) · [XCLSV, choosing a handicapper in
2026](https://xclsvmedia.com/how-to-choose-a-sports-handicapper-in-2026-the-complete-evaluation-guide/)
(affiliate-funded) · [BettorEdge, tipster platforms
compared](https://www.bettoredge.com/post/tipster-platforms-comparison) ·
[Polymarket Data API
v2](https://docs.polymarket.com/api-reference/data-api/overview) · [Polymarket
wallet activity](https://docs.polymarket.com/trading/wallet-activity) · [Kalshi
automated trading and
fees](https://www.turbinefi.com/blog/why-kalshi-built-for-automated-trading-2026)
· [Exporting DraftKings bet
history](https://www.sportsbookscout.com/sports-betting-guides/download-export-bet-history-draftkings-sportsbook)
· [Apify Polymarket top-traders
actor](https://apify.com/mrlarryjohnson/polymarket-top-traders)
