"""Two charts per run, drawn from the run's entry and nothing else.

    python -m analysis.directory.charts      # make the ones that are missing

The numbers on a chart are the numbers in the entry, because the chart is
drawn from the entry. A chart that has been made is never redrawn: a run is
one look, and the picture of it does not change when the method of drawing
does. Each chart travels alone -- it is attached to posts -- so it carries its
own title, its own sample size and its own assumptions, and `alt_*` gives the
same chart in words for anyone who cannot see it.

Honest by construction: bars start at zero, a bar of zero is still drawn and
labelled, there is one hue and one axis, and the title says what the chart
finds rather than what it is.

matplotlib is needed here and nowhere else in the directory, so the module
imports it when a chart is drawn, not before.
"""
import datetime as dt
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

from analysis.directory import entries, words

ROOT = Path(__file__).resolve().parents[2]
CHARTS = ROOT / "data" / "directory" / "charts"

#: Bluesky refuses images much over 1 MB; a flat chart is a tenth of that.
MAX_BYTES = 900_000
SIZE_PX = (1200, 675)

BRAND = "QOIROT"
SURFACE, INK, SOFT, RULE, BLUE = ("#ffffff", "#191919", "#666666", "#e3e3e3",
                                  "#257de0")
NAMES = ("stages", "trend")


def folder(run_id: str, base: Path = None) -> Path:
    return (CHARTS if base is None else Path(base)) / run_id


def paths(run_id: str, base: Path = None) -> Dict[str, Path]:
    return {name: folder(run_id, base) / "{}.png".format(name)
            for name in NAMES}


def _day(entry: Mapping) -> str:
    return dt.datetime.fromisoformat(entry["opened_at"]).strftime("%-d %b %Y")


# --- the numbers a chart is drawn from --------------------------------------


def stage_counts(entry: Mapping) -> List[Tuple[str, str, int]]:
    """(key, plain label, count), in the order a record passes through. A stage
    the pipeline reported that the page has no words for is shown as its own
    bar, so the bars always add up to the records read."""
    held = entry.get("stages") or {}
    out = [(key, label, int(held.get(key, 0)))
           for key, label, _ in words.STAGES]
    other = entry["read_end_to_end"] - sum(count for _, _, count in out)
    if other > 0:
        out.append(("other", "Another stage", other))
    return out


def headline(entry: Mapping) -> str:
    read = entry["read_end_to_end"]
    verdicts = entry.get("verdicts") or {}
    failed, cleared = verdicts.get("not_proven", 0), verdicts.get("proven", 0)
    if cleared == 0:
        return "None of {} public records passed the inspection".format(read)
    return "{} of {} public records did not pass; {} did".format(
        failed, read, cleared)


def _of(source: str, runs: Sequence[Mapping]) -> List[Mapping]:
    """The runs of one venue. A series never mixes two venues."""
    return [one for one in runs if one.get("source") == source]


def trend_points(runs: Sequence[Mapping], upto: Mapping = None,
                 source: str = None) -> List[Tuple[str, str, int, int]]:
    """(label, when, read, cleared): the first look (for the venue that had
    one), then each published run of that venue up to and including `upto`,
    oldest first, the last eleven of them."""
    source = source or (upto or {}).get("source") or "hyperliquid"
    points = []
    if words.SOURCES[source]["first_look"]:
        points.append((words.FIRST_LOOK["label"], words.FIRST_LOOK["when"],
                       words.FIRST_LOOK["read"], words.FIRST_LOOK["cleared"]))
    held = [one for one in sorted(_of(source, runs),
                                  key=lambda one: one["opened_at"])
            if one["status"] == entries.PUBLISHED
            and one["read_end_to_end"] > 0
            and (upto is None or one["opened_at"] <= upto["opened_at"])]
    for one in held[-11:]:
        day = dt.datetime.fromisoformat(one["opened_at"])
        points.append(("Run", day.strftime("%-d %b"), one["read_end_to_end"],
                       (one.get("verdicts") or {}).get("proven", 0)))
    return points


def running_total(entry: Mapping, runs: Sequence[Mapping]) -> Tuple[int, int, int]:
    """(samples, records read, records that passed): the first look and every
    published run up to and including `entry`. The samples are different draws
    and no address is kept, so a wallet seen twice is counted twice."""
    first = words.SOURCES[entry["source"]]["first_look"]
    samples = 1 if first else 0
    read = words.FIRST_LOOK["read"] if first else 0
    cleared = words.FIRST_LOOK["cleared"] if first else 0
    for one in sorted(_of(entry["source"], runs),
                      key=lambda one: one["opened_at"]):
        if (one["status"] == entries.PUBLISHED and one["read_end_to_end"] > 0
                and one["opened_at"] <= entry["opened_at"]):
            samples += 1
            read += one["read_end_to_end"]
            cleared += (one.get("verdicts") or {}).get("proven", 0)
    return samples, read, cleared


def alt_stages(entry: Mapping) -> str:
    parts = ["{}: {}".format(label, count)
             for _, label, count in stage_counts(entry)]
    return ("Horizontal bar chart. {}. Where {} public records stopped in the "
            "inspection, {}. Assumptions: {}; the count of records that "
            "passed is an upper bound. Nobody is named.").format(
                headline(entry), entry["read_end_to_end"], "; ".join(parts),
                words.KIND_ASSUMPTIONS)


def alt_trend(points: Sequence[Tuple[str, str, int, int]]) -> str:
    parts = ["{} {}: {} of {}".format(label, when, cleared, read)
             for label, when, read, cleared in points]
    return ("Column chart of the share of records that passed the inspection, "
            "run by run. {}. Each column is a different sample.").format(
                "; ".join(parts))


# --- drawing -----------------------------------------------------------------


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def _frame(plt, title: str, subtitle: str, foot1: str, foot2: str):
    figure = plt.figure(figsize=(SIZE_PX[0] / 100, SIZE_PX[1] / 100), dpi=100,
                        facecolor=SURFACE)
    figure.text(0.04, 0.925, title, size=29, weight="bold", color=INK,
                va="center")
    figure.text(0.04, 0.855, subtitle, size=17, color=SOFT, va="center")
    figure.text(0.04, 0.105, foot1, size=14.5, color=SOFT, va="center")
    figure.text(0.04, 0.062, foot2, size=14.5, color=SOFT, va="center")
    figure.text(0.96, 0.022, BRAND, size=13, color=SOFT,
                va="center", ha="right")
    return figure


def fit(figure, text, right: float = 0.97, left: float = 0.02, floor: float = 11.0) -> None:
    """Shrink one text until it lies inside [left, right] of the picture's width, whatever font the machine has
    (the GitHub runner's is wider than ours, which once let a title run into the FORECAST pill)."""
    width = figure.get_figwidth() * figure.dpi
    renderer = figure.canvas.get_renderer()
    while text.get_size() > floor:
        box = text.get_window_extent(renderer)
        if box.x1 / width <= right and box.x0 / width >= left:
            return
        text.set_size(text.get_size() - 0.5)


def _save(figure, target: Path) -> None:
    for one in figure.texts:                  # nothing may run off the picture, in any font
        fit(figure, one)
    target.parent.mkdir(parents=True, exist_ok=True)
    # No software name or timestamp in the file: the same entry draws the same
    # bytes, which a test can rely on.
    figure.savefig(str(target), format="png", dpi=100, facecolor=SURFACE,
                   metadata={"Software": None})
    _plt().close(figure)


def draw_stages(entry: Mapping, target: Path) -> Path:
    plt = _plt()
    rows = stage_counts(entry)
    read = entry["read_end_to_end"]
    figure = _frame(
        plt, headline(entry),
        "Where each of the {} records stopped, {}".format(read, _day(entry)),
        words.source(entry)["chart_foot"].format(
            taken=entry["taken"], thin=entry["dropped_thin"]),
        "Assumptions: {}, so \"passed\" is a kind upper bound. Nobody is "
        "named.".format(words.KIND_ASSUMPTIONS))
    axes = figure.add_axes([0.36, 0.20, 0.58, 0.55], facecolor=SURFACE)
    top = max(read, 1)
    for place, (_, label, count) in enumerate(rows):
        if count:
            axes.barh(place, count, height=0.5, color=BLUE)
        else:
            axes.plot([0, 0], [place - 0.25, place + 0.25], color=BLUE, lw=4,
                      solid_capstyle="butt")
        axes.text(count + top * 0.015, place, str(count), va="center",
                  size=22, weight="bold", color=INK)
    axes.set_yticks(range(len(rows)))
    axes.set_yticklabels([label for _, label, _ in rows], size=18, color=INK)
    axes.set_ylim(len(rows) - 0.4, -0.6)
    axes.set_xlim(0, top * 1.12)
    axes.set_xticks([])
    axes.tick_params(axis="y", length=0, pad=12)
    for side in ("top", "right", "bottom"):
        axes.spines[side].set_visible(False)
    axes.spines["left"].set_color(RULE)
    _save(figure, target)
    return target


def draw_trend(points: Sequence[Tuple[str, str, int, int]],
               target: Path, source: str = "hyperliquid") -> Path:
    plt = _plt()
    shares = [(cleared / read) if read else 0.0
              for _, _, read, cleared in points]
    # Four even steps from zero, each a round number, with room above the
    # tallest column for its label.
    step = next(one for one in (0.05, 0.10, 0.20, 0.25, 0.50, 1.0)
                if one * 4 >= max(shares) * 1.25)
    top = step * 4
    figure = _frame(
        plt, "How many pass the inspection, run by run",
        "Share of the records read that passed. Each column is a different "
        "sample, so small moves mean little.",
        words.SOURCES[source]["trend_foot"],
        "Assumptions: {}, so \"passed\" is a kind upper bound. Nobody is "
        "named.".format(words.KIND_ASSUMPTIONS))
    axes = figure.add_axes([0.09, 0.25, 0.87, 0.50], facecolor=SURFACE)
    places = list(range(len(points)))
    width = 0.55
    for place, (share, point) in zip(places, zip(shares, points)):
        _, _, read, cleared = point
        if share > 0:
            axes.bar(place, share, width=width, color=BLUE)
        else:
            axes.plot([place - width / 2, place + width / 2], [0, 0],
                      color=BLUE, lw=5, solid_capstyle="butt")
        axes.text(place, share + top * 0.025, "{} of {}".format(cleared, read),
                  ha="center", va="bottom", size=19, weight="bold", color=INK)
    axes.set_xticks(places)
    axes.set_xticklabels(["{}\n{}".format(label, when)
                          for label, when, _, _ in points], size=16,
                         color=INK)
    ticks = [step * number for number in range(5)]
    axes.set_yticks(ticks)
    axes.set_yticklabels(["{:.0f}%".format(100 * tick) for tick in ticks],
                         size=15, color=SOFT)
    axes.set_ylim(0, top)
    axes.set_xlim(-0.6, len(points) - 0.4)
    axes.grid(axis="y", color=RULE, lw=1)
    axes.set_axisbelow(True)
    axes.tick_params(length=0, pad=8)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(RULE)
    _save(figure, target)
    return target


# --- checks and the run ------------------------------------------------------


def check_image(path: Path) -> None:
    """A chart that may be sent: a PNG, the size it was drawn at, small."""
    data = Path(path).read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("{} is not a PNG".format(path))
    if len(data) > MAX_BYTES:
        raise ValueError("{} is {} bytes; the limit is {}".format(
            path, len(data), MAX_BYTES))
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    if (width, height) != SIZE_PX:
        raise ValueError("{} is {}x{}, not {}x{}".format(
            path, width, height, *SIZE_PX))


def make(entry: Mapping, runs: Sequence[Mapping], base: Path = None,
         force: bool = False) -> Dict[str, Path]:
    """Draw this run's two charts if they are not there yet."""
    made = paths(entry["id"], base)
    if force or not made["stages"].exists():
        draw_stages(entry, made["stages"])
    if force or not made["trend"].exists():
        draw_trend(trend_points(list(runs) + [entry]
                                if entry not in runs else runs, upto=entry),
                   made["trend"], entry["source"])
    for one in made.values():
        check_image(one)
    return made


def main() -> int:
    runs = entries.load()
    for entry in runs:
        if entry["status"] != entries.PUBLISHED or entry["read_end_to_end"] < 1:
            continue
        existed = all(one.exists() for one in paths(entry["id"]).values())
        make(entry, runs)
        print("{}: {}".format(entry["id"], "kept" if existed else "drawn"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
