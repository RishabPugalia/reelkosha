"""Build the silent 30 second visualization lesson from deterministic example data.
Requires matplotlib, FFmpeg and Pillow for development only.
"""

from pathlib import Path
import tempfile
import subprocess

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

DEST = Path(__file__).resolve().parents[1] / "samples"
ink, muted, grid, jade, peach, lilac = (
    "#f4f7fb",
    "#a6b1c9",
    "#263449",
    "#42e0c0",
    "#ff9576",
    "#a692ff",
)


def layout(i, title, note):
    fig = plt.figure(figsize=(12.8, 7.2), dpi=100, facecolor="#101b2b")
    fig.text(0.06, 0.91, "ML    /    MODEL DIAGNOSTICS", color=jade, size=13, weight="bold")
    fig.text(0.94, 0.91, f"{i:02}   /   05", color=muted, ha="right", size=14)
    fig.text(0.06, 0.788, title, weight="bold", size=34, color=ink)
    fig.text(0.061, 0.72, note, color=muted, size=17)
    ax = fig.add_axes([0.12, 0.185, 0.79, 0.45], facecolor="none")
    ax.tick_params(colors=muted, labelsize=13, length=0, pad=11)
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=grid, lw=1.1)
    return fig, ax


def render(folder):
    fig, ax = layout(1, "When the curves diverge", "Loss by training epoch")
    x = np.arange(1, 16)
    tr = np.exp(-x / 4) * 0.94 + 0.05
    val = np.exp(-x / 3.7) * 0.88 + 0.15 + 0.009 * np.maximum(x - 7, 0) ** 2
    ax.set(xlim=(1, 15), ylim=(0, 1), xticks=x[::2])
    ax.axvspan(8, 15, color=peach, alpha=0.05)
    ax.axvline(8, color=muted, ls="--", lw=1.2)
    for y, c, title in [(tr, jade, "Training"), (val, peach, "Validation")]:
        ax.plot(x, y, marker="o", ms=7, lw=3.5, color=c, label=title)
    ax.legend(loc="upper right", frameon=False, labelcolor=ink, ncol=2, fontsize=14)
    fig.savefig(folder / "1.png")
    fig, ax = layout(
        2, "Reading the predictions", "Actual class by row    /    Predicted class by column"
    )
    ax.set_position([0.26, 0.17, 0.48, 0.48])
    arr = np.array([[48, 3, 1], [5, 41, 4], [1, 2, 45]])
    ax.grid(False)
    ax.imshow(arr, aspect="auto", cmap="BuPu", vmin=-9, vmax=50)
    names = ["Cat", "Dog", "Bird"]
    ax.set(xticks=range(3), yticks=range(3), xticklabels=names, yticklabels=names)
    for (i, j), v in np.ndenumerate(arr):
        ax.text(
            j,
            i,
            str(v),
            ha="center",
            va="center",
            color=ink if i == j else "#152943",
            size=24,
            weight="bold",
        )
    fig.savefig(folder / "2.png")
    fig, ax = layout(3, "Comparing six models", "Validation accuracy by model (%)")
    vals = [62, 71, 73, 82, 94, 86]
    bars = ax.bar(
        ["Baseline", "Tree", "SVM", "Forest", "Boost", "MLP"],
        vals,
        width=0.59,
        color=[lilac] * 4 + [jade, peach],
    )
    ax.set_ylim(0, 110)
    ax.bar_label(bars, padding=6, color=ink, size=15, weight="bold")
    fig.savefig(folder / "3.png")
    fig, ax = layout(4, "How close are the estimates?", "Predicted demand against actual demand")
    rng = np.random.default_rng(30)
    for c, loc in [(peach, 30), (jade, 66), (lilac, 100)]:
        x = rng.normal(loc, 11, 76)
        ax.scatter(x, x + rng.normal(0, 13, len(x)), s=46, alpha=0.85, color=c, edgecolors="none")
    ax.plot([0, 130], [0, 130], lw=1.4, ls="--", color=muted)
    ax.set(xlim=(0, 130), ylim=(0, 140))
    fig.savefig(folder / "4.png")
    fig, ax = layout(
        5, "From features to classes", "Two hidden layers connect inputs to predictions"
    )
    ax.set_axis_off()
    levels = [3, 5, 5, 2]
    nodes = [np.linspace(-0.45 * (n - 1), 0.45 * (n - 1), n) for n in levels]
    for i, y in enumerate(nodes):
        if i:
            for a in nodes[i - 1]:
                for b in y:
                    ax.plot([i - 1, i], [a, b], color="#627ba4", lw=1.3, alpha=0.72)
        ax.scatter(
            [i] * len(y), y, s=750, c=[jade, lilac, lilac, peach][i], zorder=5, edgecolors=ink, lw=1
        )
    ax.set(xlim=(-0.55, 3.55), ylim=(-2.28, 2.28))
    fig.savefig(folder / "5.png")
    plt.close("all")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        render(path)
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-framerate",
                "1/6",
                "-i",
                str(path / "%d.png"),
                "-r",
                "8",
                "-t",
                "30",
                "-an",
                "-c:v",
                "libx264",
                "-g",
                "48",
                "-crf",
                "16",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(DEST / "charts.mp4"),
            ],
            check=True,
        )
        Image.open(path / "1.png").convert("RGB").resize((640, 360)).save(
            DEST / "charts.jpg", quality=90
        )
