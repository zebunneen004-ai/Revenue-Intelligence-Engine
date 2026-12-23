"""Draw the early warning result from the archived summary. Run from the repository root."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

INK, SUB, GRID, BEFORE, AFTER = "#18222d", "#526170", "#dce1e6", "#5b7286", "#006c5a"
ROWS = [("large", "Large slowdown"), ("medium", "Medium slowdown"), ("seasonal_medium", "Seasonal and medium"),
        ("small", "Small slowdown"), ("seasonal", "Seasonal, no slowdown"), ("stable", "Stable"),
        ("discount", "Discounting (blind spot)")]


def main():
    data = json.loads(Path("results/early_warning/summary.json").read_text(encoding="utf-8"))["scenarios"]
    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, ax = plt.subplots(figsize=(12, 6), dpi=150)
    fig.subplots_adjust(left=0.235, right=0.95, top=0.72, bottom=0.12)
    for y, (key, _) in enumerate(reversed(ROWS)):
        a, b = 100 * data[key]["error"], 100 * data[key]["adjusted_error"]
        ax.plot([a, b], [y, y], color="#a5b1ba", lw=2, zorder=1)
        ax.scatter(a, y, s=95, facecolor="white", edgecolor=BEFORE, lw=2.4, zorder=2)
        ax.scatter(b, y, s=95, color=AFTER, edgecolor="white", lw=1.5, zorder=3)
        left, right = (-10, 10) if b <= a else (10, -10)
        for value, dx in ((b, left), (a, right)):
            ax.annotate(f"{value:.0f}%", (value, y), xytext=(dx, 0), textcoords="offset points", va="center",
                        ha="right" if dx < 0 else "left", color=INK, fontsize=11,
                        fontweight="bold" if value == b else "normal")
    ax.set_yticks(range(len(ROWS)), [label for _, label in reversed(ROWS)], fontsize=12, color=INK)
    ax.set_xlim(0, 52)
    ax.set_ylim(-0.6, len(ROWS) - 0.4)
    ax.set_xticks(range(0, 51, 10), [f"{v}%" for v in range(0, 51, 10)], color=SUB)
    ax.set_xlabel("Average forecast error, as a share of actual revenue", color=SUB, fontsize=11)
    ax.grid(axis="x", color=GRID)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    fig.text(0.04, 0.925, "Adjusting for deal pace cut the error when sales slowed", fontsize=19, fontweight="bold", color=INK)
    fig.text(0.04, 0.872, "60 simulated businesses per scenario, none used to design the method. Weeks after the change date.",
             fontsize=11.5, color=SUB)
    key = fig.add_axes([0.04, 0.77, 0.9, 0.06])
    key.axis("off")
    key.set_xlim(0, 100)
    key.set_ylim(0, 1)
    key.scatter(1, 0.5, s=95, facecolor="white", edgecolor=BEFORE, lw=2.4)
    key.text(2.6, 0.5, "Original forecast", va="center", color=INK, fontsize=11.5)
    key.scatter(23, 0.5, s=95, color=AFTER)
    key.text(24.6, 0.5, "Pace-adjusted forecast", va="center", color=INK, fontsize=11.5)
    fig.savefig("screenshots/early-warning.png", facecolor="white")


if __name__ == "__main__":
    main()
