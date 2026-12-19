"""The pre-registered plan for the third source, as constants.

`docs/preregistration-directory-hip3.md` is the document; `tests/test_hip3.py`
reads it and checks these. Nothing here is a tunable."""

SOURCE = "hip3"

#: The markets listened to: this many, the largest by the venue's own trailing
#: 24-hour traded value, among all builder-deployed markets.
MARKETS = 5

#: Ten minutes, 25 addresses, 180 days, 50 fills: those of the first source.
CADENCE = "weekly, Fridays at 14:00 UTC"

__all__ = ["SOURCE", "MARKETS", "CADENCE"]
