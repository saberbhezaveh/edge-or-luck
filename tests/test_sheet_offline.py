"""A sheet with a URL in it is a sheet that tells somebody it was looked at.

The free tier is sold on one sentence: your record is read in your own tab and
never leaves it. A sheet is rendered into that tab, so anything in it with a
URL -- a stylesheet, a webfont, an image, a script, a tracking pixel -- is
fetched by the submitter's browser from somebody else's server at the moment
they look at their own record.

That is not the record leaking. It is the FACT of the record leaking, which is
not ours to tell either, and it shows up in the network tab the page invites
people to open.

This file existed because of a real one: `sheet_html` carried two Google Fonts
links from the day it was written, and the browser test that counted requests
never caught them, because it compared the HTML as a string and never put it
in a frame. Found while writing p5c, which is the task whose whole content is
that the promise has to be true.
"""
import datetime as dt
import re

import pytest

from engine.browser import sheet_from_csv
from tests.equivalence_records import shapes

ISSUED = dt.date(2026, 10, 23)

#: Anything that would make a browser fetch something. `src` and `href` cover
#: the tags; the bare scheme catches a URL hidden in CSS, in a style attribute
#: or in a comment somebody meant to delete.
LOOKS_LIKE_A_FETCH = (
    re.compile(r"https?://", re.I),
    re.compile(r"\bsrc\s*=", re.I),
    re.compile(r"\bhref\s*=", re.I),
    re.compile(r"url\s*\(", re.I),
    re.compile(r"@import", re.I),
    re.compile(r"<script", re.I),
)


def every_shape_of_sheet():
    for name, (csv, variants, provenance, commission) in shapes().items():
        yield name, sheet_from_csv(csv, variants, provenance=provenance,
                                   commission=commission, report_number="2026-0001",
                                   issued=ISSUED)


@pytest.mark.parametrize("pattern", LOOKS_LIKE_A_FETCH, ids=lambda p: p.pattern)
def test_no_shape_of_sheet_reaches_for_anything(pattern):
    for name, page in every_shape_of_sheet():
        found = pattern.search(page)
        assert not found, (
            "{}: a sheet contains {!r}, which makes the submitter's browser "
            "fetch something while they look at their own record"
            .format(name, page[max(found.start() - 40, 0):found.end() + 40]))


def test_the_rule_is_checked_on_every_shape_and_not_just_a_good_one():
    names = [name for name, _ in every_shape_of_sheet()]
    assert len(names) >= 20
    assert any("backtest" in name for name in names), "including a voided one"


def test_the_sheet_still_has_its_fonts_just_not_somebody_else_s():
    page = dict(every_shape_of_sheet())["a book with stops and three names"]
    assert "--font-ui:system-ui" in page
    assert "ui-monospace" in page
