"""What is said about a run, built from its counts by a fixed template.

Nothing here is written by a model and nothing here is free text: a sentence
is a template with numbers in it, so what goes out is what the entry holds.
`sane` is the gate in front of every send -- a text that fails it is not
posted and the run is still recorded.
"""
import datetime as dt
import os
from typing import List, Mapping, Tuple

from analysis.directory import entries, plan

#: The public page. Overridable, because the address of a deployment is not a
#: property of the code.
DEFAULT_URL = "https://flat-sky-673e.qebraq-general.workers.dev/directory.html"
REPO = "https://github.com/saberbhezaveh/edge-or-luck"

BLUESKY_LIMIT = 300
MASTODON_LIMIT = 500
TELEGRAM_LIMIT = 4096


def url() -> str:
    return os.environ.get("DIRECTORY_URL", "").strip() or DEFAULT_URL


def _day(entry: Mapping) -> str:
    return dt.datetime.fromisoformat(entry["opened_at"]).strftime("%-d %B %Y")


def numbers(entry: Mapping) -> Tuple[int, int, int]:
    """(read, did not clear, cleared at zero spread)."""
    verdicts = entry.get("verdicts") or {}
    return (entry["read_end_to_end"], verdicts.get("not_proven", 0),
            verdicts.get("proven", 0))


def short(entry: Mapping) -> str:
    """One paragraph, under every platform's limit."""
    read, failed, cleared = numbers(entry)
    if entry["status"] == entries.PIPELINE_FAILED:
        return ("Directory, {}: the instrument could only read {} of {} public "
                "records it was given. That is a failure of the pipeline, not "
                "a finding about traders. {}").format(
                    _day(entry), read, entry["usable"], url())
    return ("Directory, {}: of {} public Hyperliquid records read end to end, "
            "{} did not pass the inspection even at zero spread; {} passed "
            "it, which is only an upper bound. Nobody is named. {}").format(
                _day(entry), read, failed, cleared, url())


def long(entry: Mapping) -> Tuple[str, str]:
    """(title, markdown) for an article."""
    read, failed, cleared = numbers(entry)
    title = "Directory update, {}: {} public records read".format(
        _day(entry), read)
    if entry["status"] == entries.PIPELINE_FAILED:
        lead = ("The instrument could only read **{} of {}** usable public "
                "records. That is a failure of the pipeline, not a finding "
                "about traders.").format(read, entry["usable"])
    else:
        lead = ("Of **{}** public Hyperliquid records read end to end, **{}** "
                "did not pass the inspection even at zero spread, and **{}** "
                "passed it. The second number is an upper bound, not a "
                "result.").format(read, failed, cleared)
    stages = entry.get("stages") or {}
    rows = "\n".join("| {} | {} |".format(name.replace("_", " "), count)
                     for name, count in sorted(stages.items()))
    body = """{lead}

| Where a record stopped | Records |
|---|---|
{rows}

**The sample.** {taken} distinct addresses, the first to appear in a
{minutes}-minute window of the public BTC stream opening at {opened} UTC; {thin} had
fewer than {fewest} fills and were set aside, leaving {usable}. No leaderboard
was used.

**The assumptions.** {assumptions}

**What this does not say.** {not_done}

Method, data and the pre-registration, committed before the code: {repo}
The directory: {url}
""".format(lead=lead, rows=rows, taken=entry["taken"],
           minutes=entry["window_minutes"], opened=entry["opened_at"][:16].replace("T", " "),
           thin=entry["dropped_thin"], fewest=plan.FEWEST_FILLS,
           usable=entry["usable"], assumptions=plan.ASSUMPTIONS,
           not_done=plan.NOT_DONE, repo=REPO, url=url())
    return title, body


def sane(entry: Mapping, text: str, limit: int) -> List[str]:
    """Everything that should stop a send. Empty means it may go."""
    wrong = []
    try:
        entries.check(entry)
    except entries.Refused as refused:
        wrong.append("the entry fails its own check: {}".format(refused))
    if entry.get("status") not in (entries.PUBLISHED, entries.PIPELINE_FAILED):
        wrong.append("a run with status {!r} is not posted".format(
            entry.get("status")))
    read, failed, cleared = numbers(entry)
    if entry.get("status") == entries.PUBLISHED and failed + cleared != read:
        wrong.append("{} + {} is not {}".format(failed, cleared, read))
    if min(read, failed, cleared) < 0:
        wrong.append("a count is negative")
    if entries.ADDRESS.search(text):
        wrong.append("the text contains something shaped like an address")
    if len(text) > limit:
        wrong.append("the text is {} characters and the limit is {}".format(
            len(text), limit))
    return wrong
