"""Generate Symbolica-vs-Zym charts from results_zym_vs_symbolica.json.

The layout mirrors ``plot_benchmarks.py`` (three-panel log time comparison and
an annotated RdYlGn speedup heatmap), but compares the two symbolic engines.

Usage: uv run python benchmarks/plot_zym_comparison.py
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import TwoSlopeNorm
from matplotlib.patches import Patch

RESULTS_PATH = Path("benchmarks/results_zym_vs_symbolica.json")
OUTPUT_DIR = Path("docs")

STEP_LABELS = {
    "metric_inverse": "Metric\nInverse",
    "christoffel": "Christoffel",
    "riemann": "Riemann",
    "ricci": "Ricci",
    "ricci_scalar": "Ricci\nScalar",
    "einstein": "Einstein",
    "weyl": "Weyl",
}

METRIC_LABELS = {
    "minkowski": "Minkowski",
    "schwarzschild": "Schwarzschild",
    "flrw": "FLRW",
}

COLORS = {
    "symbolica": "#2563EB",
    "zym": "#10B981",
}


def load_results() -> dict:
    with open(RESULTS_PATH) as f:
        return json.load(f)


def plot_time_comparison(results: dict) -> None:
    """Bar chart: absolute time per computation step, grouped by metric."""
    steps = list(STEP_LABELS.keys())
    metrics = list(METRIC_LABELS.keys())

    fig, axes = plt.subplots(1, 3, figsize=(16, 5), sharey=True)
    fig.suptitle(
        "Computation Time: Symbolica vs Zym",
        fontsize=14,
        fontweight="bold",
        y=1.02,
    )

    for ax, metric in zip(axes, metrics):
        sym_times = [results[metric][s]["symbolica"] * 1000 for s in steps]
        zym_times = [results[metric][s]["zym"] * 1000 for s in steps]

        x = np.arange(len(steps))
        width = 0.35

        ax.bar(
            x - width / 2,
            sym_times,
            width,
            label="Symbolica",
            color=COLORS["symbolica"],
            zorder=3,
        )
        ax.bar(
            x + width / 2,
            zym_times,
            width,
            label="Zym",
            color=COLORS["zym"],
            zorder=3,
        )

        ax.set_title(METRIC_LABELS[metric], fontsize=12, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels([STEP_LABELS[s] for s in steps], fontsize=8)
        ax.set_yscale("log")
        ax.set_ylabel("Time (ms)" if ax == axes[0] else "")
        ax.grid(axis="y", alpha=0.3, zorder=0)
        ax.set_axisbelow(True)

    axes[0].legend(fontsize=10, loc="upper left")
    fig.tight_layout()
    fig.savefig(
        OUTPUT_DIR / "bench_zym_time_comparison.png", dpi=150, bbox_inches="tight"
    )
    plt.close(fig)
    print(f"Saved: {OUTPUT_DIR / 'bench_zym_time_comparison.png'}")


def plot_speedup_heatmap(results: dict) -> None:
    """Annotated heatmap of Symbolica/Zym speedup (higher = Zym faster)."""
    steps = list(STEP_LABELS.keys())
    metrics = list(METRIC_LABELS.keys())

    data = np.array(
        [[results[m][s]["speedup"] for m in metrics] for s in steps], dtype=float
    )

    fig, ax = plt.subplots(figsize=(8, 5.5))

    # Center the colormap on 1.0: red = Symbolica faster, green = Zym faster.
    norm = TwoSlopeNorm(vmin=0.5, vcenter=1.0, vmax=3.0)
    cmap = plt.cm.RdYlGn
    im = ax.imshow(data, cmap=cmap, norm=norm, aspect="auto")

    ax.set_xticks(range(len(metrics)))
    ax.set_xticklabels([METRIC_LABELS[m] for m in metrics], fontsize=11)
    ax.set_yticks(range(len(steps)))
    ax.set_yticklabels([STEP_LABELS[s].replace("\n", " ") for s in steps], fontsize=10)

    for i in range(len(steps)):
        for j in range(len(metrics)):
            val = data[i, j]
            text = f"{val:.2f}x" if val < 10 else f"{val:.0f}x"
            color = "white" if val < 0.65 or val > 2.4 else "black"
            ax.text(
                j,
                i,
                text,
                ha="center",
                va="center",
                fontsize=11,
                fontweight="bold",
                color=color,
            )

    ax.set_title(
        "Speedup: Symbolica / Zym\n(higher = Zym is faster)",
        fontsize=13,
        fontweight="bold",
    )
    cbar = fig.colorbar(im, ax=ax, label="Speedup factor", shrink=0.8)
    cbar.set_label("Speedup (1.0 = parity)", fontsize=10)

    fig.tight_layout()
    fig.savefig(OUTPUT_DIR / "bench_zym_heatmap.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved: {OUTPUT_DIR / 'bench_zym_heatmap.png'}")


def main():
    OUTPUT_DIR.mkdir(exist_ok=True)
    results = load_results()
    plot_time_comparison(results)
    plot_speedup_heatmap(results)
    print("\nZym comparison charts generated.")


if __name__ == "__main__":
    main()
