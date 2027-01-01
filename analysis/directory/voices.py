"""One story, four voices.

A run is said on Bluesky, Mastodon, Telegram and Dev.to, each in its own
register and all with the same numbers. Nothing here is written by a model and
nothing is free text: every sentence is a template with the run's own counts in
it, so what goes out is what the entry holds. The wording that varies from week
to week is chosen from a few fixed alternatives by the run's id, so a reader
who follows all four does not see the same sentence every Sunday and the same
run is always said the same way.

The rules the texts keep, from `docs/preregistration-directory.md`: the number
first; the caveat always (the kind assumptions, the small sample, a pass is an
upper bound); nobody named; no advice; no promise; no sales words.
"""
from typing import List, Mapping, Sequence, Tuple

from analysis.directory import charts, entries, plan, posts, words
from analysis.directory import polymarket_plan
from analysis.directory import traders as book

#: The text of the link on Bluesky, which carries the address in a facet
#: rather than printing it.
BLUESKY_LABEL = "Full article"
BLUESKY_CODE = "Code"
HASHTAGS = "#Statistics #Crypto #OpenData"      # Hyperliquid's; see _tags

PLATFORM_NAMES = {"bluesky": "Bluesky", "mastodon": "Mastodon",
                  "telegram": "Telegram", "devto": "Dev.to"}

_OPENERS = (
    "This week we checked {read} public {records}.",
    "We put {read} public {records} through the same inspection.",
    "{read} public {records}, one inspection, no names.",
)
_NONE = ("None passed.", "Not one passed.", "Zero passed.")
_SOME = ("{cleared} passed and {failed} did not.",
         "{cleared} passed; {failed} did not.",
         "{failed} did not pass. {cleared} did.")

#: How a record stopped, in a few words and in a sentence.
_SHORT = {
    "too_little_data": "{n} with too little data",
    "below_luck_floor": "{n} no better than luck",
    "cleared_luck_below_bar": "{n} beat luck but failed elsewhere",
    "a line could not be read": "{n} not fully measurable",
}
_LONG = {
    "too_little_data": "{n} had too little data to tell anything",
    "below_luck_floor": "{n} did no better than luck",
    "cleared_luck_below_bar": "{n} beat luck but fell short on costs or "
                              "another check",
    "a line could not be read": "{n} could not be fully measured",
}


def _pick(entry: Mapping, options: Sequence[str]) -> str:
    return options[sum(map(ord, entry["id"])) % len(options)]


def _stage(entry: Mapping, key: str) -> int:
    return int((entry.get("stages") or {}).get(key, 0))


def _reasons(entry: Mapping, table: Mapping, most: int = 99) -> str:
    """The places records stopped, largest first, as a sentence fragment."""
    held = [(_stage(entry, key), key) for key in table]
    held = [(count, key) for count, key in held if count]
    held.sort(key=lambda one: (-one[0], list(table).index(one[1])))
    return ", ".join(table[key].format(n=count)
                     for count, key in held[:most])


def _opener(entry: Mapping) -> str:
    return _pick(entry, _OPENERS).format(
        read=entry["read_end_to_end"], records=words.source(entry)["records"])


def _fill(entry: Mapping, which: str) -> str:
    """One of a venue's paragraphs, with this run's own numbers in it."""
    source = words.source(entry)
    return source[which].format(
        name=source["name"], host=source["host"], coin=entry["coin"],
        taken=entry["taken"], days=entry["history_days"],
        thin=entry["dropped_thin"], large=entry.get("dropped_large", 0),
        fewest=(polymarket_plan.FEWEST_FILLS
                if entry["source"] == polymarket_plan.SOURCE
                else plan.FEWEST_FILLS),
        usable=entry["usable"], read=entry["read_end_to_end"])


def _tags(entry: Mapping) -> str:
    """The hashtags: the same three words, the middle one the venue's own."""
    return "#Statistics {} #OpenData".format(words.source(entry)["tag"])


def _result(entry: Mapping) -> str:
    read, failed, cleared = posts.numbers(entry)
    if cleared == 0:
        return _pick(entry, _NONE)
    return _pick(entry, _SOME).format(cleared=cleared, failed=failed)


def _failed_line(entry: Mapping) -> str:
    return ("Our instrument could only read {} of {} public trading records "
            "this week. That is a failure of our pipeline, not a finding "
            "about traders. We publish it anyway.").format(
                entry["read_end_to_end"], entry["usable"])


def _breakdown(entry: Mapping) -> List[str]:
    """Every stage, zeros included, as 'label: count' lines."""
    shown = {"too_little_data": "Too little data to tell anything",
             "below_luck_floor": "No better than luck",
             "cleared_luck_below_bar": "Beat luck, fell short elsewhere",
             "a line could not be read": "Could not be fully measured",
             "cleared": "Passed everything"}
    return ["{}: {}".format(shown[key], _stage(entry, key)) for key in shown]


def volume_line(entry: Mapping) -> str:
    """How much was read, when the run recorded it. Older runs did not."""
    if "fills_total" not in entry:
        return ""
    line = ("Together the {read} records read hold {fills:,} fills, which make "
            "{trades:,} completed round trips. The middle record has "
            "{median:,} round trips").format(read=entry["read_end_to_end"],
                                              fills=entry["fills_total"],
                                  trades=entry["trades_total"],
                                  median=entry["trades_median"])
    if "span_days_median" in entry:
        line += " over {} days".format(entry["span_days_median"])
    return line + "."


def total_line(entry: Mapping, runs: Sequence[Mapping] = None) -> str:
    """The running total, with the thing it cannot say."""
    if not runs:
        return ""
    samples, read, cleared = charts.running_total(entry, runs)
    since = ("the first look in {}".format(words.FIRST_LOOK["when"])
             if words.source(entry)["first_look"]
             else "this venue's first run")
    return ("Since {since}: {read} records inspected in "
            "{samples} samples, {cleared} passed. We keep no addresses, so a "
            "wallet seen in two samples is counted twice.").format(
                since=since, read=read, samples=samples, cleared=cleared)


def watch_line(entry: Mapping, traders: Sequence[Mapping] = None) -> str:
    """What the watch list did this run, and where to see it. Said only for a
    run that has the count, and built from the run's own Traders, so the
    sentence a run was said with does not change when later weeks arrive."""
    if traders is None or "watch_joined" not in entry:
        return ""
    venue = book.venue_of(entry.get("source")) or book.HYPERLIQUID
    mine = sorted((one for one in traders if one["found_in"] == entry["id"]),
                  key=lambda one: one["n"])
    link = posts.traders_url(venue.stem)
    if not mine:
        return ("Nobody joined the watch list from this run. The list, with "
                "every score: {}".format(link))
    names = " and ".join(", ".join(
        book.label(one, venue) for one in mine).rsplit(", ", 1))
    return ("{count} of the records that passed {are} now on the watch list, "
            "as {names}. A record that passes is tested again every week on "
            "data that did not exist when it passed, and scored out of {out} "
            "for how sure we can be that passing was not luck. Pseudonyms "
            "only: no address is shown. The list: {link}").format(
                count=len(mine), are="is" if len(mine) == 1 else "are",
                names=names, out=plan.SCORE_OUT_OF, link=link)


def _more(entry: Mapping, runs: Sequence[Mapping] = None,
          traders: Sequence[Mapping] = None) -> str:
    held = [one for one in (volume_line(entry), total_line(entry, runs),
                            watch_line(entry, traders)) if one]
    return "\n\n".join(held)


# --- the four voices ----------------------------------------------------------


def _bluesky_body(entry: Mapping, *, stops: int, opener: str,
                  caveat: str) -> str:
    why = _reasons(entry, _SHORT, most=stops)
    return "{}\n\n{}{}\n\n{}{}\n\n{} · {}".format(
        opener, _result(entry),
        " Where they stopped: " + why + "." if why else "",
        caveat, words.source(entry)["short"], BLUESKY_LABEL, BLUESKY_CODE)


def bluesky(entry: Mapping, limit: int = 300) -> str:
    """Short and plain, at most `limit` characters (Bluesky refuses more). The
    last words are the link. A venue with a long name for its records, or big
    counts, can make the first draft too long: each step below drops the least
    important thing, in a fixed order, until it fits. It never sends a text
    that is over, and it never drops "Nobody is named"."""
    if entry["status"] == entries.PIPELINE_FAILED:
        return "{}\n\n{} · {}".format(_failed_line(entry), BLUESKY_LABEL,
                                       BLUESKY_CODE)
    full = _opener(entry)
    short = "{} public records, inspected.".format(entry["read_end_to_end"])
    caveat = "A pass only means \"not ruled out\". Nobody is named.\n\n"
    bare = "Nobody is named.\n\n"
    for stops, opener, says in ((2, full, caveat), (1, full, caveat),
                                (0, full, caveat), (0, short, caveat),
                                (0, short, bare)):
        text = _bluesky_body(entry, stops=stops, opener=opener, caveat=says)
        if len(text) <= limit:
            return text
    return text                      # the last try; the gate in front of the
                                     # send refuses it out loud if still long


def mastodon(entry: Mapping) -> str:
    """A little more, for people who like to know how. Under 390 once its
    addresses are counted at 23 characters each, so that the line which links
    the other posts still fits under 500."""
    link = posts.article_url(entry)
    if entry["status"] == entries.PIPELINE_FAILED:
        return ("{}\n\nWhat it means and what we are doing: {}\n"
                "Code and plan: {}\n\n{}").format(
                    _failed_line(entry), link, posts.REPO, _tags(entry))
    why = _reasons(entry, _SHORT, most=2)
    return ("{}\n\n{}{}\n\n{}\nA pass only means \"not ruled out\" (zero "
            "costs, one idea). One 10-min sample. Nobody is named."
            "\n\nFull article: {}\nCode: {}\n\n{}").format(
                _opener(entry), _result(entry),
                " Stopped: " + why + "." if why else "",
                words.source(entry)["short"], link, posts.REPO, _tags(entry))


def telegram(entry: Mapping, runs: Sequence[Mapping] = None,
             traders: Sequence[Mapping] = None) -> str:
    """The whole story in a message: the numbers, where records stopped, how
    to read it. The two charts are sent just before it."""
    link = posts.article_url(entry)
    if entry["status"] == entries.PIPELINE_FAILED:
        return ("{}\n\nWhat this means, and what is being done about it: "
                "{}").format(_failed_line(entry), link)
    return ("{opener}\n\n{result}\n\nWhere the {read} stopped:\n{lines}\n\n"
            "Where the data comes from: {source} ({host}). {seen} "
            "No address is kept.\n\n{more}"
            "How to read it. We gave every record the kindest case -- zero "
            "trading costs, and only one idea tried -- so the number that "
            "passed is an upper bound, never proof of skill. This is {read} "
            "records from one ten-minute window on one exchange, so it says "
            "nothing about anyone else. Nobody is named.\n\n"
            "Full Article (Method, charts and data): {link}\n\n"
            "Code, and the plan written before it: {repo}").format(
                repo=posts.REPO,
                opener=_opener(entry), result=_result(entry),
                read=entry["read_end_to_end"],
                lines="\n".join("- " + one for one in _breakdown(entry)),
                more=(_more(entry, runs, traders) + "\n\n")
                if _more(entry, runs, traders) else "",
                source=words.source(entry)["name"],
                host=words.source(entry)["host"],
                seen=words.source(entry)["seen"].format(
                    taken=entry["taken"], coin=entry["coin"],
                    days=entry["history_days"],
                    large=entry.get("dropped_large", 0)),
                link=link)


def devto(entry: Mapping, runs: Sequence[Mapping] = None,
          traders: Sequence[Mapping] = None) -> Tuple[str, str]:
    """(title, markdown): the story with its method, its two charts and the
    places to check it."""
    link = posts.article_url(entry)
    check = ("## Check it yourself\n\n- The article, with every number and "
             "chart: {}\n- The plan, written before the code: {}/blob/main/"
             "{}\n- The code and the data: {}"
             "\n").format(link, posts.REPO, words.source(entry)["plan_doc"],
                          posts.REPO)
    if entry["status"] == entries.PIPELINE_FAILED:
        title = "Directory, {}: the instrument failed, not the traders".format(
            posts.day(entry))
        return title, "{}\n\n{}\n\n{}".format(
            _failed_line(entry), "A failure of the pipeline is published in "
            "its own first line, week after week, if it happens. It is the "
            "pipeline that is on trial, not the traders.", check)
    read = entry["read_end_to_end"]
    title = "{} ({})".format(charts.headline(entry), posts.day(entry))
    table = "\n".join("| {} | {} |".format(label, count)
                      for _, label, count in charts.stage_counts(entry))
    reasons = _reasons(entry, _LONG)
    reasons = (reasons[0].upper() + reasons[1:]) if reasons else \
        "No record stopped anywhere"
    body = """{opener} {result}

![{alt1}]({image1})

## Where the data comes from

{where}

## What we did

{did}

## What came out

| Where a record stopped | Records |
|---|---|
{table}

{reasons}.

{more}![{alt2}]({image2})

## How to read it

{assumptions}

## What this does not say

{not_done}

{check}""".format(
        opener=_opener(entry), result=_result(entry),
        alt1=charts.alt_stages(entry).replace("]", ")").replace("[", "("),
        image1=posts.image_url(entry, "stages"),
        alt2="Share of records that passed, run by run.",
        image2=posts.image_url(entry, "trend"),
        where=_fill(entry, "where"), did=_fill(entry, "did"), table=table,
        read=read,
        reasons=reasons,
        more=(_more(entry, runs, traders) + "\n\n")
        if _more(entry, runs, traders) else "",
        assumptions=words.source(entry).get("assumptions", plan.ASSUMPTIONS),
        not_done=words.source(entry).get("not_done", plan.NOT_DONE), check=check)
    return title, body


# --- the links between them ---------------------------------------------------


def also_on(platform: str, urls: Mapping) -> str:
    """The line added to a post, once all four exist, that names the others."""
    others = ["{}: {}".format(PLATFORM_NAMES[name], urls[name])
              for name in ("telegram", "mastodon", "devto", "bluesky")
              if name != platform and urls.get(name)]
    gap = "\n\n" if platform == "telegram" else "\n"     # Telegram: airy
    return "Also: " + gap.join(others) if others else ""


def bluesky_reply(urls: Mapping, article: str) -> Tuple[str, List[Tuple[str, str]]]:
    """Bluesky cannot be edited, so the links go in a reply. The words are
    labels, each carrying its address, so the reply stays short."""
    pieces = [(PLATFORM_NAMES[name], urls[name])
              for name in ("mastodon", "telegram", "devto") if urls.get(name)]
    pieces.append(("Full article", article))
    text = "The same story, elsewhere: " + " · ".join(
        label for label, _ in pieces)
    return text, pieces


def all_texts(entry: Mapping, runs: Sequence[Mapping] = None,
              traders: Sequence[Mapping] = None) -> Mapping:
    return {"bluesky": bluesky(entry), "mastodon": mastodon(entry),
            "telegram": telegram(entry, runs, traders),
            "devto": devto(entry, runs, traders)}
