# The keyed API: what it answers, what it keeps, and what it limits

Task `ppb`, 2 November 2026. The decisions, before the code.

`ppa` made the batch; this is the door a buyer's own system knocks on. Four
decisions, and three of them are refusals.

## 1. This endpoint does not sign anything

`POST /batch` returns **verdicts**. No report number, no stored sheet, no
verification link, and the handler is constructed **without the signing key**,
so it cannot sign even if a later version asks it to.

The reason is who each product is for. A signed, publicly verifiable report is
the **applicant's** product: it exists so somebody who has no reason to believe
them can check. A prop firm screening its own applicants is not showing anyone
anything — it is deciding. Signing 500 reports nobody will ever show would also
mean keeping 500 sheets we have no use for, and every sheet kept is a sheet
that can leak.

A firm that wants a signed sheet for one applicant uses `/issue`, which costs a
token, exactly as a seller would.

## 2. Nothing of the record is kept

Not the rows, not the sheet, not a hash of either. What persists is the key's
fingerprint, its label, and two counters the rate limit needs.

This is a promise, so it is a test: after a batch call, the store holds no new
file and nothing anywhere contains a row that was sent. The free in-browser
path keeps nothing because nothing leaves the tab; this path receives the
records, so the promise has to be made in a different place and checked.

## 3. A key is not a token

`server/tokens.py` grants **the right to one report** and is spent. A key is an
**identity with a quota** and is long-lived. Overloading one on the other would
mean either a firm buying 500 single-use tokens to screen 500 applicants, or a
seller's token silently becoming a subscription.

The three rules are the same ones, because they were right the first time:

* **minted on the server and nowhere else** — 32 bytes from the system's random
  source, no shape a client can compute;
* **we do not keep it** — only its SHA-256, the way a password is stored. The
  plaintext is returned once. Our store, leaked whole, calls nothing;
* **read from the `Authorization` header and never from the address** — an
  address reaches logs, history and the `Referer` of whatever it links to.

A key adds one thing a token does not have: it can be **revoked**, which a
spent token does not need.

## 4. The limit is in RECORDS, not in calls

Measured, not chosen as a unit: one call can carry 500 records, 150,000 rows,
28.8 MiB of JSON and 4.8 seconds of CPU. "Calls per minute" would be the wrong
unit by three orders of magnitude — a buyer could sit inside a ten-calls-a-
minute limit and ask for five million rows.

| | | why |
|---|---|---|
| records per call | 500 | `ppa`'s own criterion, and the measured 4.8 s |
| rows per call | 200,000 | 500 x 300 is 150,000; this is the guard that protects the CPU |
| bytes per call | 48 MiB | 500 x 300 measured at 28.8 MiB, plus room for longer symbols and stamps |
| records per minute, per key | 2,000 | **PROVISIONAL** |

**The 2,000 is PROVISIONAL and here is the whole of its derivation:** at the
measured rate, 2,000 records of that size is about 19 seconds of CPU a minute,
roughly a third of one core, so several keys can share one machine. There is no
server and no customer, so nothing here is measured about *load* — only about
our own arithmetic. What would replace it: a real deployment and one real
buyer's record sizes.

The window is a plain fixed window per key, not a token bucket. A fixed window
lets a buyer spend the whole minute's allowance at once, which is exactly what
a batch buyer does, and the smoothing a bucket would add is a protection for a
server that does not exist yet.

## 5. The disclosures have to travel

**This is the part of an API that goes wrong quietly.** Every sentence that
cannot be removed from the rendered sheet — the six `DOES_NOT_ESTABLISH`
paragraphs, what NOT PASSED means, each record's own notes, `A2`'s sentence
about the self-reported variant count — lives in the HTML. A caller reading
JSON never renders that HTML, so without care the honest part of the product is
exactly the part that does not reach the buyer.

So the answer carries them, **read from the same constants the sheet renders
from** rather than copied into a second list that could drift. A test asserts
that every paragraph in `DOES_NOT_ESTABLISH` appears in the JSON, so a seventh
paragraph added to the sheet arrives here without anybody remembering to do it.

## 6. What this does not do

No ranking by default. The group report arrived with `ppc` and is **opt-in**
(`"group": true`), because a list of verdicts and a group report are different
claims: the second carries the bar the *caller's own* search has to clear,
which nothing on an individual sheet knows about. Section 5 of
`docs/batch-decision.md` is why it could never have been a sort of this list,
and `docs/group-report-decision.md` is what it does instead. No pagination, no job queue, no webhooks — 4.8 seconds does not need
them, and the measurement is the argument.

## 7. Running it

The batch door is a **separate server**, started separately, and it does not
read `SHEET_SIGNING_KEY` even if one is in the environment:

    python -m server --new-api-key "a prop firm"     # printed once, never again
    python -m server --batch --port 8112             # POST /batch, GET /limits

Both were run before being written here. The second answers `POST /batch` with
one object per record and `GET /limits` with the numbers above, including the
flag that says the per-window one is provisional.
