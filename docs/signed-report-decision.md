# The signed report: what had to change, and what it costs

Written 24 October 2026, as task `p6a` was built.

## The sentence in the plan that turned out to be wrong

`p6a` was written as: **the results (a few dozen numbers) travel, not the trade
file** -- the
results go, not the trades. It is the design anybody would want. It cannot be
built.

A signature over numbers the submitter computed is a signature the submitter
can make say anything. The free page measures the record in the reader's own
tab, which is the whole point of it; but a seller who can edit those numbers
before we sign them can hand a buyer a stamped sheet that says PASSED about a
record that does not. The stamp would then mean "somebody typed this", which is
what the product exists not to be.

The plan had already decided this elsewhere and nobody noticed the two
entries disagreed. `p6c`'s criterion is that **a tampered browser must not get a
stamped sheet.** That is only true
if the server measures the record itself.

So: **on the signed path the record is sent.** `p6a`'s description has been
amended rather than quietly ignored.

## What that costs, exactly

| | free report | signed report |
|---|---|---|
| where it is measured | the reader's own tab | our server |
| what leaves the computer | nothing | the record: the mapped rows, and nothing else from the file |
| what we keep | nothing | the sheet, under its number |
| what we do not keep | — | the record |
| what it can carry | no signature | a signature anybody can check |

`engine.browser.PRIVACY` is the free path's promise and is unchanged and still
true — it is scoped to the page it is printed on. `server/promise.py` holds the
other one, `WHEN_SIGNED`, in one place, and
`tests/test_sheet_language.py` reviews it beside every other sentence.

## Why Ed25519 and not a secret only we can check

A shared secret would have been one less dependency, and for our own
verification page it would be enough: the page holds the key, the page checks
the signature. It fails the test this whole product is built on, which is that
a stranger should not have to take our word for anything. With a published
public key, a buyer can check a sheet without visiting our site, and can still
check it if we are gone.

`cryptography==50.0.2`, in `server/` only. The engine imports nothing from
here, so the browser bundle is unaffected and still carries no wheel —
`tests/test_engine_imports.py` keeps that true.

## Why the number is random and not derived from the record

Sixty bits from Crockford's base32 alphabet (no I, L, O or U, so nothing can be
misread). Two properties:

* **unguessable**, because the verification page answers to it, and a number
  anybody could guess would let anybody walk every record ever inspected;
* **not computed from the record**, because a number derived from content lets
  somebody test a guess about what is in a record by computing its number.

## One sheet, one code path

The page in the tab and the server both call `engine.browser.measure_rows`.
Two implementations of one measurement would have to be kept identical for
ever, which is the arrangement `docs/brand-two-sites.md` turned down for the
same reason. `tests/test_server_signing.py` compares the two sheets byte for
byte.

## The defect this task found in the renderer

The measurements on a line were rendered in whatever order the check happened
to build its dictionary in. A JSON object has no order and a writer may sort
its keys — the store does — so the same signed payload rendered two ways
depending on who read it. A signed report that renders differently for the
person checking it than for the person holding it is not a report anybody can
check. `engine/render.py` now orders them by `LABELS`, which is the order they
were already coming out in, so no existing sheet changed.

## The public page (`p6b`)

`GET /verify/<number>` is the page the product is actually bought for. A
seller shows a buyer a report; the buyer, who has no reason to believe either
the seller or us, opens it in whatever browser they already have.

It is built for the least cooperative visitor there is:

* **no account, no cookie, no JavaScript** -- the verdict is in the HTML that
  comes off the server, so it can be read with scripts off and saved and shown
  later;
* **nothing is fetched from anywhere** -- no font, no stylesheet, no
  analytics, so opening a report does not tell anybody it was opened beyond
  the one request that fetched it;
* **the signature is checked before the sheet is drawn.** A stored report that
  does not verify is not shown with a warning beside it; it is not shown at
  all, and neither is its sheet. Our own page is the last place a forgery
  should be rendered legibly;
* **it prints the command to check it elsewhere** -- the report is served as
  JSON with its signature and public key, and the page carries a runnable
  recipe. A page that asks to be believed is worth nothing to the person
  reading it.

### A sentence written for the wrong reader

The first draft printed `WHEN_SIGNED` on this page. That sentence is addressed
to the submitter -- "your record is sent to us" -- and this page is read by
somebody who has no record. It is exactly the mistake `p5d` found on door one,
and it was found the same way: by rendering the page and reading it, not by
reading the string.

So there are two sentences in `server/promise.py`: `WHEN_SIGNED` for the
submitter, which goes beside the button in `p6c`, and
`WHAT_THE_SIGNATURE_COVERS` for the visitor, which says the one thing that
makes a signature worth anything to them -- that the record was measured by us
and not worked out by the person showing them the report.

## The gate (`p6c1`)

`p6c` was one task: payment. It is two, and they were split on 24 October
because one half has to exist before anything else is built on this server and
the other half needs a Stripe account.

Until the gate, anybody who could reach `/issue` could have a signed report.
That was harmless while nothing was deployed, and it would not have stayed
harmless: `p6d` and the keyed API are built on this server, and retrofitting a
notion of "this request is allowed" underneath them is where things go wrong.

So `POST /issue` now needs a token, and the three rules it is built on are:

* **A token is minted on the server and nowhere else.** 256 bits from the
  system's own randomness, checked against a store. There is no shape a
  browser can compute, guess or derive -- which is `p6c`'s criterion, "a
  tampered browser must not get a stamped sheet", at the other end from `p6a`:
  the server measures the record, AND the browser cannot grant itself the
  right to have it measured.
* **We do not keep the token.** What is stored is its SHA-256, the way a
  password is. The plaintext is returned once to whoever minted it. Our store,
  leaked whole, hands nobody a report.
* **A refused record does not cost a token.** It is reserved before the record
  is measured, settled after, and released on any refusal -- including one of
  our own bugs. Somebody whose export has a bad row has made a mistake, not a
  purchase.

It is read from `Authorization: Bearer <token>` and never from the query
string: an address ends up in logs, in browser history and in the Referer of
whatever it links to, so a credential in an address is a credential that has
been copied.

`p6c2` is Stripe, and it is now a small thing: a seller that calls `mint` on a
paid order. Reading a report needs no token at all -- the public page is read
by the person who did not buy it.

What this does not do: two processes reserving the same token in the same
millisecond. That wants a lock, and a lock is a thing to add when there are
two processes.

## The history (`p6d`)

A sheet issued in March says what was true in March, and a product that can
only say that is a product somebody buys once. What makes it worth renewing is
the SEQUENCE -- four inspections over fourteen months, and what the verdict
did. And a sequence is only worth looking at if the past cannot be edited on
the way.

That ran straight into what this design gave up: **we do not keep the record,
so how do we know a renewal is the same record?**

The weak answer is to take the submitter's word -- they name the earlier
report and the sheet says they said so. It is weak in the direction that
matters: somebody could hang a poor record off a good one's history, and the
history is the thing being shown.

What is done instead keeps nothing and checks something. Each report stores a
**hash chain over its trades** -- sixty-four characters -- and how many trades
it was computed over. A renewal has to contain those trades, unchanged, as its
beginning: recompute the chain over the first N trades of the new record and
it must come out at the stored root. Two properties fall out, and both are the
product:

* the history is **append-only** -- once a report has been issued on a period,
  that period cannot be revised underneath it;
* we store sixty-four characters per report and not one trade.

The order is ours and not the file's: trades are sorted by exit time before
they are chained, so a platform that exports newest-first and one that exports
oldest-first give the same root. A trade whose exit falls *inside* an
already-reported period lands in the middle of the chain and breaks it, which
is correct -- that is a change to a report somebody has already been shown.

### What it cannot tell apart, and what it therefore does not say

A broker restating a fill breaks the chain exactly like a submitter deleting
one. We cannot distinguish them, and we keep no copy to say *where* the two
records differ. So a broken chain is a NOTE and not a refusal: the record in
front of us is a record and gets its report, the earlier report is untouched,
and the sentence (`server/issue.DID_NOT_CONTINUE`) says that this is often the
broker, that we cannot say which it was, and nothing else. A number that
looked like "the first 412 matched" would have been invented -- locating the
divergence needs a root per trade, which we do not store -- so `continues()`
returns a bool and only a bool.

### Walking the chain

Backwards by the `continues` field *inside each signed payload*, so a link
cannot be added, removed or redirected after issue. Forwards by a small file
beside the report naming its successor -- a **hint and never a proof**, since
it is not signed, so the successor is shown only once its own signed payload
names this report back. A report whose signature does not check out ends the
walk rather than being skipped: a history is worth as much as its weakest
link, and skipping a bad one quietly would hide the thing a reader came for.

The public page prints the chain oldest-first and says which report is the
newest -- so somebody handed last spring's number learns that a later one
exists. That cuts against the seller and is the point.

## What is still open

* The pages do not yet offer a signed report, so `WHEN_SIGNED` is not printed
  anywhere yet. It goes on the page in `p6b`/`p6c`, beside the button.
* The record is not written to disk, and `tests/` proves that of the store.
  It says nothing about a reverse proxy's access log or a crash dump in front
  of this server, which is a deployment question and is not answered here.
* There is one signing key and no way to retire it. A key that has to be
  replaced would orphan every report signed with the old one, so the payload
  carries a `version` and the store keeps the public key beside each report —
  enough to verify an old report with an old key, not yet a rotation plan.
