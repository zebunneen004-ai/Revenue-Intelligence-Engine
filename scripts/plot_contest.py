"""Draw the method contest result from the archived summary. Run from the repository root."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

INK, SUB, OTHER, WINNER = "#18222d", "#526170", "#a5b1ba", "#006c5a"
NAMES = {"flow": "Flow model", "chain_recent": "Recent multi-state chain", "pace": "Pace", "refreshed": "Refreshed win rates",
         "chain": "Multi-state chain", "results": "Rescaled by past results", "original": "Original stage rates"}


def main():
    data = json.loads(Path("results/method_contest/summary.json").read_text(encoding="utf-8"))["error_without_discounting"]
    order = sorted(NAMES, key=data.get, reverse=True)
    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, ax = plt.subplots(figsize=(12, 5.4), dpi=150)
    fig.subplots_adjust(left=0.25, right=0.94, top=0.76, bottom=0.06)
    ax.barh(range(len(order)), [100 * data[k] for k in order], height=0.52,
            color=[WINNER if k == "flow" else OTHER for k in order])
    for y, k in enumerate(order):
        ax.text(100 * data[k] + 0.4, y, f"{100 * data[k]:.1f}%", va="center", color=INK, fontsize=12,
                fontweight="bold" if k == "flow" else "normal")
    ax.set_yticks(range(len(order)), [NAMES[k] for k in order], fontsize=12, color=INK)
    ax.set_xlim(0, 34)
    ax.set_xticks([])
    ax.tick_params(length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    fig.text(0.04, 0.92, "The flow model had the lowest forecast error", fontsize=19, fontweight="bold", color=INK)
    fig.text(0.04, 0.858, "Average error as a share of actual revenue. 60 unseen simulated businesses, six scenarios, discounting left out.",
             fontsize=11.5, color=SUB)
    fig.savefig("screenshots/method-contest.png", facecolor="white")


if __name__ == "__main__":
    main()
