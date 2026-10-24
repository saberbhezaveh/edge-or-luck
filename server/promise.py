"""What the signed path does with a record, in words, in one place.

`engine.browser.PRIVACY` is the free path's promise and it is true: nothing
you put into that page leaves the tab. This is the other promise, and it is a
smaller one, so it is written down rather than left for somebody to infer.

Why it has to be smaller: a signature over numbers the submitter computed is a
signature a submitter can make say anything. For the stamp to mean that WE
measured the record, we have to measure the record -- so on the signed path the
record is sent. What we keep afterwards is the sheet.
"""
WHEN_SIGNED = (
    "A signed report is a different thing from the free one, and it comes with "
    "a smaller promise. To put our name on a report we have to measure your "
    "record ourselves -- a signature over numbers you worked out is a "
    "signature you could make say anything -- so on this path your record is "
    "sent to us. It is read, measured, and not written down: what is kept "
    "under your report number is the sheet, which is the thing you were going "
    "to show somebody anyway. The free report measures the same record in your "
    "own tab and sends nothing; what it cannot do is carry our signature."
)

#: The same fact, for the other person. `WHEN_SIGNED` is addressed to the
#: submitter -- "your record is sent to us" -- and the public page is not read
#: by the submitter. It is read by somebody who was handed a report by a
#: stranger, has no record of their own, and wants to know what the signature
#: is worth. Printing the submitter's sentence there would be the mistake
#: `p5d` found on door one: a sentence that is true on one page and addressed
#: to nobody on the other.
WHAT_THE_SIGNATURE_COVERS = (
    "What the signature means: the record behind this report was sent to us "
    "and measured by us. It was not worked out by the person showing it to you "
    "and then signed on their word -- that is the one thing a signature on a "
    "report like this has to rule out, and it is why the record has to come to "
    "us at all. The numbers on the sheet are ours. What they establish and "
    "what they do not is written on the sheet itself, in its last section."
)

__all__ = ["WHEN_SIGNED", "WHAT_THE_SIGNATURE_COVERS"]
