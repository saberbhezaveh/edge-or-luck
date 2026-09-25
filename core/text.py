"""Turning numbers into readable English for reports.

Nothing here is tunable; it is grammar. It lives in core/ rather than in a
report module so that the "no magic numbers" guard over analysis/ stays strict
-- 11th, 12th and 13th are not thresholds anyone should be able to tweak.
"""


def ordinal(number):
    """1st, 2nd, 3rd, 4th ... and the 11th/12th/13th exceptions."""
    number = int(round(number))
    teens = 10 <= number % 100 <= 20
    suffix = "th" if teens else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


MILLION = 1_000_000.0


def millions(value, digits=1):
    """A dollar figure written the way a trader says it: "$212.4M"."""
    return f"${value / MILLION:,.{digits}f}M"
