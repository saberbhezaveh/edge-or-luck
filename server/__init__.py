"""The small server: it recomputes a sheet, numbers it, signs it, and keeps it.

Everything up to here happens in the reader's own tab and nothing leaves their
computer. This package is the first part of the product that does not, and the
reason is not convenience -- it is that a signature over numbers somebody else
computed is a signature over nothing. A seller who can edit the numbers before
we sign them can have us sign anything, which is exactly the claim the sheet
exists to make impossible (`p6c`: "a tampered browser must not get a stamped
sheet").

So the signed path sends the RECORD and the server measures it again, with the
same engine, through `engine.browser`'s own seam. What is kept afterwards is
the sheet and not the record. `server/promise.py` is where that is said in
words, once.
"""
