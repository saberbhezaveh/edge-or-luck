# Publishing the free door, and the two gates that were holding it hostage

2 November 2026. Three decisions handed back to the AI to make.

## 1. The free door goes up. No name, no domain, not yet.

`web/dist` is the whole free product as static files — about 6.1 MB on the
wire, no server, no wheels, and (task `p5c`, pinned by two tests) **zero
network requests once the page has loaded**. Publishing it costs nothing and
risks almost nothing: it takes no money, keeps no record, and sends nothing
anywhere.

**A name and a domain are a different decision and they wait.**
`docs/brand-two-sites.md` already decided two sites and one engine; choosing a
name now would commit that structure before a single customer exists. A free
subdomain on a static host gives Saber a link to send, which is the only thing
missing, and costs nothing to abandon.

**Only the finance door.** The betting door waits for `pbz`, whose own entry
says the ten-line output reads badly on that market, and `pbc` came back
UNDERPOWERED there. Publishing a page we already know reads badly would be
publishing because the plan said to.

One thing that is not a software question and is not ours to answer: a free
page that takes no money and has no customers is not a business. **If money is
ever taken (`p6c2`), the question of whether it may be has to be put to
somebody qualified before it is, not after.** Nothing here is advice and nobody
here is a lawyer.

## 2. Two gates were measuring something outside the product

`G2` says: *a stranger, with no help, gets a sheet.* `G3` says: *a signed sheet
for a real record, with a working verification link.*

Neither of those claims has anything to do with `p2b` (a real futures broker
statement) or `p6c2` (Stripe). They were held shut by those two only because
the gates sit after the phases those tasks live in — an accident of ordering.
And both tasks are blocked by something outside this project: nobody here can
open a futures account, and Stripe wants an identity that goes with one.

**A gate is a claim about the product. A gate that cannot open until something
unrelated to the product changes is measuring that other thing.** So:

* `G2` opens on everything before it **except `p2b`**, and says so.
* `G3` opens on everything before it **except `p2b` and `p6c2`**, and says so.
* **Both tasks stay open, with their reasons**, exactly as `p8d` (options) and
  `p8e` (CRSP licence) stay open. Nothing is marked done that is not done.

What is lost by this, said plainly rather than left out: **the futures cost
model is still unvalidated against a real statement.** That is why `p2e`'s
standing line is on every futures sheet and why `p2b`'s own entry already
specified the fallback — the sheet says the cost model comes from a published
schedule and has not been checked against a broker's own numbers. Letting the
gate open does not make that line go away; the line is the reason the gate may
open without it.

## 3. The first signed sheet is not ours to hand to ourselves

`G3` exists to show that **a stranger** can be served. Issuing the first signed
sheet against Saber's own record would open the gate in the letter and fail it
in the spirit, which is the move this project refuses whenever a submitter
tries it.

So: the text to ask a real trader is written (`docs/first-record-ask.md`) and
sending it is Saber's to do. The issue token is minted by hand, so no payment
path is needed. **If nobody says yes, `G3` stays shut** and that is an honest
answer about the product's reach rather than a failure of the code.

Separately and clearly labelled: running Saber's own record through `/issue`
end to end is worth doing as a **dry run** of the signing path with real money
in it. It is not `G3`, it would not be reported as `G3`, and the sheet would
say whose record it is.

## 4. What this makes the next task

A task the plan did not have: **publish the free door.** Build, check in a
real browser that a loaded page issues no request, put the static files
somewhere, and then `G2` can be tested for the first time by somebody who was
not here while it was built.

    cd ~/trading-ai && .venv/bin/python web/build.py

That needs the network, because it fetches the pinned Pyodide core from npm —
so it runs on the Mac and not in either of the AI's machines.
