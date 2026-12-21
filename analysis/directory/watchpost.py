"""The watch list's own post, said right under a run's post.

Written in `docs/preregistration-directory.md`, "Amendment, 21 December 2026:
the watch list's own post". Every run of a source that has a watch list says
its usual post and then this one, as a reply in the same thread on Bluesky,
Mastodon and Telegram. It explains the list, gives the counts of today and links
the list. It never names a Trader (a short post does not), and one picture goes
with it: how the list works until three Traders have a score, the ranking after.

On Dev.to it is one evergreen article that is edited in place every week, not a
new article each time.

The words are a fixed template filled with counts. Nothing writes text at run
time, and the same address check as every other post applies.
"""
import datetime as dt
import sys
from pathlib import Path
from typing import List, Mapping, Optional, Sequence, Tuple

from analysis.directory import charts, entries, links, posts, studycharts
from analysis.directory import traders as book

#: Runs opened on or after this day say it. Earlier posts are left as they were.
FIRST_DAY = "2026-12-22"
MARKER = "watch list"
RANKING_FROM = 3                     # Traders with a score before the ranking
PRE_DOC = "docs/preregistration-directory.md"


def counts(traders: Sequence[Mapping]) -> Mapping:
    ranked = book.ranked(traders)
    scored = [{"score": points, "passed": book.tally(one)[0],
               "taken": book.tally(one)[1]} for _, one, points in ranked
              if points is not None]
    return {"followed": len(traders),
            "tests": sum(len(one.get("tests", [])) for one in traders),
            "scored": len(scored), "scores": scored}


def _prereg() -> str:
    return "{}/blob/main/{}".format(posts.REPO, PRE_DOC)


def bluesky(f: Mapping, venue: book.Venue) -> str:
    return ("The watch list, in short. Passing once can be luck, so every "
            "record that passes is followed in public under a pseudonym and "
            "tested again each week on new data. The score, out of 1000, is "
            "how sure we can be that passing was not luck. Followed: {}. "
            "Tests taken: {}.\n\nThe list · Method").format(
                f["followed"], f["tests"])


def mastodon(f: Mapping, venue: book.Venue) -> str:
    return ("The watch list, in short.\n\n"
            "Passing once can be luck. So every record that passes joins a "
            "public list under a pseudonym and is tested again each week, on "
            "data that did not exist when it passed. A score out of 1000 says "
            "how sure we can be that passing was not luck.\n\n"
            "Followed so far: {}. Tests taken: {}. No address, no money "
            "figures, nothing that finds a wallet.\n\n"
            "The list: {}\nMethod: {}\n\n#OpenData #Statistics").format(
                f["followed"], f["tests"], posts.traders_url(venue.stem),
                _prereg())


def telegram(f: Mapping, venue: book.Venue) -> str:
    return (
        "The watch list: what it is and how to read it.\n\n"
        "A count says how many records passed. It cannot say whether a record "
        "that passed was lucky, because nothing was ever asked of it a second "
        "time. So every record that passes joins a public list under a "
        "pseudonym ({noun} 1, {noun} 2, ...) and is tested again every week, "
        "only on data that did not exist when it passed.\n\n"
        "The score is out of 1000: how sure we can be that passing was not "
        "luck. A short record cannot outrank a long one: one pass in one test "
        "is worth about 200, five in five about 570, ten in ten about 720, "
        "and any failure pulls it down.\n\n"
        "Followed so far: {followed}. Tests taken: {tests}. Each page shows "
        "what the wallet trades in bands, its win rate, how its trades moved "
        "before costs, and each week's result. It never shows an address, a "
        "dollar figure or a single trade.\n\n"
        "Read it with care: the more are followed, the likelier one passes "
        "several tests by luck alone. It is not a list of the best traders and "
        "nobody should trade on it.\n\n"
        "The list: {link}\nMethod, written before the code: {method}").format(
            noun=venue.noun, followed=f["followed"], tests=f["tests"],
            link=posts.traders_url(venue.stem), method=_prereg())


def devto(f: Mapping, venue: book.Venue) -> Tuple[str, str]:
    title = "The Qarbeq watch list: how a record that passes is followed ({})".format(
        venue.title.split(": ")[-1] if ": " in venue.title else "Hyperliquid")
    body = (
        "A count says how many records passed. It cannot say whether a record "
        "that passed was lucky, because nothing was ever asked of it a second "
        "time. So every record that passes joins the watch list, a public list "
        "under pseudonyms, and is tested again every week, only on data that "
        "did not exist when it passed.\n\n"
        "## Where it stands\n\n"
        "Followed: **{followed}**. Tests taken: **{tests}**. With a score: "
        "**{scored}**. This page is updated every week with the new counts.\n\n"
        "## The score\n\n"
        "Out of 1000: 1000 times the lower end of a 95% range (Wilson) for the "
        "share of its tests that it passed. A short record cannot outrank a "
        "long one: one pass in one test is worth about 200, five in five about "
        "570, ten in ten about 720, and any failure pulls it down. It says how "
        "sure we can be that passing was not luck. It is not a measure of "
        "profit.\n\n"
        "## What a page shows, and never shows\n\n"
        "The pseudonym, the run it was found in, its score, and for each test "
        "the result, the number of round trips, the win rate, how the trades "
        "moved before costs, the median hold and a band for the size. Never an "
        "address, a dollar figure, the name of a market or a single trade.\n\n"
        "## How to read it\n\n"
        "The more are followed, the likelier one passes several tests by luck "
        "alone, so a Trader that does well is what the list is supposed to "
        "contain whether or not there is skill. It is not a list of the best "
        "traders and nobody should trade on it.\n\n"
        "- The list: {link}\n- The method, written before the code: {method}\n"
        "- The code and the data: {repo}\n").format(
            followed=f["followed"], tests=f["tests"], scored=f["scored"],
            link=posts.traders_url(venue.stem), method=_prereg(),
            repo=posts.REPO)
    return title, body


def alt(f: Mapping, venue: book.Venue) -> str:
    if f["scored"] >= RANKING_FROM:
        best = ", ".join(str(one["score"]) for one in f["scores"][:5])
        return ("Bar chart of the watch list's scores, best first, by rank "
                "only: {}. Followed {}, tests taken {}.".format(
                    best, f["followed"], f["tests"]))
    return ("Diagram of how the watch list works: a record passes, joins under "
            "a pseudonym, is tested every week on new data and gets a score, "
            "with the score of a record that never fails rising from about 200 "
            "after one test to about 720 after ten. Followed {}, tests taken "
            "{}.".format(f["followed"], f["tests"]))


def chart_path(entry_id: str, base: Path = None) -> Path:
    return ((charts.CHARTS if base is None else Path(base))
            / "watch-{}".format(entry_id) / "watch.png")


def make_chart(entry: Mapping, held: Sequence[Mapping], venue: book.Venue,
               base: Path = None, force: bool = False) -> Path:
    """Drawn once per run, never redrawn: the explainer, or the ranking once
    three Traders have a score."""
    target = chart_path(entry["id"], base)
    if target.exists() and not force:
        return target
    f = counts(held)
    name = venue.title.split(": ")[-1] if ": " in venue.title else "Hyperliquid"
    if f["scored"] >= RANKING_FROM:
        studycharts.draw_watch_ranking(
            target, scores=f["scores"], noun=venue.noun,
            followed=f["followed"], tests=f["tests"], venue=name)
    else:
        studycharts.draw_watch_explainer(
            target, noun=venue.noun, followed=f["followed"], tests=f["tests"],
            scored=f["scored"], venue=name)
    charts.check_image(target)
    return target


class Edition:
    """The post under one run, in the shape the posting code says."""
    MARKER = MARKER

    def __init__(self, entry: Mapping, held: Sequence[Mapping],
                 venue: book.Venue, base: Path = None):
        self.entry, self.traders, self.venue, self.base = entry, held, venue, base
        self.ID = "watch-{}".format(entry["id"])
        self.facts = counts(held)

    def article_url(self) -> str:
        return posts.traders_url(self.venue.stem)

    def texts(self) -> Mapping:
        f, v = self.facts, self.venue
        return {"bluesky": bluesky(f, v), "mastodon": mastodon(f, v),
                "telegram": telegram(f, v), "devto": devto(f, v)}

    def images(self) -> list:
        target = make_chart(self.entry, self.traders, self.venue, self.base)
        return [("watch", target.read_bytes(), alt(self.facts, self.venue))]

    def cover_url(self) -> str:
        return "{}data/directory/charts/{}/watch.png".format(posts.RAW, self.ID)


def due(runs: Sequence[Mapping]) -> List[Mapping]:
    """The runs that say it: published, of a source with a list, that have the
    list's line, opened on or after the first day."""
    out = []
    for entry in runs:
        if entry.get("status") != entries.PUBLISHED:
            continue
        if book.venue_of(entry.get("source")) is None:
            continue
        if "watch_joined" not in entry:
            continue
        if entry["opened_at"][:10] < FIRST_DAY:
            continue
        out.append(entry)
    return out


def editions(runs: Sequence[Mapping] = None, base: Path = None) -> List[Edition]:
    runs = entries.load() if runs is None else runs
    out = []
    for entry in due(runs):
        venue = book.venue_of(entry["source"])
        out.append(Edition(entry, book.load(venue=venue), venue, base))
    return out


def draw() -> int:
    """Draw the picture of every due run that lacks one (a workflow step, before
    the picture is kept and the site goes up)."""
    for edition in editions():
        existed = chart_path(edition.entry["id"]).exists()
        edition.images()
        print("{}: {}".format(edition.ID, "kept" if existed else "drawn"))
    return 0


if __name__ == "__main__":
    sys.exit(draw())
