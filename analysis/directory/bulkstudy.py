"""The whole of Hyperliquid, said: the first edition (the backfill).

The words are a fixed template filled with the counts the bulk run kept
(`data/directory/bulk/backfill-*.json`, planned in
`docs/preregistration-directory-bulk.md`). Nothing writes text at run time and
a number that does not add up stops the page and the posts. No address, name or
score of any wallet exists in the data this is built from.

It has the same shape as `coinflip.py`, so `publish_study` can say it.
"""
import datetime as dt
import html
import json
from pathlib import Path
from typing import List, Mapping, Optional, Tuple

from analysis.directory import (bulk_plan, charts, coinflip, links, posts, render,
                                studycharts)

ROOT = Path(__file__).resolve().parents[2]
ID = "study-hyperliquid-bulk"
PAGE = "studies/hyperliquid-all.html"
PLAN_DOC = bulk_plan.DOC
FOLDER = "data/directory/bulk"
TITLE = ("Every Hyperliquid wallet, month by month: how many pass a luck "
         "check, and do they pass again?")

#: What every text must say about where the data comes from.
MARKER = "Hydromancer"
SOURCE = ("Data: Hyperliquid's public fills, through the Hydromancer Reservoir "
          "archive (CC BY 4.0). No funding payments.")

READING = {
    "higher": "passed again more often than the rest",
    "lower": "passed again less often than the rest",
    "no_difference": "passed again about as often as the rest, a difference "
                     "this sample cannot tell from chance",
    "too_few": None,
}


#: Said wherever the numbers are said: the same month, read again, gave a
#: slightly different count of passes. It is measured, not explained.
VARIATION = ("Reading the same month again gave pass counts that differed by "
             "about 1% (October 2026: 3,125, 3,137 and 3,160 of about 72,000), "
             "so every count here could move by about that much; the repeat "
             "comparison is much larger than that.")

CHARTS = ("monthly", "repeat")


class Inconsistent(ValueError):
    """The result does not add up; nothing is written or said."""


def released(folder: Path = None) -> List[str]:
    """The backfill files the owner has said may be shown, newest last. A
    result that is not listed here exists and is shown nowhere."""
    folder = Path(folder) if folder else ROOT / FOLDER
    marker = folder / "released.json"
    if not marker.exists():
        return []
    return list(json.loads(marker.read_text(encoding="utf-8")).get(
        "backfill", []))


def load(path: Path = None, folder: Path = None) -> Optional[Mapping]:
    folder = Path(folder) if folder else ROOT / FOLDER
    if path is None:
        names = [n for n in released(folder) if (folder / n).exists()]
        if not names:
            return None
        path = folder / names[-1]
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _pct(share: float) -> str:
    return "{:.1f}%".format(100 * share)


def _n(number: int) -> str:
    return "{:,}".format(number)


def _month(text: str) -> str:
    return dt.date(int(text[:4]), int(text[5:]), 1).strftime("%B %Y")


def article_url() -> str:
    return "{}/{}".format(posts.site(), PAGE)


def facts(result: Mapping) -> Mapping:
    """The numbers a text is built from, after checking they add up."""
    months = [m for m in result["months"] if m["status"] == "counted"]
    if not months:
        raise Inconsistent("no month was counted")
    check = result.get("source_check") or {}
    if check.get("status") != "agrees":
        raise Inconsistent("the source check did not agree with the venue")
    rows = []
    for m in months:
        verdicts = m["verdicts"]
        if sum(verdicts.values()) != m["read_end_to_end"]:
            raise Inconsistent("{}: verdicts do not add up".format(m["month"]))
        if m["readable"] != m["read_end_to_end"] + m["not_read"]:
            raise Inconsistent("{}: readable does not add up".format(m["month"]))
        if m["wallets_seen"] != m["below_floor"] + m["set_aside"] + m["readable"]:
            raise Inconsistent("{}: wallets do not add up".format(m["month"]))
        passed = int(verdicts.get("proven", 0))
        rows.append({"month": m["month"], "label": _month(m["month"]),
                     "seen": m["wallets_seen"], "readable": m["readable"],
                     "read": m["read_end_to_end"], "passed": passed,
                     "share": passed / m["read_end_to_end"],
                     "median_trades": m.get("trades_median")})
    read = sum(r["read"] for r in rows)
    passed = sum(r["passed"] for r in rows)
    best = max(rows, key=lambda r: r["share"])
    worst = min(rows, key=lambda r: r["share"])
    pooled = result["pooled"]
    if pooled["reading"] not in READING:
        raise Inconsistent("unknown reading")
    pool = {"reading": pooled["reading"], "passers": pooled["passers"],
            "again": pooled["passers_again"], "others": pooled["others"],
            "others_passed": pooled["others_passed"]}
    if pooled["reading"] != "too_few":
        pool.update({
            "a": _pct(pooled["passers_again"] / pooled["passers"]),
            "a_low": _pct(pooled["a_low"]), "a_high": _pct(pooled["a_high"]),
            "b": _pct(pooled["others_passed"] / pooled["others"]),
            "b_low": _pct(pooled["b_low"]), "b_high": _pct(pooled["b_high"])})
    bench = coinflip.load()
    luck = None
    if bench is not None:
        k = coinflip.facts(bench)["kinds"]
        shares = [float(k[n]["share"].rstrip("%")) for n in coinflip.LUCK_ONLY
                  if k[n]["ungraded"] != coinflip.facts(bench)["each"]]
        luck = "{:.1f}% to {:.1f}%".format(min(shares), max(shares))
    return {
        "rows": rows, "n_months": len(rows), "first": rows[0]["label"],
        "last": rows[-1]["label"], "read": read, "passed": passed,
        "share": _pct(passed / read),
        "best": best, "worst": worst, "pooled": pool, "pairs": len(result["pairs"]),
        "luck": luck, "check": check,
        "wallets_last": rows[-1]["seen"], "readable_last": rows[-1]["readable"],
    }


def _pairs_sentence(f: Mapping) -> str:
    p = f["pooled"]
    if p["reading"] == "too_few":
        return "Too few wallets passed to say whether passing repeats."
    return ("Of the {pa} wallets that passed one month and were read the next, "
            "{again} ({a}) passed again. Of the {po} that did not pass, "
            "{op} ({b}) did.").format(
                pa=_n(p["passers"]), again=_n(p["again"]), a=p["a"],
                po=_n(p["others"]), op=_n(p["others_passed"]), b=p["b"])


def _reading_line(f: Mapping) -> str:
    p = f["pooled"]
    what = READING[p["reading"]]
    if what is None:
        return "Too few wallets passed to say."
    return "Wallets that passed one month {}.".format(what)


def new_month(f: Mapping) -> Mapping:
    """What one more month added, from the running result (its last two rows)."""
    last, before = f["rows"][-1], f["rows"][-2] if len(f["rows"]) > 1 else None
    return {"label": last["label"], "read": last["read"], "passed": last["passed"],
            "share": _pct(last["share"]),
            "before": None if before is None else before["label"],
            "before_share": None if before is None else _pct(before["share"])}


def _lead(new: Mapping) -> str:
    """One sentence on the month that was added."""
    line = "{}: {} wallet-months were read and {} ({}) passed".format(
        new["label"], _n(new["read"]), _n(new["passed"]), new["share"])
    if new["before"]:
        line += "; {}, read again: {}".format(new["before"], new["before_share"])
    return line + "."


def bluesky(f: Mapping, new: Mapping = None) -> str:
    p = f["pooled"]
    if new is not None:
        tail = ("Pass one month, pass the next: {a} vs {b} for the rest.".format(
            a=p["a"], b=p["b"]) if p["reading"] != "too_few" else
            "Too few passers to say if it repeats.")
        return ("Hyperliquid, one more month: {label} added. {share} of its "
                "wallet-months passed the luck check. All {n} months, {first} "
                "to {last}: {total} passed. {tail}\n\n"
                "Data: Hyperliquid via Hydromancer, no funding.\n\n"
                "Full article · Code").format(
                    label=new["label"], share=new["share"], n=f["n_months"],
                    first=f["first"], last=f["last"], total=f["share"],
                    tail=tail)
    if p["reading"] == "too_few":
        tail = "Too few passers to say if it repeats."
    else:
        tail = "Pass one month, pass the next: {a} vs {b} for the rest.".format(
            a=p["a"], b=p["b"])
    return ("Every Hyperliquid wallet with 50+ trades a month, {first} to "
            "{last}, through the same luck check: {share} passed. {tail}\n\n"
            "Data: Hyperliquid via Hydromancer, no funding.\n\n"
            "Full article · Code").format(
                first=f["first"], last=f["last"], share=f["share"], tail=tail)


def mastodon(f: Mapping, link: str, new: Mapping = None) -> str:
    if new is not None:
        return ("Hyperliquid, one more month. {lead}\n\n"
                "All {n} months, {first} to {last}: {total} passed. "
                "{pairs}\n\n"
                "Data: Hyperliquid via Hydromancer (CC BY 4.0), no funding.\n\n"
                "Full article: {link}\nCode: {repo}\n\n"
                "#OpenData #Statistics").format(
                    lead=_lead(new), n=f["n_months"],
                    first=f["first"], last=f["last"], total=f["share"],
                    pairs=_short_pairs(f), link=link,
                    repo=posts.REPO)
    return ("Every Hyperliquid wallet with 50+ trades in a month, {first} to "
            "{last}: {n} wallet-months through the same luck check, "
            "{share} passed.\n\n{pairs}\n\n"
            "Data: Hyperliquid via Hydromancer (CC BY 4.0), no funding.\n\n"
            "Full article: {link}\nCode: {repo}\n\n#OpenData #Statistics").format(
                first=f["first"], last=f["last"], n=_n(f["read"]),
                share=f["share"], pairs=_short_pairs(f), link=link,
                repo=posts.REPO)


def _short_pairs(f: Mapping) -> str:
    p = f["pooled"]
    if p["reading"] == "too_few":
        return "Too few passers to say if it repeats."
    return "Passed one month, passed the next: {a} vs {b} for the rest.".format(
        a=p["a"], b=p["b"])


def telegram(f: Mapping, link: str, new: Mapping = None) -> str:
    p = f["pooled"]
    head = ("Every wallet on Hyperliquid, month by month." if new is None else
            "Every wallet on Hyperliquid, one more month: {}.\n\n{}".format(
                new["label"], _lead(new)))
    luck = ("" if f["luck"] is None else
            " For comparison, records made by pure chance passed {} of the "
            "time in our simulated test; that is a reference, not a test of "
            "these wallets.".format(f["luck"]))
    return (
        "{head}\n\n"
        "From {first} to {last} ({months} months) we put every wallet that "
        "made at least 50 perpetual trades in a month through the same "
        "inspection as the weekly directory: one wallet-month at a time, at "
        "zero spread and without funding. {n} wallet-months were read from "
        "start to finish. {passed} ({share}) passed.{luck}\n\n"
        "Does passing repeat? {pairs} {reading}\n\n"
        "How to read it. A pass is the most generous reading we have, not a "
        "profit: zero spread helps anyone who earns the spread, and funding "
        "is left out because this archive has none. Only wallets active in "
        "both months are in the repeat test. {variation} Nobody is named and "
        "no wallet is singled out; these are counts of the whole "
        "population.\n\n"
        "{source}\n"
        "Full Article (Method, every month and data): {link}\n\n"
        "Code, and the plan written before it: {repo}").format(
            first=f["first"], last=f["last"], months=f["n_months"],
            n=_n(f["read"]), passed=_n(f["passed"]), share=f["share"],
            luck=luck, pairs=_pairs_sentence(f), reading=_reading_line(f),
            source=SOURCE, link=link, repo=posts.REPO, variation=VARIATION,
            head=head)


def _table_md(f: Mapping) -> str:
    return "".join("| {} | {} | {} | {} | {} |\n".format(
        r["label"], _n(r["seen"]), _n(r["read"]), _n(r["passed"]),
        _pct(r["share"])) for r in f["rows"])


def devto(f: Mapping, link: str, new: Mapping = None) -> Tuple[str, str]:
    title = ("Every Hyperliquid wallet, month by month: {share} passed a luck "
             "check").format(share=f["share"])
    if new is not None:
        title = ("Every Hyperliquid wallet, through {last}: {share} passed a "
                 "luck check").format(last=f["last"], share=f["share"])
    intro = ("" if new is None else
             "**One more month: {}** {}\n\n".format(new["label"], _lead(new)))
    luck = ("" if f["luck"] is None else
            "\n\nFor comparison, in our simulated test, records made by pure "
            "chance passed {} of the time. That is a reference for what luck "
            "alone does; these wallets are a different population.".format(
                f["luck"]))
    body = intro + (
        "The weekly directory looks at 25 wallets at a time. This looks at "
        "all of them: every wallet that made at least 50 perpetual trades in "
        "a calendar month on Hyperliquid, from {first} to {last}.\n\n"
        "## What we did\n\n"
        "Each wallet-month goes through the same inspection as the weekly "
        "directory, at zero spread and with one version tried, the most "
        "generous reading there is. Wallets with fewer than 50 trades in the "
        "month are not records and wallets with more than 100,000 are set "
        "aside for size, never for result. The plan was written before any of "
        "it was run.\n\n"
        "## How many pass\n\n"
        "{n} wallet-months were read from start to finish and {passed} "
        "({share}) passed. The same wallet can appear in several months, so "
        "this is a count of wallet-months, not of different wallets. The "
        "month with the highest share was {best_month} ({best}); the lowest "
        "was {worst_month} ({worst}).{luck}\n\n"
        "| Month | Wallets that traded | Read | Passed | Share |\n"
        "|---|---|---|---|---|\n{table}\n"
        "## Does passing repeat?\n\n"
        "{pairs} {reading} "
        "This uses only pairs of months that do not overlap, so no "
        "wallet-month is counted twice.\n\n"
        "## How to read it\n\n"
        "A pass is an upper bound, not a profit. Zero spread favours anyone "
        "who earns the spread, such as market makers, and funding is left "
        "out because this archive holds fills, not funding, so neither count "
        "is a firm bound. Only wallets active in both months are in the "
        "repeat test, so it says nothing about wallets that stopped. A month "
        "is a short record. And a wallet that keeps passing may do so because "
        "of how it trades, not because it is skilled. {variation}\n\n"
        "Nobody is named, no wallet is singled out, and no address is kept: "
        "these are counts of a whole population.\n\n"
        "## Check it yourself\n\n"
        "- The article, with the method and every number: {link}\n"
        "- The plan, written before the code: {repo}/blob/main/{plan}\n"
        "- The code and the counts: {repo}\n\n"
        "{source}\n").format(
            first=f["first"], last=f["last"], n=_n(f["read"]),
            passed=_n(f["passed"]), share=f["share"],
            best_month=f["best"]["label"],
            best=_pct(f["best"]["share"]), worst_month=f["worst"]["label"],
            worst=_pct(f["worst"]["share"]), luck=luck, table=_table_md(f),
            pairs=_pairs_sentence(f), reading=_reading_line(f), link=link,
            repo=posts.REPO, plan=PLAN_DOC, source=SOURCE, variation=VARIATION)
    return title, body


def texts(result: Mapping, new: bool = False) -> Mapping:
    f = facts(result)
    link = article_url()
    n = new_month(f) if new else None
    return {"bluesky": bluesky(f, n), "mastodon": mastodon(f, link, n),
            "telegram": telegram(f, link, n), "devto": devto(f, link, n),
            "facts": f}


def monthly_files(folder: Path = None) -> List[str]:
    """The monthly counts kept after the first backfill, oldest first. A month
    is shown only once the first backfill has been released by the owner."""
    folder = Path(folder) if folder else ROOT / FOLDER
    first = load(folder=folder)
    if first is None:
        return []
    after = first["months"][-1]["month"]
    out = []
    for path in sorted(folder.glob("monthly-*.json")):
        body = json.loads(path.read_text(encoding="utf-8"))
        if body["months"][-1]["month"] > after:
            out.append(path.name)
    return out


def merged(names: List[str], folder: Path = None) -> Mapping:
    """The backfill and the monthly counts as one running result. A month read
    twice keeps its later reading; the source check is the latest one."""
    from analysis.directory import bulk
    folder = Path(folder) if folder else ROOT / FOLDER
    parts = [load(folder=folder)] + [
        json.loads((folder / n).read_text(encoding="utf-8")) for n in names]
    return bulk.assemble(parts, parts[-1].get("source_check"))


class Edition:
    """One month's words, in the shape `publish_study` says."""

    MARKER = MARKER

    def __init__(self, result: Mapping):
        self.result = result
        self.last = result["months"][-1]["month"]
        self.ID = "{}-{}".format(ID, self.last)

    def article_url(self) -> str:
        return article_url()

    def texts(self, result: Mapping = None) -> Mapping:
        return texts(self.result, new=True)

    def make_charts(self, base: Path = None, force: bool = False):
        return make_charts(self.result, base, force, self.ID)

    def images(self, result: Mapping = None, base: Path = None):
        return images(self.result, base, self.ID)

    def cover_url(self) -> str:
        return "{}data/directory/charts/{}/monthly.png".format(posts.RAW, self.ID)


def editions(folder: Path = None) -> List[Edition]:
    """The months to say after the first edition, oldest first: each is the
    running result through that month. A month whose last month could not be
    counted (the archive missed it) is not said."""
    names = monthly_files(folder)
    out = []
    for i in range(len(names)):
        result = merged(names[:i + 1], folder)
        if result["months"][-1]["status"] == "counted":
            out.append(Edition(result))
    return out


def latest(folder: Path = None) -> Optional[Mapping]:
    """What the page shows: the running result through the newest month."""
    first = load(folder=folder)
    if first is None:
        return None
    found = editions(folder)
    return found[-1].result if found else first


def page(result: Mapping, held: Mapping = None) -> str:
    f = facts(result)
    esc = html.escape
    said = ""
    if held:
        groups = [("First edition", ID)] + [
            (_month(e.last), e.ID) for e in editions()]
        parts = []
        for label, one in groups:
            urls = links.urls(held, one)
            if urls:
                parts.append("<li>{}<ul>{}</ul></li>".format(esc(label), "".join(
                    '<li><a href="{}">{}</a></li>'.format(esc(u), esc(n.title()))
                    for n, u in urls.items())))
        if parts:
            said = "<h2>Where it was said</h2><ul>{}</ul>".format("".join(parts))
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>"
        .format(esc(r["label"]), _n(r["seen"]), _n(r["read"]), _n(r["passed"]),
                _pct(r["share"])) for r in f["rows"])
    luck = ("" if f["luck"] is None else
            "<p>For comparison: in the simulated test, records made by pure "
            "chance passed {} of the time. That is a reference for what luck "
            "alone does, not a test of these wallets, which are a different "
            "population.</p>".format(esc(f["luck"])))
    record = esc(json.dumps(result, indent=1, sort_keys=True))
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
<p class="note"><a href="../directory.html">The directory</a></p>
<h1>{title}</h1>
<p>{source}</p>

<h2>The answer</h2>
{pictures}
<p>From {first} to {last}, {n} wallet-months were read from start to finish and
<b>{passed} ({share})</b> passed the inspection at zero spread. The same wallet
can appear in several months, so these are wallet-months, not different
wallets.</p>
{luck}
<p><b>Does passing repeat?</b> {pairs} {reading}</p>

<h2>Every month</h2>
<table>
<tr><th>Month</th><th>Wallets that traded</th><th>Read</th><th>Passed</th><th>Share</th></tr>
{rows}
</table>

<h2>What was done</h2>
<p>Every wallet with at least 50 perpetual trades in a calendar month is one
record. Wallets with more than 100,000 trades in the month are set aside, for
size and never for result. Each record goes through the same inspection as the
weekly directory, with a zero spread and one version tried. The repeat test
takes the wallets read in two months in a row, splits them by whether they
passed in the first, and compares how many of each group pass in the second;
the pooled figure uses only pairs of months that do not overlap. The sentence
that is published is chosen by a rule written before the run.</p>

<h2>What this does not say</h2>
<ul>
<li>That a pass is a profit. Zero spread favours anyone who earns the spread,
and funding is left out because this archive holds fills only, so neither count
is a firm bound.</li>
<li>That a wallet that keeps passing is skilled: it may trade in a way the
inspection is kind to.</li>
<li>Anything about wallets that stopped trading between two months, or that
made fewer than 50 trades in one of them.</li>
<li>Anything about one wallet. None is named, ranked or kept.</li>
<li>Exact counts. {variation}</li>
</ul>

<h2>Check it yourself</h2>
<p>The plan: <a href="{repo}/blob/main/{plan}">the pre-registration</a>. The
result exactly as kept, counts and nothing finer:</p>
<pre>{record}</pre>
{said}
</body></html>
""".format(title=esc(TITLE), style=render.STYLE, source=esc(SOURCE),
           first=f["first"], last=f["last"], n=_n(f["read"]),
           passed=_n(f["passed"]), share=f["share"],
           luck=luck, pairs=esc(_pairs_sentence(f)),
           reading=esc(_reading_line(f)), rows=rows, repo=posts.REPO,
           plan=PLAN_DOC, record=record, said=said, variation=esc(VARIATION),
           pictures=_pictures(f, result))


def chart_folder(base: Path = None, name: str = ID) -> Path:
    return (charts.CHARTS if base is None else Path(base)) / name


def make_charts(result: Mapping, base: Path = None, force: bool = False,
                name: str = ID):
    """Draw the study's charts if they are not there yet; never redraw."""
    f = facts(result)
    folder = chart_folder(base, name)
    made = {name: folder / (name + ".png") for name in CHARTS}
    if force or not made["monthly"].exists():
        studycharts.draw_monthly(f["rows"], made["monthly"], read=f["read"],
                                 passed=f["passed"])
    if force or not made["repeat"].exists():
        studycharts.draw_repeat(result["pooled"], made["repeat"],
                                first=f["first"], last=f["last"])
    for one in made.values():
        charts.check_image(one)
    return made


def alt(name: str, f: Mapping, result: Mapping) -> str:
    if name == "monthly":
        return ("Bar chart: share of Hyperliquid wallet-months that passed the "
                "luck check, {} to {}: {}.".format(
                    f["first"], f["last"], "; ".join(
                        "{} {}".format(r["label"], _pct(r["share"]))
                        for r in f["rows"])))
    p = f["pooled"]
    return ("Bar chart: of wallets read in two months in a row, {} of those "
            "that passed the first month passed again, against {} of those "
            "that did not.".format(p.get("a", "?"), p.get("b", "?")))


def images(result: Mapping, base: Path = None,
           name: str = ID) -> List[Tuple[str, bytes, str]]:
    f = facts(result)
    made = make_charts(result, base, name=name)
    return [(name, made[name].read_bytes(), alt(name, f, result))
            for name in CHARTS]


def cover_url() -> str:
    return "{}data/directory/charts/{}/monthly.png".format(posts.RAW, ID)


def _pictures(f: Mapping, result: Mapping = None, name: str = None) -> str:
    result = latest() if result is None else result
    esc = html.escape
    name = name or "{}-{}".format(ID, result["months"][-1]["month"])
    if not (chart_folder(name=name) / "monthly.png").exists():
        name = ID                     # the first edition's charts
    return "".join('<p><img src="../charts/{}/{}.png" alt="{}" width="100%">'
                   '</p>'.format(name, one, esc(alt(one, f, result)))
                   for one in CHARTS if (chart_folder(name=name)
                                         / (one + ".png")).exists())


def write(into: Path, held: Mapping = None) -> List[Path]:
    result = latest()
    if result is None:
        return []
    held = links.load() if held is None else held
    target = Path(into) / PAGE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page(result, held), encoding="utf-8")
    # the site build draws nothing (it has no matplotlib); it copies the charts
    # that the run kept in the repository
    for folder in sorted(charts.CHARTS.glob(ID + "*")):
        out = Path(into) / "charts" / folder.name
        out.mkdir(parents=True, exist_ok=True)
        for one in folder.glob("*.png"):
            (out / one.name).write_bytes(one.read_bytes())
    return [target]


def main(argv=None) -> int:
    """Draw the charts of the first edition and of every month after it."""
    first = load()
    if first is None:
        print("the first backfill has not been released; no chart drawn")
        return 0
    make_charts(first)
    for edition in editions():
        existed = (chart_folder(name=edition.ID) / "monthly.png").exists()
        edition.make_charts()
        print("{}: {}".format(edition.ID, "kept" if existed else "drawn"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
