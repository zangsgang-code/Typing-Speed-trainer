import io

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from .typing_logic import KEY_NAMES

SPEED_COLOR = "#257de0"
ERROR_COLOR = "#f47230"
TEXT_COLOR = "#191919"
MUTED_COLOR = "#666666"
GRID_COLOR = "#e8e6e1"
SURFACE_COLOR = "#ffffff"


def chart_label(character):
    if character in KEY_NAMES:
        return KEY_NAMES[character]
    return f"'{character}'"


def _style_axes(ax):
    ax.set_facecolor(SURFACE_COLOR)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID_COLOR)
    ax.tick_params(colors=MUTED_COLOR, labelsize=9, length=0)
    ax.grid(axis="y", color=GRID_COLOR, linewidth=0.8)
    ax.set_axisbelow(True)


def _to_png(fig):
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=120, bbox_inches="tight", facecolor=SURFACE_COLOR)
    plt.close(fig)
    return buffer.getvalue()


def _empty_chart(message, size):
    fig, ax = plt.subplots(figsize=size)
    ax.axis("off")
    ax.text(0.5, 0.5, message, ha="center", va="center", color=MUTED_COLOR, fontsize=11, transform=ax.transAxes)
    return _to_png(fig)


def progress_chart(rows):
    if not rows:
        return _empty_chart("No sessions yet. Finish a practice or test to see your progress.", (8, 4.8))

    attempts = list(range(1, len(rows) + 1))
    speeds = [row["wpm"] for row in rows]
    accuracies = [row["accuracy"] for row in rows]

    fig, (speed_ax, accuracy_ax) = plt.subplots(2, 1, figsize=(8, 5.4), sharex=True)
    panels = (
        (speed_ax, speeds, "Words per minute", "{:.0f} WPM"),
        (accuracy_ax, accuracies, "Accuracy (%)", "{:.1f}%"),
    )
    for ax, values, title, label_format in panels:
        _style_axes(ax)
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
        ax.set_title(title, loc="left", color=TEXT_COLOR, fontsize=11, fontweight="bold", pad=8)
        ax.annotate(
            label_format.format(values[-1]),
            xy=(attempts[-1], values[-1]),
            xytext=(8, 0),
            textcoords="offset points",
            va="center",
            color=TEXT_COLOR,
            fontsize=9,
            fontweight="bold",
        )

    speed_ax.set_ylim(bottom=0, top=max(speeds) * 1.2 + 1)
    accuracy_ax.set_ylim(max(0, min(accuracies) - 5), 101)
    accuracy_ax.set_xlabel("Session (oldest to newest)", color=MUTED_COLOR, fontsize=9)
    accuracy_ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    accuracy_ax.set_xlim(0.5, len(attempts) + max(1.5, len(attempts) * 0.08))
    fig.tight_layout(h_pad=1.6)
    return _to_png(fig)


def error_chart(rows, title="Most missed characters"):
    if not rows:
        return _empty_chart("No character errors recorded yet.", (8, 3.4))

    labels = [chart_label(row["char"]) for row in rows][::-1]
    counts = [row["total"] for row in rows][::-1]
    height = max(2.8, 0.42 * len(rows) + 1.2)

    fig, ax = plt.subplots(figsize=(8, height))
    _style_axes(ax)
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
            fontsize=9,
        )

    ax.set_title(title, loc="left", color=TEXT_COLOR, fontsize=11, fontweight="bold", pad=8)
    ax.set_xlabel("Times mistyped", color=MUTED_COLOR, fontsize=9)
    ax.set_xlim(0, max(counts) * 1.12)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.tick_params(axis="y", labelsize=10, colors=TEXT_COLOR)
    fig.tight_layout()
    return _to_png(fig)
