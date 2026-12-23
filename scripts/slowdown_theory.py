"""What a slowdown does to a fixed-horizon forecast: bounds, checks and the project's own numbers.

  python scripts/slowdown_theory.py project --runs 40 --output results/theory/by_business.csv
  python scripts/slowdown_theory.py random --models 4000 --output results/theory/random_models.json
  python scripts/slowdown_theory.py plot
Run from the repository root. The argument is set out in docs/slowdown-theory.md.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
SPEED, WEEKS, LONG = 0.8, 9, 3000


def slow(table, alpha, waiting=True):
    """Scale every forward move by alpha. The remainder waits, or vanishes for the path bound."""
    stages = table.shape[0]
    out = table.copy()
    for s in range(stages):
        removed = (1 - alpha) * out[s, :, s + 1:stages + 1].sum(-1)
        out[s, :, s + 1:stages + 1] *= alpha
        if waiting:
            out[s, :, s] += removed
    return out


def values(table, weeks):
    """Chance of winning within h weeks, for h = 0 to weeks, by stage and weeks in stage."""
    stages, ages, _ = table.shape
    own, older = np.arange(stages), np.minimum(np.arange(ages) + 1, ages - 1)
    stay = table[own, :, own]
    v, out = np.zeros((stages, ages)), []
    out.append(v)
    for _ in range(weeks):
        v = table[..., stages] + np.einsum("sad,d->sa", table[..., :stages], v[:, 0]) - stay * v[:, :1] + stay * v[:, older]
        out.append(v)
    return np.array(out)


def expected_moves_given_win(table, weeks, step=1e-5):
    """Average number of forward moves on winning paths, from the slope of the path bound at alpha = 1."""
    up, down = (values(slow(table, 1 + d, False), weeks)[weeks] for d in (step, -step))
    return (up - down) / (2 * step) / values(table, weeks)[weeks]


def forward_margin(v):
    """Smallest advantage of any later stage over waiting, across horizons. Below zero: waiting can be better."""
    stages, ages = v.shape[1:]
    older = np.minimum(np.arange(ages) + 1, ages - 1)
    return min((v[:, d, 0][:, None] - v[:, s][:, older]).min() for s in range(stages) for d in range(s + 1, stages))


def random_table(rng, stages, ages, duration, regress, skip):
    out = np.zeros((stages, ages, stages + 2))
    for s in range(stages):
        n = ages if duration else 1
        w = np.zeros((n, stages + 2))
        w[:, s], w[:, s + 1], w[:, stages + 1] = rng.exponential(2, n), rng.exponential(1, n), rng.exponential(0.5, n)
        if skip:
            w[:, s + 2:stages + 1] = rng.exponential(0.5, (n, stages - s - 1))
        if regress:
            w[:, :s] = rng.exponential(0.5, (n, s))
        out[s] = w / w.sum(-1, keepdims=True)
    return out


def check_random(models, seed=3, weeks=40, long=600):
    """Count random models that break each claim, for a new deal in the first stage."""
    rng, out = np.random.default_rng(seed), {}
    for duration in (False, True):
        for regress in (False, True):
            for skip in (False, True):
                broken = dict(lower=0, at_most_one=0, at_most_limit=0, at_most_one_when_forward_is_good=0)
                for _ in range(models):
                    table = random_table(rng, rng.integers(2, 5), 5, duration, regress, skip)
                    alpha = rng.uniform(0.2, 0.95)
                    v, w = values(table, long), values(slow(table, alpha), long)
                    path = values(slow(table, alpha, False), weeks)
                    h = np.arange(1, weeks + 1)
                    h = h[v[h, 0, 0] > 1e-12]
                    kept = w[h, 0, 0] / v[h, 0, 0]
                    over = bool((kept > 1 + 1e-9).any())
                    broken["lower"] += bool((w[h, 0, 0] < path[h, 0, 0] - 1e-12).any())
                    broken["at_most_one"] += over
                    broken["at_most_limit"] += bool((kept > w[-1, 0, 0] / v[-1, 0, 0] + 1e-9).any())
                    broken["at_most_one_when_forward_is_good"] += over and forward_margin(v[:weeks + 1]) >= -1e-12
                out[duration, regress, skip] = {k: int(n) for k, n in broken.items()}
    return out


FIELDS = ("seed", "stage", "kept", "path_bound", "moves_given_win", "long_run", "at_most_one", "at_most_limit",
          "value_before", "value_after")


def business(seed):
    from contest_study import FIRST_MONITORED, WEEKS as LAST, simulate
    from revenue_engine.flow_forecast import weekly_table
    f = simulate((seed, "stable"))[1]["stable"]
    table = weekly_table(f["flows"][:FIRST_MONITORED - 1].sum(0).astype(float))
    before, after = values(table, LONG), values(slow(table, SPEED), LONG)
    path = values(slow(table, SPEED, False), WEEKS)[WEEKS]
    moves = expected_moves_given_win(table, WEEKS)
    ok = before[1:41] > 0
    kept = np.where(ok, after[1:41] / np.where(ok, before[1:41], 1), 0)
    held = f["value"][FIRST_MONITORED:LAST].sum(0)
    rows = []
    for s in range(4):
        rows.append((seed, s + 1, *(f"{x:.6f}" for x in (after[WEEKS, s, 0] / before[WEEKS, s, 0], path[s, 0] / before[WEEKS, s, 0],
                     moves[s, 0], after[-1, s, 0] / before[-1, s, 0])),
                     int((kept[:, s] <= 1 + 1e-9).all()), int((kept[:, s] <= after[-1, s] / before[-1, s] + 1e-9).all()),
                     round((held[s] * before[WEEKS, s]).sum()), round((held[s] * after[WEEKS, s]).sum())))
    return rows


def plot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, sub = "#18222d", "#526170"
    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, ax = plt.subplots(figsize=(12, 6), dpi=150)
    fig.subplots_adjust(left=0.08, right=0.8, top=0.8, bottom=0.12)
    for k, color in zip((1, 2, 3, 4), ("#7fb9ad", "#3f9584", "#006c5a", "#003d33")):
        table = np.zeros((k, 1, k + 2))
        for s in range(k):
            table[s, 0, s + 1], table[s, 0, k + 1], table[s, 0, s] = 0.15, 0.05, 0.8
        v, w = values(table, 30)[:, 0, 0], values(slow(table, SPEED), 30)[:, 0, 0]
        h = np.arange(k, 31)
        y = 100 * w[h] / v[h]
        ax.plot(h, y, color=color, lw=2.5)
        ax.scatter(h[0], y[0], s=55, color=color, zorder=3)
        ax.text(30.4, y[-1], f"{k} move{'s' if k > 1 else ''} to win", va="center", color=ink, fontsize=11.5)
    ax.axvline(WEEKS, color=sub, lw=1, ls=(0, (4, 4)))
    ax.text(WEEKS + 0.3, 38.5, "9 weeks, about 60 days", color=sub, fontsize=10.5)
    ax.axhline(80, color=sub, lw=1)
    ax.text(30.4, 83.2, "What pace assumes", va="center", color=sub, fontsize=11.5)
    ax.set_xlim(0, 30)
    ax.set_ylim(36, 100)
    ax.set_yticks(range(40, 101, 20), [f"{t}%" for t in range(40, 101, 20)], color=sub)
    ax.set_xticks(range(0, 31, 5))
    ax.tick_params(length=0, labelcolor=sub)
    ax.set_xlabel("Forecast horizon in weeks", color=sub, fontsize=11)
    ax.grid(axis="y", color="#e6eaed")
    ax.set_axisbelow(True)
    for side in ax.spines.values():
        side.set_visible(False)
    fig.text(0.04, 0.93, "A slowdown hits early deals hardest, and short forecasts most", fontsize=18, fontweight="bold", color=ink)
    fig.text(0.04, 0.875, "Share of the win chance left when deals move at 80% of normal speed. Example: 15% weekly chance to move, 5% to be lost.",
             fontsize=11, color=sub)
    fig.savefig("screenshots/slowdown-theory.png", facecolor="white")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("project")
    p.add_argument("--first-seed", type=int, default=71001)
    p.add_argument("--runs", type=int, default=40)
    p.add_argument("--output", type=Path, required=True)
    r = sub.add_parser("random")
    r.add_argument("--models", type=int, default=4000)
    r.add_argument("--output", type=Path)
    sub.add_parser("plot")
    a = parser.parse_args(argv)
    if a.command == "plot":
        plot()
    elif a.command == "random":
        result = [dict(time_in_stage=d, regressions=r, skips=s, models=a.models, broken=broken)
                  for (d, r, s), broken in check_random(a.models).items()]
        print(json.dumps(result, indent=2))
        if a.output:
            a.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    else:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        with a.output.open("w", encoding="utf-8", newline="") as f, ProcessPoolExecutor(2) as pool:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(FIELDS)
            for rows in pool.map(business, range(a.first_seed, a.first_seed + a.runs)):
                writer.writerows(rows)


if __name__ == "__main__":
    main()
