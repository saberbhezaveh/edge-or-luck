# Publishing the free door, and the two gates that were holding it hostage

2 November 2026. Three decisions handed back to Claude Opus 5.5 to make.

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
so it runs on the Mac and not in either of Claude Opus 5.5's machines.

---

## 5. The built bundle was driven in a real browser before anybody was asked to host it

2 November 2026. Not the bundle a test builds — **the eight files that would be
published**, copied off the Mac and served by a plain HTTP server, opened in
Chromium with every request counted.

| | |
|---|---|
| requests to load the page | **7**, all of them local: the page, five Pyodide files, `app.zip` |
| status line after load | `ready — pick a CSV` |
| **requests while measuring a record** | **0** |
| status line after measuring | `done. Your file was never sent anywhere.` |

The record was a 24-trade futures CSV handed to the page's own file input,
mapped through the page's own confirmation step and measured by its own button.
The sheet came back in its iframe with its ten lines and the standing
disclosure paragraph on it — read out of the iframe, because letting a browser
load the sheet is not the same as reading the string.

**So the privacy promise holds on the artifact itself**, which is what `p5c`
proved about a bundle and this proves about the bytes that go up.

**Run again on 5 November, after `p8a`, with a record of stocks** — the kind
the page could not read until that task:

| | |
|---|---|
| choosing "US stocks" | hides the commission box and the basis-points box, shows the cents box and the stock hint |
| requests to load | **7**, all local |
| **requests while measuring** | **0** |
| the sheet | ten lines, the standing disclosure, the model's own "both legs crossing the spread" sentence, and **nothing unpriced** |

One cent a share, entered in the stock field, priced all 24 trades. The same
page with the field left empty comes back with its cost lines unmeasured
instead, which is the behaviour `p3e` settled and a test pins.

## 6. What a host has to do, and the one decision inside it

The requirements are small and worth stating so the choice is made on them
rather than on a landing page:

* serve `.wasm` as `application/wasm` and a 9.6 MB file without complaining;
* serve plain static files — no build step, no server-side anything, no
  redirects needed;
* nothing else. Pyodide here needs no `SharedArrayBuffer`, so the
  cross-origin-isolation headers are not required. A plain file server was
  enough for the run above.

Cloudflare Pages, Netlify and GitHub Pages all do this; **the free tiers change
and I have not verified today's terms, so that part is Saber's to check.**

**The decision hiding inside the choice:** GitHub Pages publishes from a
repository, and pointing it at *this* repository would make the whole project
public — every pre-registration, every result, the research that failed and the
corrections. That may be something to do deliberately one day. It is not
something to do by accident while looking for a URL. **If GitHub Pages, then a
separate repository containing `web/dist` and nothing else.**

---

## 7. The first real deployment, and the one header that stopped it

5 November 2026. The bundle went up on Cloudflare's direct upload and the page
**never started**. Not slowly — never. It served, it drew, it listed its
markets, and the status line said `loading the engine…` for ever.

One line in the console:

> `TypeError: Failed to execute 'compile' on 'WebAssembly': Incorrect response
> MIME type. Expected 'application/wasm'.`

Measured rather than guessed, by asking the host what it was sending:

| file | served as |
|---|---|
| `index.html` | `text/html` |
| `app.zip` | `application/zip` |
| `pyodide/python_stdlib.zip` | `application/zip` |
| **`pyodide/pyodide.asm.wasm`** | **`application/octet-stream`** |

Everything was right except the one file a browser is strict about. **Section 6
listed `application/wasm` first among the things a host has to do, and it is
the thing that broke** — which is the argument for writing requirements down
before choosing, and no argument at all for trusting that a host meets them.

**The fix belongs in the bundle, not in a note to whoever uploads it.**
`web/build.py` now writes a `_headers` file into `web/dist`, generated from the
`.wasm` files actually in the output rather than from a list — a list would go
stale the first time the runtime adds a file, and the failure it causes is a
blank page with one line in a console nobody opens. Cloudflare reads `_headers`
from the root of the assets directory; a host that ignores it is not harmed by
its presence.

What this cost: one upload and one console read. What it would have cost after
the link had been sent to anybody: every one of them seeing a page that loads
and then does nothing at all, and no reason to tell us.

## 8. `_headers` was not enough, so the page stopped asking

The bundle was re-uploaded with `_headers` and the runtime was **still** served
as `application/octet-stream`. Cloudflare's own documentation says a custom
header "overrides what Cloudflare ordinarily sends" but says nothing about
`Content-Type`, which it sets from the extension at upload time — and on this
path it did not recognise `.wasm`.

That could have been answered by trying another host. It was answered in the
page instead, because **a page must not depend on a host's MIME table**:

```js
WebAssembly.instantiateStreaming = async (source, ...rest) => {
  const answer = await source;
  try { return await streaming(answer, ...rest); }
  catch (refused) {
    const bytes = await (await fetch(answer.url)).arrayBuffer();
    return WebAssembly.instantiate(bytes, ...rest);
  }
};
```

Streaming is still tried first, so a host that types the file correctly pays
nothing. A host that does not costs one extra download of 9.6 MB — **a page
that starts twice as slowly is a page that starts.** It is in both doors,
because somebody who lands on door one first would have met the same blank
page.

**Measured, not argued:** the bundle was served by a server told to call the
runtime `application/octet-stream` — the condition that actually happened —
and the page came up, read a record of stocks and produced its sheet, with the
runtime fetched twice and **zero requests while measuring**. A browser test now
holds that: `tests/test_browser_port.py::test_the_page_starts_even_where_the_host_mistypes_the_runtime`,
against a fixture whose whole job is to be the host that does not listen.

`_headers` stays. It is right where it is honoured and harmless where it is
not. It is simply no longer load-bearing.

## 9. It is up, and it works

**<https://flat-sky-673e.qebraq-general.workers.dev>** — 5 November 2026. No
name, no domain, exactly as section 1 decided.

Driven on the live site, not on a copy of it:

| | |
|---|---|
| the engine | **ready** — `ready — pick a CSV` |
| the runtime | fetched **twice**: streaming refused by the type, bytes re-fetched, compiled |
| a record of 24 stock trades at one cent | a sheet, 15,824 characters |
| **requests while measuring it** | **0** |
| the sheet | NOT PASSED, every trade priced, the standing disclosure, the model's "both legs crossing the spread" |

**The host still serves the runtime as `application/octet-stream`.** Nothing
was fixed at the host; the page stopped caring.

## 10. What is still not true, and is now a task

`G2` reads: *a stranger, with no help, gets a sheet.* Publishing was the half
that was missing from the plan; **the other half is a person, and it has
not happened.** Everything measured above was measured by the people who built
it, which is the one group the gate is not about.

So that half is `p5g` rather than an assumption: the link goes to one person
who had no hand in this, nobody helps them, and either a sheet comes out or we
learn where it stops. Until then `G2` stays shut, and the fact that every task
before it is finished is not the same thing as its criterion being met.

## 14 December 2026: the source has an address too

`https://github.com/saberbhezaveh/edge-or-luck` — public, no licence (all
rights reserved: published to be read and checked, not reused).

**Why publish at all.** The engine already shipped to every visitor's browser
inside `app.zip`, so publishing exposes almost nothing new. What it adds is the
one thing that cannot be obtained any other way: **a third party holding the
dates**. This project's whole claim is that it bound itself in advance -- five
pre-registrations committed before the code that produced each result -- and
until today that claim rested on our own say-so. A commit date can be forged
locally; "it has been public since this date" cannot be forged backwards, and
that clock starts at the first push, not at the first commit. Every month of
delay was a month of evidence not accumulating.

**What was checked before pushing, in this order.** (1) `.env` never appears in
any of the 238 commits and no key-shaped value appears in the history -- only
variable names and `.env.example`. (2) No raw record belonging to anyone else,
no third-party paper, no issued sheet: `.gitignore` had excluded all of them
from the start, and what is committed is manifests of hashes and counts with
**no verdict attached to any address**. (3) The live trading database is not
tracked, so publishing the repository does not publish the record.

**The one thing that had to change, and what it cost.** All 238 commits carried
a private email address. It was replaced with a GitHub no-reply address
before the first push, because after a push it cannot be taken back. The
rewrite was rehearsed twice on a copy of the real history first, which is how
two traps were caught: `git filter-branch` leaves the original refs under
`refs/original/`, and a clone keeps the pre-rewrite history alive through
`origin` -- with either still in place, the push would have published the old
address anyway. The guarantee the rewrite carries is that the tree hash of the
final commit is identical before and after
(`39f67181d24c87397e39c85a1d78d988900a105a`), so not one byte of content moved.
The cost: every commit hash changed, and `docs/` cites thirteen of them, which
will not resolve in the published repository. The README says so rather than
leaving a reader to discover it.

**From now on** the working repository and the published one are the same
history, and its commit email is the no-reply address, so no rewrite is ever
needed again: commit, then `git push`.
