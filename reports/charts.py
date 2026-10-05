"""Inline SVG, hand-rolled, because the report has to open with no network.

Every chart here is drawn from numbers already computed elsewhere and never
recomputes one. The forms are chosen by the job the data has, not by what is
easy to draw:

- change over time, several curves in one unit -> one line chart, ONE axis,
  indexed to the same starting equity. Never two y-scales: the alignment of two
  scales is arbitrary and invents a correlation that is not in the data.
- how deep, over time -> an area under zero, in its own panel below the curve
  and sharing its x range. Depth and level are different units, so they are two
  charts rather than one chart with two axes.
- magnitude across nominal categories (which rule refused how many) -> one
  series, ONE colour, sorted. A ramp there would double-encode length as hue.
- polarity (a year up or down) -> the diverging pair, blue against red, with a
  neutral zero rule. Not the status colours: a year being negative is not an
  alarm, and status colours are reserved so they never impersonate a series.
- a distribution with one observed value in it -> a histogram with that value
  marked, because the point is where the realised number sits in it.

Hover is `<title>` on a hit target rather than a scripted tooltip: a native
browser tooltip needs no JavaScript, survives being opened from a file:// path
years from now, and keyboard users reach the same text. No value is reachable
ONLY by hover -- every chart in this report has a table beside it.

Colours come from the validated default palette (see the dataviz reference),
used unchanged and by role. Three light-mode slots sit below 3:1 on the light
surface, which is why the table beside each chart is not optional.
"""
import html
from datetime import date

PLOT = {"width": 920, "height": 300, "left": 64, "right": 18, "top": 16, "bottom": 34}
BAR = {"width": 920, "height": 26, "gap": 6}
TICKS = 5
HIT_COLUMNS = 140          # hover targets across a line chart, not one per point
MARKER = 9                 # >= 8px, the documented minimum
LINE = 2
HAIRLINE = 1


def esc(text):
    return html.escape(str(text), quote=True)


def _nice(value):
    """A tick step that reads as a number a person would choose."""
    if value <= 0:
        return 1.0
    import math

    exponent = math.floor(math.log10(value))
    base = value / (10 ** exponent)
    step = 1 if base <= 1 else 2 if base <= 2 else 5 if base <= 5 else 10
    return step * (10 ** exponent)


def _scale(low, high, ticks=TICKS):
    """(low, high, step) rounded outwards, so the axis labels are readable."""
    if high == low:
        high = low + 1
    step = _nice((high - low) / max(ticks, 1))
    import math

    return math.floor(low / step) * step, math.ceil(high / step) * step, step


def _frame(body, box, y_low, y_high, step, y_label, x_labels, title):
    """Gridlines, axes and labels: hairlines, solid, one shade off the surface."""
    width, height = box["width"], box["height"]
    plot_w = width - box["left"] - box["right"]
    plot_h = height - box["top"] - box["bottom"]
    out = [f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" '
           f'aria-label="{esc(title)}" preserveAspectRatio="xMidYMid meet">']
    value = y_low
    while value <= y_high + step / 2:
        y = box["top"] + plot_h * (1 - (value - y_low) / (y_high - y_low))
        out.append(f'<line class="grid" x1="{box["left"]}" y1="{y:.1f}" '
                   f'x2="{width - box["right"]}" y2="{y:.1f}"/>')
        out.append(f'<text class="tick" x="{box["left"] - 8}" y="{y + 4:.1f}" '
                   f'text-anchor="end">{esc(y_label(value))}</text>')
        value += step
    out.append(f'<line class="axis" x1="{box["left"]}" y1="{box["top"] + plot_h}" '
               f'x2="{width - box["right"]}" y2="{box["top"] + plot_h}"/>')
    for share, label in x_labels:
        x = box["left"] + plot_w * share
        out.append(f'<text class="tick" x="{x:.1f}" y="{height - 10}" '
                   f'text-anchor="middle">{esc(label)}</text>')
    out.extend(body)
    out.append("</svg>")
    return "\n".join(out)


def _dates_across(dates):
    """A handful of x labels: the first of each year that is in the window."""
    if not dates:
        return []
    span = max(len(dates) - 1, 1)
    seen, labels = set(), []
    for position, moment in enumerate(dates):
        year = moment.year if hasattr(moment, "year") else date.fromisoformat(str(moment)).year
        if year not in seen:
            seen.add(year)
            labels.append((position / span, str(year)))
    return labels


def lines(dates, series, title, y_label=lambda v: f"{v:,.0f}", hover=None):
    """Several curves in one unit on one axis. `series` is [(name, slot, values)]."""
    box = PLOT
    plot_w = box["width"] - box["left"] - box["right"]
    plot_h = box["height"] - box["top"] - box["bottom"]
    every = [value for _, _, values in series for value in values]
    if not every:
        return ""
    low, high, step = _scale(min(every), max(every))
    span = max(len(dates) - 1, 1)

    def point(index, value):
        x = box["left"] + plot_w * index / span
        y = box["top"] + plot_h * (1 - (value - low) / (high - low))
        return x, y

    body = []
    for name, slot, values in series:
        path = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f} {y:.1f}"
                        for i, (x, y) in enumerate(point(i, v) for i, v in enumerate(values)))
        body.append(f'<path class="series s{slot}" d="{path}"/>')
        end_x, end_y = point(len(values) - 1, values[-1])
        body.append(f'<circle class="dot s{slot}" cx="{end_x:.1f}" cy="{end_y:.1f}" '
                    f'r="{MARKER / 2}"/>')
    # Hover columns, sampled: one per point would triple the file for no gain.
    if hover:
        stride = max(1, len(dates) // HIT_COLUMNS)
        width = plot_w / max(len(range(0, len(dates), stride)), 1)
        for index in range(0, len(dates), stride):
            x = box["left"] + plot_w * index / span
            body.append(f'<rect class="hit" x="{x - width / 2:.1f}" y="{box["top"]}" '
                        f'width="{width:.1f}" height="{plot_h}">'
                        f'<title>{esc(hover(index))}</title></rect>')
    return _frame(body, box, low, high, step, y_label, _dates_across(dates), title)


def area_below_zero(dates, values, title, y_label=lambda v: f"{v:.1f}%", hover=None):
    """Drawdown: zero at the top, the fall hanging under it."""
    box = dict(PLOT, height=190)
    plot_w = box["width"] - box["left"] - box["right"]
    plot_h = box["height"] - box["top"] - box["bottom"]
    if not values:
        return ""
    low, high, step = _scale(min(values), 0.0)
    span = max(len(values) - 1, 1)

    def point(index, value):
        x = box["left"] + plot_w * index / span
        y = box["top"] + plot_h * (1 - (value - low) / (high - low))
        return x, y

    edge = [point(i, v) for i, v in enumerate(values)]
    zero_y = box["top"] + plot_h * (1 - (0 - low) / (high - low))
    path = (f'M{edge[0][0]:.1f} {zero_y:.1f} '
            + " ".join(f"L{x:.1f} {y:.1f}" for x, y in edge)
            + f" L{edge[-1][0]:.1f} {zero_y:.1f} Z")
    body = [f'<path class="fall-fill" d="{path}"/>',
            '<path class="fall-edge" d="'
            + " ".join(f"{'M' if i == 0 else 'L'}{x:.1f} {y:.1f}"
                       for i, (x, y) in enumerate(edge)) + '"/>']
    deepest = min(range(len(values)), key=lambda i: values[i])
    dx, dy = point(deepest, values[deepest])
    body.append(f'<circle class="dot deepest" cx="{dx:.1f}" cy="{dy:.1f}" r="{MARKER / 2}"/>')
    # Which side the label sits on is decided by where the dot is, not by taste:
    # the deepest fall is usually near the end of the series, and a label that
    # runs off the plot is the one anti-pattern this chart kept hitting.
    room = box["left"] + plot_w * 0.72
    side, shift = ("end", -12) if dx > room else ("start", 10)
    body.append(f'<text class="direct" x="{dx + shift:.1f}" y="{dy + 4:.1f}" '
                f'text-anchor="{side}">{esc(f"{values[deepest]:.2f}% deepest")}</text>')
    if hover:
        stride = max(1, len(values) // HIT_COLUMNS)
        width = plot_w / max(len(range(0, len(values), stride)), 1)
        for index in range(0, len(values), stride):
            x = box["left"] + plot_w * index / span
            body.append(f'<rect class="hit" x="{x - width / 2:.1f}" y="{box["top"]}" '
                        f'width="{width:.1f}" height="{plot_h}">'
                        f'<title>{esc(hover(index))}</title></rect>')
    return _frame(body, box, low, high, step, y_label, _dates_across(dates), title)


def rows_of_bars(rows, title, label=lambda v: f"{v:,.0f}"):
    """Magnitude across nominal categories: one colour, sorted, labels outside."""
    if not rows:
        return ""
    width = BAR["width"]
    left, right = 250, 110
    plot_w = width - left - right
    top = max(v for _, v in rows) or 1
    height = len(rows) * (BAR["height"] + BAR["gap"]) + 10
    out = [f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" '
           f'aria-label="{esc(title)}" preserveAspectRatio="xMidYMid meet">']
    for index, (name, value) in enumerate(rows):
        y = index * (BAR["height"] + BAR["gap"])
        length = plot_w * value / top
        out.append(f'<text class="row-label" x="{left - 10}" y="{y + 18}" '
                   f'text-anchor="end">{esc(name)}</text>')
        out.append(f'<rect class="bar s1" x="{left}" y="{y}" width="{max(length, 2):.1f}" '
                   f'height="{BAR["height"]}" rx="4">'
                   f'<title>{esc(f"{name}: {label(value)}")}</title></rect>')
        out.append(f'<text class="direct" x="{left + max(length, 2) + 8:.1f}" y="{y + 18}">'
                   f'{esc(label(value))}</text>')
    out.append("</svg>")
    return "\n".join(out)


def columns_by_sign(rows, title, label=lambda v: f"{v:+.1f}%", tick=None):
    """Polarity: up in the diverging blue, down in its red, zero a neutral rule."""
    if not rows:
        return ""
    width, height = BAR["width"], 240
    left, bottom, top_pad = 64, 40, 20
    plot_w, plot_h = width - left - 24, height - bottom - top_pad
    values = [v for _, v in rows]
    low, high, step = _scale(min(min(values), 0.0), max(max(values), 0.0))
    zero = top_pad + plot_h * (1 - (0 - low) / (high - low))
    slot = plot_w / len(rows)
    out = [f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" '
           f'aria-label="{esc(title)}" preserveAspectRatio="xMidYMid meet">']
    # Decimals from the STEP, not a fixed 0: a step of 0.5 printed two different
    # gridlines as "+0%" and "-0%", which is an axis that cannot be read.
    places = 0 if step >= 1 else (1 if step >= 0.1 else 2)
    # The axis has to carry the chart's OWN unit. Percent was hard-coded here and
    # labelled a column of R multiples "+0.03%", which is a chart lying about what
    # it is measuring -- the quietest kind of wrong.
    tick = tick or (lambda v: f"{v:+.{places}f}%")
    value = low
    while value <= high + step / 2:
        y = top_pad + plot_h * (1 - (value - low) / (high - low))
        out.append(f'<line class="grid" x1="{left}" y1="{y:.1f}" x2="{width - 24}" y2="{y:.1f}"/>')
        out.append(f'<text class="tick" x="{left - 8}" y="{y + 4:.1f}" text-anchor="end">'
                   f'{esc(tick(value))}</text>')
        value += step
    for index, (name, amount) in enumerate(rows):
        centre = left + slot * (index + 0.5)
        bar_w = min(slot * 0.5, 56)
        y = min(zero, top_pad + plot_h * (1 - (amount - low) / (high - low)))
        tall = abs(plot_h * amount / (high - low))
        kind = "up" if amount >= 0 else "down"
        out.append(f'<rect class="bar {kind}" x="{centre - bar_w / 2:.1f}" y="{y:.1f}" '
                   f'width="{bar_w:.1f}" height="{max(tall, 2):.1f}" rx="4">'
                   f'<title>{esc(f"{name}: {label(amount)}")}</title></rect>')
        out.append(f'<text class="direct" x="{centre:.1f}" '
                   f'y="{(y - 6) if amount >= 0 else (y + tall + 16):.1f}" '
                   f'text-anchor="middle">{esc(label(amount))}</text>')
        out.append(f'<text class="tick" x="{centre:.1f}" y="{height - 12}" '
                   f'text-anchor="middle">{esc(name)}</text>')
    out.append(f'<line class="axis" x1="{left}" y1="{zero:.1f}" x2="{width - 24}" '
               f'y2="{zero:.1f}"/>')
    out.append("</svg>")
    return "\n".join(out)


def histogram(values, title, observed=None, observed_label="", bins=40,
              x_label=lambda v: f"{v:.1f}%"):
    """A distribution with one observed value marked, because that is the point."""
    if not len(values):
        return ""
    box = dict(PLOT, height=250)
    plot_w = box["width"] - box["left"] - box["right"]
    plot_h = box["height"] - box["top"] - box["bottom"]
    low, high = min(values), max(values)
    if high == low:
        high = low + 1
    width = (high - low) / bins
    counts = [0] * bins
    for value in values:
        counts[min(int((value - low) / width), bins - 1)] += 1
    tallest = max(counts) or 1
    body = []
    for index, count in enumerate(counts):
        x = box["left"] + plot_w * index / bins
        tall = plot_h * count / tallest
        edge_low, edge_high = low + index * width, low + (index + 1) * width
        told = (f"{x_label(edge_low)} to {x_label(edge_high)}: "
                f"{count:,} of {len(values):,} paths")
        body.append(f'<rect class="bar s1" x="{x + 1:.1f}" '
                    f'y="{box["top"] + plot_h - tall:.1f}" '
                    f'width="{max(plot_w / bins - 2, 1):.1f}" height="{max(tall, 1):.1f}" rx="2">'
                    f'<title>{esc(told)}</title></rect>')
    if observed is not None and low <= observed <= high:
        x = box["left"] + plot_w * (observed - low) / (high - low)
        body.append(f'<line class="observed" x1="{x:.1f}" y1="{box["top"]}" '
                    f'x2="{x:.1f}" y2="{box["top"] + plot_h}"/>')
        anchor = "start" if x < box["left"] + plot_w * 0.7 else "end"
        body.append(f'<text class="direct" x="{x + (8 if anchor == "start" else -8):.1f}" '
                    f'y="{box["top"] + 14}" text-anchor="{anchor}">'
                    f'{esc(observed_label)}</text>')
    marks = [(i / 4, x_label(low + (high - low) * i / 4)) for i in range(5)]
    return _frame(body, box, 0, tallest, _nice(tallest / 4) or 1,
                  lambda v: f"{v:,.0f}", marks, title)
