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
