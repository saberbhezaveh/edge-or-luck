# Every sentence on the sheet, reviewed

Task `p3b`. 2026-10-13. The review is in
`tests/test_sheet_language.py`, because a review is a moment and a test is
forever.

## What this is defending against

Risk five in the business model: somebody raises money on the strength of a
sheet that says the record passed, loses it, and our name is on the document.
The defence is not a disclaimer at the bottom. It is that **no sentence anywhere
on the sheet says something the sheet cannot support.**

## The two rules, applied by a test to every string the engine can print

**Rule one: some words never appear.** Not in a denial, not in a joke, not in a
footnote. `guaranteed`, `risk-free`, `profitable`, `certified`, `accredited`,
`audited`, `endorsed`, `approved by`, `you should`, `will earn`, `expect to
earn`, `safe to`, `proven track record`. These carry legal weight we have not
earned and do not want.

**Rule two: some words appear only inside a denial.** `predict`, `recommend`,
`verify`, `prove`, `proof` — allowed in the sentence that says we are not doing
them, and nowhere else. The test splits the text into sentences and requires a
denial in the same sentence as the word.

What the test harvests: the ten line names, every finding sentence the code can
produce on five different shapes of record, a voided sheet, the notes the reader
and the pairing emit, every refusal sentence a broken file can earn, the cost
models' declared assumptions, the renderer's own furniture, and finally the
whole rendered page as plain text — in case a string reaches it by a route none
of the others walks.

Sixteen more tests assert the guard can fail: ten sentences a cheerful afternoon
would produce must each be rejected, and six honest ones must pass. A guard that
cannot fail is not a guard.

## What the review changed

**The loudest word on the page.** The stamp read **PROVEN**. Nothing under it
supports that: the ten lines say a result cleared a bar computed from a
self-reported variant count, which is not proof of anything about the future and
is not even proof about the past beyond that bar. A person shown PROVEN reads
*this makes money*.

It now reads **PASSED**, and `NOT PASSED` beside it. The metaphor the product is
built on is an inspection — a vehicle passes its inspection, which says nothing
about where it is driven afterwards. `PROVEN` survives only as the engine's
internal constant, and the stylesheet no longer keys on it either, because a CSS
class called `proven` still puts the word in the markup where it is read.

**Not passing was ambiguous, so the page now says so.** A new paragraph under a
failing verdict: *"Not passed is not the same as disproved. It means this record
does not establish the result — which may be because there is nothing there, or
because there is not enough of it yet to tell."* Both causes are real, A1 tells
them apart where it can, and conflating them would be unfair in the direction
that costs a submitter their reputation.

**One line name claimed the thing being tested.** C2 was *"edge survives its own
costs"* — which asserts an edge exists, on a sheet whose job is to find out. It
is *"the result survives its own costs"*. A1's *"sample adequacy"* became *"is
the sample big enough to settle it"*, which is a question rather than a
judgement.

**Every finding sentence is now a sentence.** They began lower case and ended
without a stop, because they were written to be read in a terminal. On a
document they were fragments. All of them now start with a capital and end with
a full stop, and the test does not enforce that — the renderer would have to
grow a capitalising hack otherwise, and prose that needs fixing at render time
is prose that was written in the wrong place.

**Two grammar faults, found by reading the output rather than the code.** *"about
1 trade are needed"* and *"to settle an effect of this size"* — the second is the
worse one: it presumes an effect in the sentence that is measuring whether there
is one. It is *"to settle a result of this size"*.

## What the review deliberately left alone

**`IT WAS NOT MEASURED`, shouted.** It is a disclaimer about the largest part of
the cost, and quiet disclaimers are how the thing being disclaimed gets missed.

**The stamp is still a stamp.** A record that clears everything gets a word in a
box, because a sheet that refuses to say anything plainly is a sheet nobody
reads — and the three paragraphs at the bottom, on every sheet including that
one, say what passing is not.

## What this does not do

It does not make the sheet legally safe, and nobody here is a lawyer. It makes
the sheet's claims match its evidence, which is the part we can do, and it makes
a regression visible the moment somebody writes a warmer sentence.
