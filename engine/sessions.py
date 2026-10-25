"""Where one day ends and the next begins, in a market that never closes.

The clustered error groups trades by symbol and by DAY, and a day is not a
fact everywhere. A stock market supplies one: it opens and it closes. Crypto
does not, so the boundary is ours to choose -- and the choice moves the
clustered standard error, which moves the verdict. A boundary chosen after
seeing results would be a search.

So it was chosen before any of this was written, in
`docs/preregistration-day-boundary.md` (task `p0b`), and this module is that
document in code and nothing more. Two things from it:

* **The boundary is 00:00 UTC.** Not because it is correct in some deeper
  sense, but because it is the one the venues themselves use -- for daily
  candles, and for funding settlement: OKX settles perpetual funding at 00:00,
  08:00 and 16:00 UTC by default. It is a convention external to us and
  external to any particular record, so it cannot have been picked to favour
  an outcome.

* **The falsification clause.** The same statistic is computed at 08:00 and
  16:00 UTC as well, and if the verdict is not the same under all three, the
  record is reported `boundary-sensitive` and gets NO grade. A verdict that
  rests on an arbitrary choice of ours is our artefact, not a property of the
  record.

WHAT IT CANNOT DO. A file's timestamps are naive -- an export says 09:35 and
not which zone 09:35 is in. Crypto venues export UTC by default, but a trader
who set the display to their own city gets their own city, and nothing in the
file says which happened. So "00:00 UTC" is really "00:00 in whatever zone
this file is written in", and the sheet says so rather than claiming a
precision the file does not carry. The three-boundary clause is what stands in
for the missing fact: a verdict that survives three boundaries eight hours
apart is a verdict that was not resting on where the line fell.
"""
import datetime as dt

#: Hours after midnight UTC at which a session starts. The first is the one
#: the sheet is issued under; the others exist to disagree with it.
CHOSEN = 0
OTHERS = (8, 16)
BOUNDARIES = (CHOSEN,) + OTHERS

#: What the sheet calls it when the verdict moves between them.
NAMED = "session boundary"


def session_of(at: dt.datetime, boundary: int = CHOSEN) -> dt.date:
    """The day this moment belongs to, when days start at `boundary`.

    At the chosen boundary of 00:00 this is the calendar date, which is what
    the engine did before any of this existed -- so a market that supplies its
    own day is grouped exactly as it always was.
    """
    if boundary not in BOUNDARIES:
        raise ValueError(
            "the session boundary is {!r}; the pre-registration fixed {}"
            .format(boundary, ", ".join(str(hour) for hour in BOUNDARIES)))
    return (at - dt.timedelta(hours=boundary)).date()


SAYS = (
    "This market has no session of its own, so the day used to group the "
    "clustered error is ours: it starts at 00:00, which is where the venues "
    "put their own daily candle and their funding settlement. The same "
    "measurement was run with the day starting at 08:00 and at 16:00, and the "
    "verdict was the same under all three. Your file's timestamps do not say "
    "which zone they are in, so 00:00 means 00:00 as your file is written.")

SENSITIVE_SAYS = (
    "This market has no session of its own, so the day used to group the "
    "clustered error is ours. THE VERDICT CHANGES WITH IT: measured with the "
    "day starting at 00:00, 08:00 and 16:00, this record does not reach the "
    "same answer every time. A verdict that rests on where we put a line is "
    "ours and not yours, so no grade is issued. The pre-registration "
    "(docs/preregistration-day-boundary.md) said this would happen before any "
    "record was seen.")


__all__ = ["session_of", "BOUNDARIES", "CHOSEN", "OTHERS", "NAMED", "SAYS",
           "SENSITIVE_SAYS"]
