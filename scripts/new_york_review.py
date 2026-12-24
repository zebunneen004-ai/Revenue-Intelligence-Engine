"""After the fact: which stage stopped in New York, and the chart. The stage speeds were not in the published plan.

  python scripts/new_york_review.py plot
  python scripts/new_york_review.py stages --jobs new-york.csv --output results/new_york/stage_speeds.json
  python scripts/new_york_review.py by-stage --jobs new-york.csv --output results/new_york/by_stage.json
"""
import argparse
import csv
from datetime import date
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

INK, SUB, FLOW, DATED = "#18222d", "#526170", "#b4541a", "#007f68"


def plot(weekly="results/new_york/weekly.csv", output="screenshots/new-york-shutdown.png"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    with Path(weekly).open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f, strict=True) if (r["period"], r["by"], r["phase"]) == ("shutdown", "number", "scored")]
    day = [date.fromisoformat(r["friday"]) for r in rows]
    number = lambda name, some: [float(r[name]) for r in some]
    ranged = [(d, r) for d, r in zip(day, rows) if r["low"]]
    days, some = [d for d, _ in ranged], [r for _, r in ranged]
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12, "text.color": INK})
    fig, ax = plt.subplots(figsize=(12, 6.6), dpi=150)
    fig.subplots_adjust(left=0.07, right=0.97, top=0.80, bottom=0.08)
    ax.fill_between(days, number("low", some), number("high", some), color="#dfe5e9", lw=0)
    ax.plot(day, number("flow", rows), color=FLOW, lw=2, ls=(0, (5, 2)))
    ax.plot(days, number("right_date", some), color=DATED, lw=2.6)
    ax.plot(day, number("actual", rows), color=INK, lw=2.6)
    ax.axvline(date(2020, 6, 8), color=SUB, lw=1, ls=":")
    ax.text(date(2020, 6, 10), 90, "Sites reopened, 8 June", color=SUB)
    ax.annotate("What happened", (day[2], number("actual", rows)[2]), (date(2020, 4, 24), 720), color=INK, fontweight="bold",
                arrowprops=dict(arrowstyle="-", color=INK, lw=1))
    ax.annotate("Forecast, given the\nreopening date", (days[7], number("right_date", some)[7]), (date(2020, 6, 22), 1500), color=DATED, fontweight="bold",
                arrowprops=dict(arrowstyle="-", color=DATED, lw=1))
    ax.annotate("Forecast with no date", (day[17], number("flow", rows)[17]), (date(2020, 8, 14), 1950), color=FLOW, fontweight="bold",
                arrowprops=dict(arrowstyle="-", color=FLOW, lw=1))
    ax.text(date(2020, 4, 5), 3230, "Range over all dates", color=SUB)
    ax.set_ylim(0, 3500)
    ax.set_yticks([0, 1000, 2000, 3000], ["0", "1,000", "2,000", "3,000"])
    months = [date(2020, m, 1) for m in range(4, 13)]
    ax.set_xticks(months, [m.strftime("%b") for m in months])
    ax.grid(axis="y", color="#e4e9ec", lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=SUB)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    fig.text(0.04, 0.93, "Knowing when work would restart made the forecast far better", fontsize=18, fontweight="bold")
    fig.text(0.04, 0.875, "New York building applications permitted in the 60 days after each Friday, 27 March to 25 December 2020.", color=SUB)
    fig.savefig(output, facecolor="white")


def stage_speeds(jobs):
    """Moves forward from each stage over the number expected from history."""
    import pandas as pd
    import new_york_test as study
    from revenue_engine.flow_forecast import FORWARD, weekly_table
    start, monitor, _, last, until = study.PERIODS["shutdown"]
    f = study.weekly_flows(study.load(jobs, until), start, last, "number")
    week = lambda d: f["fridays"].get_loc(pd.Timestamp(d))
    expected = f["open"][..., None] * weekly_table(f["flows"][:week(monitor) - 1].sum(0))
    out = {}
    for first, final in (("2020-03-27", "2020-04-17"), ("2020-04-24", "2020-06-05"), ("2020-06-12", "2020-07-31")):
        part = slice(week(first) - 1, week(final))  # moves are filed under the Friday before
        out[f"{first} to {final}"] = {name: round(float((f["flows"][part, i] * FORWARD[i]).sum() / (expected[part, i] * FORWARD[i]).sum()), 4)
                                      for i, name in enumerate(("filed", "with an examiner", "approved"))}
    return out


def by_stage(jobs):
    """The recovery range and dated forecast with a speed for each stage, against the published ones."""
    import numpy as np
    import pandas as pd
    import new_york_test as study
    from revenue_engine.flow_forecast import FORWARD, LOST, weekly_table
    from revenue_engine.recovery import scenario_range, scenarios, speed_now, usual_miss
    from stage_speed_study import speed_by_stage
    with Path("results/new_york/weekly.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, strict=True))
    start, monitor, _, last, until = study.PERIODS["shutdown"]
    applications, out = study.load(jobs, until), {}
    for by in ("value", "number"):
        calm = [r for r in rows if (r["period"], r["by"], r["phase"]) == ("steady", by, "scored")]
        miss = usual_miss(*([float(r[k]) for r in calm] for k in ("flow", "actual")))
        f = study.weekly_flows(applications, start, last, by)
        week = lambda d: f["fridays"].get_loc(pd.Timestamp(d))
        table = weekly_table(f["flows"][:week(monitor) - 1].sum(0))
        seen = (f["flows"] * FORWARD[None, :, None, :]).sum((2, 3))
        normal = (f["open"] * (table * FORWARD[:, None, :]).sum(-1)).sum(2)
        lost = f["flows"][..., LOST].sum((1, 2)), (f["open"] * table[..., LOST]).sum((1, 2))
        inside, gap, total = [], 0.0, 0.0
        for r in rows:
            if (r["period"], r["by"]) != ("shutdown", by) or not r["low"]:
                continue
            t = week(r["friday"])
            speeds = speed_by_stage(seen[:t], normal[:t], speed_now(seen[:t].sum(1), normal[:t].sum(1))), speed_now(lost[0][:t], lost[1][:t])
            low, high = scenario_range(scenarios(table, f["value"][t], *speeds), miss)
            inside.append(low <= f["actual"][t] <= high)
            if r["friday"] < study.REOPENED:
                back = int(np.ceil((pd.Timestamp(study.REOPENED) - pd.Timestamp(r["friday"])).days / 7))
                gap += abs(scenarios(table, f["value"][t], *speeds, back_in=(back,))[0] - f["actual"][t])
                total += f["actual"][t]
        out[by] = {"weeks": len(inside), "inside": int(sum(inside)), "error_with_true_date": round(float(gap / total), 4)}
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("plot", "stages", "by-stage"))
    parser.add_argument("--jobs", type=Path)
    parser.add_argument("--output", type=Path)
    a = parser.parse_args(argv)
    if a.command == "plot":
        plot()
        return
    if not a.jobs:
        parser.error(f"{a.command} needs --jobs")
    text = json.dumps((stage_speeds if a.command == "stages" else by_stage)(a.jobs), indent=2) + "\n"
    a.output.write_text(text, encoding="utf-8") if a.output else print(text, end="")


if __name__ == "__main__":
    main()
