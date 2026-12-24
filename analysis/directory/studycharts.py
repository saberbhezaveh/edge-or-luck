"""Charts for the studies that are kept running: drawn from the counts and
nothing else, in the same frame as the weekly charts (`charts.py`).

    python -m analysis.directory.studycharts      # draw the ones that are missing

A chart that has been drawn is never redrawn, and each one carries its own
title, its sample size and what it does not say, because it travels alone
(attached to posts). Honest by construction: one hue, axes that start at zero,
the 95% range drawn, and a bin the rule did not call is drawn hollow.
"""
from pathlib import Path
from typing import Mapping, Sequence

from analysis.directory import charts as C

BLUE, INK, SOFT, RULE, SURFACE = C.BLUE, C.INK, C.SOFT, C.RULE, C.SURFACE


def _bare(axes, left: bool = True) -> None:
    for side in ("top", "right"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(RULE)
    axes.spines["left"].set_color(RULE) if left else axes.spines[
        "left"].set_visible(False)
    axes.tick_params(length=0, pad=8)


def draw_reliability(tables: Mapping, target: Path, *, first: str, last: str,
                     markets: int) -> Path:
    """Price against how often Yes happened, at 1 day and at 7 days."""
    plt = C._plt()
    figure = C._frame(
        plt, "When the price said X%, how often did Yes happen?",
        "{:,} resolved Polymarket markets, {} to {}. On the diagonal the "
        "price was right.".format(markets, first, last),
        "Dot: one of ten price bins. Bars: 95% range (Wilson). Ringed: a gap "
        "beyond chance. Hollow: under 30 markets.",
        "Yes/No markets of $10,000+. Not a measure of profit. Data: "
        "Polymarket's public APIs. Nobody is named.")
    for place, (key, name) in enumerate((("1", "1 day before close"),
                                         ("7", "7 days before close"))):
        table = tables[key]
        left = 0.095 + 0.47 * place
        axes = figure.add_axes([left, 0.25, 0.375, 0.50], facecolor=SURFACE)
        axes.plot([0, 100], [0, 100], color=RULE, lw=2, ls=(0, (5, 4)),
                  zorder=1)
        for one in table["bins"]:
            if not one.get("n"):
                continue
            x, y = 100 * one["mean_price"], 100 * one["share"]
            axes.plot([x, x], [100 * one["low"], 100 * one["high"]], color=BLUE,
                      lw=2.5, alpha=0.55, zorder=2, solid_capstyle="butt")
            full = one["reading"] != "too_few"
            axes.scatter([x], [y], s=95, zorder=3,
                         facecolor=BLUE if full else SURFACE, edgecolor=BLUE,
                         linewidth=2.5)
            if one["reading"] in ("above", "below"):
                axes.scatter([x], [y], s=330, zorder=2.5, facecolor="none",
                             edgecolor=INK, linewidth=2)
        axes.set_xlim(-2, 102)
        axes.set_ylim(-2, 102)
        ticks = [0, 25, 50, 75, 100]
        axes.set_xticks(ticks)
        axes.set_yticks(ticks)
        axes.set_xticklabels(["{}%".format(t) for t in ticks], size=14,
                             color=SOFT)
        axes.set_yticklabels(["{}%".format(t) for t in ticks], size=14,
                             color=SOFT)
        axes.set_xlabel("Average price in the bin", size=14, color=SOFT)
        axes.set_ylabel("How often Yes happened", size=14, color=SOFT)
        axes.grid(color=RULE, lw=0.8, alpha=0.6)
        axes.set_axisbelow(True)
        _bare(axes)
        axes.set_title("{} · {:,} markets · Brier {:.3f}".format(
            name.replace(" before close", " before"), table["markets"],
            table["brier"]), size=15, color=INK,
            loc="left", pad=12, weight="bold")
    C._save(figure, target)
    return target


def draw_monthly(rows: Sequence[Mapping], target: Path, *, read: int,
                 passed: int) -> Path:
    """The share of wallet-months that passed, month by month."""
    plt = C._plt()
    figure = C._frame(
        plt, "Share of Hyperliquid wallets that pass, by month",
        "Share of wallet-months with 50+ trades that passed. {:,} read, {:,} "
        "passed ({:.1f}%).".format(read, passed, 100 * passed / read),
        "Data: Hyperliquid's public fills via Hydromancer (CC BY 4.0). No "
        "funding. Zero spread, one idea tried.",
        "A pass is a kind upper bound, not a profit. Repeat runs of one month "
        "moved about 1%. Nobody is named.")
    axes = figure.add_axes([0.07, 0.25, 0.90, 0.50], facecolor=SURFACE)
    shares = [r["share"] for r in rows]
    step = next(one for one in (0.01, 0.02, 0.025, 0.05, 0.10)
                if one * 4 >= max(shares) * 1.25)
    top = step * 4
    for place, r in enumerate(rows):
        axes.bar(place, r["share"], width=0.62, color=BLUE)
        axes.text(place, r["share"] + top * 0.02,
                  "{:.1f}".format(100 * r["share"]), ha="center", va="bottom",
                  size=14, weight="bold", color=INK)
    axes.set_xticks(range(len(rows)))
    axes.set_xticklabels(
        ["{}\n{}".format(r["label"][:3], r["label"][-2:]) for r in rows],
        size=12, color=INK)
    ticks = [step * n for n in range(5)]
    axes.set_yticks(ticks)
    axes.set_yticklabels(["{:.1f}%".format(100 * t) for t in ticks], size=14,
                         color=SOFT)
    axes.set_ylim(0, top)
    axes.set_xlim(-0.7, len(rows) - 0.3)
    axes.grid(axis="y", color=RULE, lw=1)
    axes.set_axisbelow(True)
    _bare(axes, left=False)
    C._save(figure, target)
    return target


def draw_repeat(pooled: Mapping, target: Path, *, first: str,
                last: str) -> Path:
    """Does passing repeat: two shares, each with its 95% range."""
    plt = C._plt()
    a = pooled["passers_again"] / pooled["passers"]
    b = pooled["others_passed"] / pooled["others"]
    figure = C._frame(
        plt, "Does passing repeat? {:.1f}% against {:.1f}%".format(
            100 * a, 100 * b),
        "Share of wallets that passed in the second of two months in a row. "
        "{} to {}.".format(first, last),
        "Bars: 95% range (Wilson). Data: Hyperliquid's public fills via "
        "Hydromancer (CC BY 4.0). No funding. Zero spread.",
        "Repeating is not proof of skill: a wallet may pass because of how it "
        "trades. Nobody is named.")
    axes = figure.add_axes([0.30, 0.25, 0.60, 0.50], facecolor=SURFACE)
    rows = [("Did not pass\nthe first month", b, pooled["b_low"],
             pooled["b_high"], pooled["others_passed"], pooled["others"]),
            ("Passed\nthe first month", a, pooled["a_low"], pooled["a_high"],
             pooled["passers_again"], pooled["passers"])]
    top = max(r[3] for r in rows) * 1.25
    for place, (label, share, low, high, k, n) in enumerate(rows):
        axes.barh(place, share, height=0.5, color=BLUE)
        axes.plot([low, high], [place, place], color=INK, lw=3,
                  solid_capstyle="butt", zorder=3)
        axes.text(high + top * 0.015, place,
                  "{:.1f}%  ({:,} of {:,})".format(100 * share, k, n),
                  va="center", size=19, weight="bold", color=INK)
    axes.set_yticks([0, 1])
    axes.set_yticklabels([r[0] for r in rows], size=18, color=INK)
    axes.set_xlim(0, top * 1.6)
    axes.set_xticks([])
    axes.tick_params(axis="y", length=0, pad=12)
    for side in ("top", "right", "bottom"):
        axes.spines[side].set_visible(False)
    axes.spines["left"].set_color(RULE)
    C._save(figure, target)
    return target


# --- the watch list -------------------------------------------------------------


def draw_watch_explainer(target: Path, *, noun: str, followed: int, tests: int,
                         scored: int, venue: str, out_of: int = 1000) -> Path:
    """How the list works, and what it holds today. Used until at least three
    Traders have a score; after that the ranking replaces it."""
    from analysis.directory import traders as book
    plt = C._plt()
    figure = C._frame(
        plt, "The watch list: passing once can be luck",
        "Followed: {}   Tests taken: {}   With a score: {}   ({})".format(
            followed, tests, scored, venue),
        "Pseudonyms only. No address, no money, nothing that finds a wallet.",
        "Not a list of the best traders: the more are followed, the likelier "
        "one passes several tests by luck alone. Not advice.")
    steps = ["1  A record passes the weekly inspection",
             "2  It joins the list under a pseudonym ({} N)".format(noun),
             "3  Every week it is tested again, on data that did "
             "not exist when it passed",
             "4  Its score says how sure we can be that "
             "passing was not luck"]
    left = figure.add_axes([0.04, 0.25, 0.46, 0.50])
    left.axis("off")
    texts = []
    axes = figure.add_axes([0.60, 0.30, 0.33, 0.42], facecolor=SURFACE)
    xs = list(range(1, 13))
    ys = [out_of * book.wilson_low(k, k) for k in xs]
    axes.plot(xs, ys, color=BLUE, lw=3, marker="o", ms=7)
    for k in (1, 5, 10):
        axes.annotate(str(int(round(ys[k - 1]))), (k, ys[k - 1]),
                      textcoords="offset points", xytext=(0, 12), size=16,
                      color=INK, ha="center", weight="bold")
    axes.set_ylim(0, out_of)
    axes.set_xticks([1, 5, 10])
    axes.set_yticks([0, 500, 1000])
    axes.set_xlabel("tests, all passed", size=15, color=SOFT)
    axes.set_title("The score of a record that never fails", size=15,
                   color=INK, pad=10)
    _bare(axes)
    for tick in axes.get_xticklabels() + axes.get_yticklabels():
        tick.set_size(15)
        tick.set_color(SOFT)
    _fit_steps(figure, left, axes, steps, texts)
    C._save(figure, target)
    return target


def _fit_steps(figure, left, plot, steps, texts, bold=(1, 3)) -> None:
    """Lay the steps out so that they fit, whatever their length.

    The steps are wrapped and sized, widest and largest first, and each is
    placed under the one before it from its measured height. The first layout
    that stays in the left column, clear of the plot, is kept. The sizes go
    down in steps, so there is always one small enough: a long noun, or a
    longer sentence tomorrow, makes the picture smaller, never an error and
    never a line under the plot."""
    import textwrap
    figure.canvas.draw()
    draw = figure.canvas.get_renderer()
    room = left.get_window_extent(draw)
    stop = plot.get_tightbbox(draw).x0 - 12
    sizes = [19, 18, 17, 16, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4]
    for size in sizes:
        for width in (52, 48, 44, 40, 36, 32, 28, 24, 20, 16):
            for old in texts:
                old.remove()
            del texts[:]
            for place, line in enumerate(steps):
                texts.append(left.text(
                    0, 1, "\n".join(textwrap.wrap(
                        line, width, subsequent_indent="    ")),
                    size=size, color=INK, va="top",
                    weight="bold" if place in bold else "normal"))
            figure.canvas.draw()
            heights = [t.get_window_extent(draw).height for t in texts]
            gap = size * 100 / 72 * 0.9
            if sum(heights) + gap * (len(texts) - 1) > room.height:
                continue
            top = room.y1
            for text, height in zip(texts, heights):
                y = (top - room.y0) / room.height
                text.set_position((0, y))
                top -= height + gap
            figure.canvas.draw()
            if all(t.get_window_extent(draw).x1 <= stop for t in texts):
                return
    # unreachable for any text of a sane length (the last layout is 4 pt);
    # whatever is left is kept as drawn, never raised


def draw_watch_ranking(target: Path, *, scores: Sequence[Mapping],
                       noun: str, followed: int, tests: int, venue: str,
                       out_of: int = 1000) -> Path:
    """The scored Traders, best first, by rank only (a short post names none)."""
    plt = C._plt()
    shown = list(scores)[:12]
    figure = C._frame(
        plt, "The watch list: scores so far",
        "Followed: {}   Tests taken: {}   With a score: {}   ({})".format(
            followed, tests, len(scores), venue),
        "Score out of {}: how sure we can be that passing was not luck. "
        "No address, no money.".format(out_of),
        "Not a list of the best traders: the more are followed, the likelier "
        "one passes several tests by luck alone. Not advice.")
    axes = figure.add_axes([0.20, 0.25, 0.70, 0.50], facecolor=SURFACE)
    for place, one in enumerate(shown):
        y = len(shown) - 1 - place
        axes.barh(y, one["score"], height=0.62, color=BLUE)
        axes.text(one["score"] + out_of * 0.012, y,
                  "{}   (passed {} of {})".format(
                      one["score"], one["passed"], one["taken"]),
                  va="center", size=16, color=INK, weight="bold")
    axes.set_yticks(range(len(shown)))
    axes.set_yticklabels(["#{}".format(len(shown) - i) for i in range(len(shown))],
                         size=17, color=INK)
    axes.set_xlim(0, out_of * 1.35)
    axes.set_xticks([])
    axes.tick_params(axis="y", length=0, pad=10)
    for side in ("top", "right", "bottom"):
        axes.spines[side].set_visible(False)
    axes.spines["left"].set_color(RULE)
    C._save(figure, target)
    return target


def draw_series_question(target: Path, *, headline: str, lines: Sequence[str],
                         options: Sequence[str], source: str) -> Path:
    """A question card for a series post: the question, the choices, nothing
    of the answer. Every line is wrapped and sized by measuring, so it fits."""
    import textwrap
    plt = C._plt()
    figure = C._frame(plt, "Guess first", "Answer on Thursday", source,
                      "Counts of markets, never people. Not advice.")
    box = figure.add_axes([0.04, 0.20, 0.92, 0.58])
    box.axis("off")
    figure.canvas.draw()
    draw = figure.canvas.get_renderer()
    room = box.get_window_extent(draw)
    body = list(textwrap.wrap(headline, 52)) + [""] + [
        w for line in lines for w in textwrap.wrap(line, 70)] + [""] + [
        "   " + o for o in options]
    text = None
    for size in range(30, 7, -1):
        if text is not None:
            text.remove()
        text = box.text(0, 1, "\n".join(body), size=size, color=INK, va="top",
                        linespacing=1.35)
        figure.canvas.draw()
        got = text.get_window_extent(draw)
        if got.height <= room.height and got.width <= room.width:
            break
    C._save(figure, target)
    return target


def draw_series_rates(target: Path, *, title: str, subtitle: str,
                      rows: Sequence[Mapping], rate_name: str, foot1: str,
                      foot2: str) -> Path:
    """One rate per topic with its 95% range, and the rate the prices implied
    as a tick. `rows`: group, n, rate, low, high, expected (all as fractions),
    pooled row first. Axes start at zero."""
    plt = C._plt()
    figure = C._frame(plt, title, subtitle,
                      "Dot: what happened. Bar: 95% range. Tick: what the "
                      "prices implied.", foot1 + " " + foot2)
    axes = figure.add_axes([0.30, 0.28, 0.62, 0.49], facecolor=SURFACE)
    top = max([r["high"] for r in rows] + [r["expected"] for r in rows])
    ceiling = max(0.02, min(1.0, top * 1.25))
    ys = list(range(len(rows)))[::-1]
    for y, r in zip(ys, rows):
        axes.plot([100 * r["low"], 100 * r["high"]], [y, y], color=BLUE,
                  lw=3, solid_capstyle="round")
        axes.plot([100 * r["rate"]], [y], "o", color=BLUE, ms=11)
        axes.plot([100 * r["expected"]], [y], "|", color=INK, ms=26, mew=3)
    axes.set_yticks(ys)
    axes.set_yticklabels(["{}  (n={:,})".format(r["group"], r["n"])
                          for r in rows], size=15, color=INK)
    axes.set_xlim(0, 100 * ceiling)
    axes.set_ylim(-0.6, len(rows) - 0.4)
    axes.set_xlabel(rate_name, size=15, color=SOFT)
    _bare(axes)
    for tick in axes.get_xticklabels():
        tick.set_size(15)
        tick.set_color(SOFT)
    axes.xaxis.set_major_formatter(
        plt.FuncFormatter(lambda v, _: "{:g}%".format(v)))
    C._save(figure, target)
    return target


def draw_series_skill(target: Path, *, title: str, subtitle: str,
                      rows: Sequence[Mapping], with_week: bool, foot1: str,
                      foot2: str) -> Path:
    """How much the prices knew, from 0% (always saying 50%) to 100% (perfect),
    one row per topic in the fixed order of the plan, never sorted by value.
    `rows`: group, n, day (the one-day value), week (the seven-day value or
    None). Axes start at zero or lower if a value is below it."""
    plt = C._plt()
    key = ("Filled dot: a day before closing. Hollow dot: a week before. "
           "0% is always saying 50%; 100% is perfect." if with_week else
           "Bar: a day before closing. 0% is always saying 50%; 100% is "
           "perfect.")
    figure = C._frame(plt, title, subtitle, key, foot1 + " " + foot2)
    axes = figure.add_axes([0.30, 0.25, 0.62, 0.52], facecolor=SURFACE)
    ys = list(range(len(rows)))[::-1]
    values = [100 * r["day"] for r in rows] + [
        100 * r["week"] for r in rows if r.get("week") is not None]
    low = min(0.0, min(values) * 1.15)
    high = max(100.0 * 0.001, max(values) * 1.15)
    for y, r in zip(ys, rows):
        if with_week and r.get("week") is not None:
            axes.plot([100 * r["week"], 100 * r["day"]], [y, y], color=RULE,
                      lw=3, zorder=1)
            axes.plot([100 * r["week"]], [y], "o", mfc=SURFACE, mec=BLUE,
                      mew=3, ms=12, zorder=2)
        if with_week:
            axes.plot([100 * r["day"]], [y], "o", color=BLUE, ms=12, zorder=3)
        else:
            axes.barh(y, 100 * r["day"], height=0.5, color=BLUE, zorder=1,
                      alpha=0.85)
    axes.set_yticks(ys)
    axes.set_yticklabels(["{}  (n={:,})".format(r["group"], r["n"])
                          for r in rows], size=15, color=INK)
    axes.set_xlim(low, high)
    axes.set_ylim(-0.6, len(rows) - 0.4)
    axes.axvline(0, color=RULE, lw=2)
    axes.set_xlabel("How much the prices knew", size=15, color=SOFT)
    _bare(axes)
    for tick in axes.get_xticklabels():
        tick.set_size(15)
        tick.set_color(SOFT)
    axes.xaxis.set_major_formatter(
        plt.FuncFormatter(lambda v, _: "{:g}%".format(v)))
    C._save(figure, target)
    return target
