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

__all__ = ["WHEN_SIGNED"]
