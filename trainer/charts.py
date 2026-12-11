import io

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from .typing_logic import KEY_NAMES

SPEED_COLOR = "#27272a"
ERROR_COLOR = "#71717a"
TEXT_COLOR = "#18181b"
MUTED_COLOR = "#71717a"
GRID_COLOR = "#ececee"
SURFACE_COLOR = "#ffffff"


def chart_label(character):
    if character in KEY_NAMES:
        return KEY_NAMES[character]
    return f"'{character}'"


SIZES = {
    "normal": {"width": 8.0, "scale": 1.0},
    "small": {"width": 4.2, "scale": 1.45},
}


def _size(name):
    return SIZES.get(name, SIZES["normal"])


def _style_axes(ax, scale=1.0):
    ax.set_facecolor(SURFACE_COLOR)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID_COLOR)
    ax.tick_params(colors=MUTED_COLOR, labelsize=9 * scale, length=0)
    ax.grid(axis="y", color=GRID_COLOR, linewidth=0.8)
    ax.set_axisbelow(True)


def _to_png(fig):
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=120, bbox_inches="tight", facecolor=SURFACE_COLOR)
    plt.close(fig)
    return buffer.getvalue()


def _empty_chart(message, size, scale=1.0):
    fig, ax = plt.subplots(figsize=size)
    ax.axis("off")
    ax.text(
        0.5, 0.5, message, ha="center", va="center", color=MUTED_COLOR,
        fontsize=11 * scale, transform=ax.transAxes, wrap=True,
    )
    return _to_png(fig)


def progress_chart(rows, size="normal"):
    spec = _size(size)
    scale = spec["scale"]
    if not rows:
        message = "No sessions yet.\nFinish a practice or test to see your progress."
        return _empty_chart(message, (spec["width"], spec["width"] * 0.6), scale)

    attempts = list(range(1, len(rows) + 1))
    speeds = [row["wpm"] for row in rows]
    accuracies = [row["accuracy"] for row in rows]

    height = 5.4 if size != "small" else 5.0
    fig, (speed_ax, accuracy_ax) = plt.subplots(2, 1, figsize=(spec["width"], height), sharex=True)
    panels = (
        (speed_ax, speeds, "Words per minute", "{:.0f} WPM"),
        (accuracy_ax, accuracies, "Accuracy (%)", "{:.1f}%"),
    )
    for ax, values, title, label_format in panels:
        _style_axes(ax, scale)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5 if size != "small" else 4))
        ax.plot(
            attempts,
            values,
            color=SPEED_COLOR,
            linewidth=2,
            marker="o",
            markersize=5,
            markeredgecolor=SURFACE_COLOR,
            markeredgewidth=1.5,
        )
        ax.set_title(title, loc="left", color=TEXT_COLOR, fontsize=11 * scale, fontweight="bold", pad=8)
        ax.annotate(
            label_format.format(values[-1]),
            xy=(attempts[-1], values[-1]),
            xytext=(8, 0),
            textcoords="offset points",
            va="center",
            color=TEXT_COLOR,
            fontsize=9 * scale,
            fontweight="bold",
        )

    speed_ax.set_ylim(bottom=0, top=max(speeds) * 1.2 + 1)
    accuracy_ax.set_ylim(max(0, min(accuracies) - 5), 101)
    accuracy_ax.set_xlabel("Session (oldest to newest)", color=MUTED_COLOR, fontsize=9 * scale)
    accuracy_ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=8 if size != "small" else 5))
    tail = 0.08 if size != "small" else 0.22
    accuracy_ax.set_xlim(0.5, len(attempts) + max(1.5, len(attempts) * tail))
    fig.tight_layout(h_pad=1.6)
    return _to_png(fig)


def error_chart(rows, title="Most missed characters", size="normal"):
    spec = _size(size)
    scale = spec["scale"]
    if not rows:
        return _empty_chart("No character errors recorded yet.", (spec["width"], spec["width"] * 0.42), scale)

    labels = [chart_label(row["char"]) for row in rows][::-1]
    counts = [row["total"] for row in rows][::-1]
    height = max(2.8, 0.42 * len(rows) + 1.2) if size != "small" else max(3.0, 0.5 * len(rows) + 1.4)

    fig, ax = plt.subplots(figsize=(spec["width"], height))
    _style_axes(ax, scale)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID_COLOR, linewidth=0.8)
    ax.spines["bottom"].set_visible(False)
    bars = ax.barh(labels, counts, color=ERROR_COLOR, height=0.62)

    offset = max(counts) * 0.015
    for bar, count in zip(bars, counts):
        ax.text(
            bar.get_width() + offset,
            bar.get_y() + bar.get_height() / 2,
            str(count),
            va="center",
            color=TEXT_COLOR,
            fontsize=9 * scale,
        )

    if size == "small" and len(title) > 24:
        title = title.replace(" across the class", "\nacross the class")
    ax.set_title(title, loc="left", color=TEXT_COLOR, fontsize=11 * scale, fontweight="bold", pad=8)
    ax.set_xlabel("Times mistyped", color=MUTED_COLOR, fontsize=9 * scale)
    ax.set_xlim(0, max(counts) * (1.12 if size != "small" else 1.2))
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=8 if size != "small" else 4))
    ax.tick_params(axis="y", labelsize=10 * scale, colors=TEXT_COLOR)
    fig.tight_layout()
    return _to_png(fig)
