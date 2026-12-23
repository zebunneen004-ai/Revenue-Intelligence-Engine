"""After the fact: where the shutdown errors came from. None of this was in the published plan.

  python scripts/permit_review.py analyse --permits i98e-djp9.csv --output results/permits/after_the_fact.json
  python scripts/permit_review.py scenarios --permits i98e-djp9.csv --output results/permits/scenarios.csv
  python scripts/permit_review.py plot
"""
import argparse
import csv
from datetime import date
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import permit_test as study  # noqa: E402

PHASES = {"Closed: 20 March to 8 May": ("2020-03-20", "2020-05-08"),
          "Recovering: 15 May to 31 July": ("2020-05-15", "2020-07-31"),
          "Slower than before: 7 August to 25 December": ("2020-08-07", "2020-12-25")}


def known_speeds(path, by):
    """The flow model if it had been told the actual weekly speeds for the next 60 days."""
    import pandas as pd
    from revenue_engine.flow_forecast import AGES, FORWARD, LOST, STAGES, WON, adjust, expected_moves, weekly_table
    start, monitor, score, last, until = study.PERIODS["shutdown"]
    permits = study.load(path, until)
    end = pd.Timestamp(last) + pd.Timedelta(weeks=9)
    f = study.weekly_flows(permits[permits.kind.isin(study.REVIEW)], start, end, by)
    week = lambda d: f["fridays"].get_loc(pd.Timestamp(d))
    table = weekly_table(f["flows"][:week(monitor) - 1].sum(0))
    expected = np.array([expected_moves(table, o) for o in f["open"]])
    seen = np.stack([(f["flows"] * FORWARD[None, :, None, :]).sum((1, 2, 3)), f["flows"][..., LOST].sum((1, 2))], 1)
    ratio = (seen + 0.5) / (expected + 0.5)
    own, out = np.arange(STAGES), []
    for t in range(week(score), week(last) + 1):
        chance = 4 / 7 * adjust(table, *ratio[t + 8])[..., WON]
        for h in range(7, -1, -1):
            step = adjust(table, *ratio[t + h])
            older = chance[:, np.minimum(np.arange(AGES) + 1, AGES - 1)]
            onward = np.einsum("sad,d->sa", step[..., :STAGES], chance[:, 0])
            chance = step[..., WON] + onward + step[own, :, own] * (older - chance[:, :1])
        out.append(float((f["value"][t] * chance).sum()))
    return np.array(out)


def scored(by):
    with Path("results/permits/weekly.csv").open(encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f, strict=True)
                if (r["period"], r["group"], r["by"], r["phase"]) == ("shutdown", "review", by, "scored")]


def analyse(path):
    out = {}
    for by in ("value", "permits"):
        rows, known = scored(by), known_speeds(path, by)
        actual = np.array([float(r["actual"]) for r in rows])
        made = {**{m: np.array([float(r[m]) for r in rows]) for m in study.METHODS}, "known_speeds": known}
        error = lambda w: {m: round(float(np.abs(v - actual)[w].sum() / actual[w].sum()), 4) for m, v in made.items()}
        out[by] = {"Whole window": {"error": error(slice(None))}}
        for name, (a, b) in PHASES.items():
            w = [i for i, r in enumerate(rows) if a <= r["friday"] <= b]
            speed = sum(float(rows[i]["moved"]) for i in w) / sum(float(rows[i]["expected"]) for i in w)
            out[by][name] = {"weeks": len(w), "speed": round(speed, 3), "error": error(w)}
    return out


def scenario_rows(path):
    """Recovery scenarios for full-review permits on every Friday in 2020 with an open caution."""
    import pandas as pd
    from revenue_engine.early_warning import CLOSE_AT, OPEN_AT, WINDOW, caution, recent_score, shortfall
    from revenue_engine.flow_forecast import FORWARD, LOST, weekly_table
    from revenue_engine.recovery import scenario_range, scenarios, speed_now, usual_miss
    start, monitor, score, last, until = study.PERIODS["shutdown"]
    permits, rows = study.load(path, until), []
    permits = permits[permits.kind.isin(study.REVIEW)]
    for by in ("value", "permits"):
        f = study.weekly_flows(permits, start, last, by)
        first = f["fridays"].get_loc(pd.Timestamp(monitor))
        # Shutdown forecasts have no matured errors of their own yet, so the usual miss comes from 2019.
        s2, m2, _, l2, u2 = study.PERIODS["steady"]
        past = study.load(path, u2)
        g = study.weekly_flows(past[past.kind.isin(study.REVIEW)], s2, l2, by)
        k = g["fridays"].get_loc(pd.Timestamp(m2))
        miss = usual_miss(study.forecasts(g, k)["flow"], g["actual"][k:])
        table = weekly_table(f["flows"][:first - 1].sum(0))
        moved, expected, variance = study.progress(f, first)
        lost = f["flows"][..., LOST].sum((1, 2)), (f["open"] * table[..., LOST]).sum((1, 2))
        z = [shortfall(*r) for r in zip(moved, expected, variance)]
        spread = max(1.0, float(np.std(z[:first - 1], ddof=1)))
        state = caution(recent_score([v / spread for v in z[first - 1:]], WINDOW), OPEN_AT, CLOSE_AT)
        for t in range(first, len(f["fridays"])):
            if state[t - first] and f["fridays"][t] >= pd.Timestamp(score):
                paths = scenarios(table, f["value"][t], speed_now(moved[:t], expected[:t]), speed_now(lost[0][:t], lost[1][:t]))
                low, high = scenario_range(paths, miss)
                rows.append(dict(by=by, friday=f["fridays"][t].date().isoformat(), actual=round(f["actual"][t]),
                                 **{n: round(v, 1) for n, v in zip(("back_0", "back_2", "back_4", "back_6", "not_yet"), paths)},
                                 low=round(low, 1), high=round(high, 1)))
    return rows


def plot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, sub, old, flow = "#18222d", "#526170", "#b4541a", "#006c5a"
    rows = scored("permits")
    day = [date.fromisoformat(r["friday"]) for r in rows]
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11.5, "text.color": ink, "axes.edgecolor": "#a5b1ba"})
    fig, (top, low) = plt.subplots(2, 1, figsize=(12, 8.2), dpi=150, sharex=True, height_ratios=(1, 1.7))
    fig.subplots_adjust(left=0.07, right=0.80, top=0.83, bottom=0.07, hspace=0.28)
    speed = [100 * float(r["moved"]) / float(r["expected"]) for r in rows]
    top.bar(day, speed, width=5, color="#a5b1ba")
    top.axhline(100, color=sub, lw=1, ls="--")
    top.text(1.01, 100, "Normal, 2018 to 2019", transform=top.get_yaxis_transform(), va="center", color=sub)
    top.set_ylim(0, 140)
    top.set_yticks([0, 50, 100], ["0%", "50%", "100%"])
    top.set_title("Permits moving forward each week, against normal", loc="left", fontsize=12.5)
    for key, color, style, name, width in (("original", old, (0, (5, 2)), "Original forecast", 2.2),
                                           ("flow", flow, "-", "Flow model", 2.6), ("actual", ink, "-", "What happened", 2.6)):
        y = [float(r[key]) for r in rows]
        low.plot(day, y, color=color, ls=style, lw=width)
    ends = {"What happened": (float(rows[-1]["actual"]), ink), "Original forecast": (float(rows[-1]["original"]), old),
            "Flow model": (float(rows[-1]["flow"]), flow)}
    for name, (y, color) in ends.items():
        low.text(1.01, y, name, transform=low.get_yaxis_transform(), va="center", color=color, fontweight="bold")
    low.set_ylim(0, 230)
    low.set_yticks([0, 50, 100, 150, 200])
    low.grid(axis="y", color="#e4e9ec", lw=0.8)
    low.set_axisbelow(True)
    low.set_title("Permits issued in the 60 days after each Friday", loc="left", fontsize=12.5)
    months = [date(2020, m, 1) for m in range(4, 13)]
    low.set_xticks(months, [m.strftime("%b") for m in months])
    for ax in (top, low):
        ax.tick_params(length=0, colors=sub)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
    fig.text(0.04, 0.945, "The model saw the shutdown. It could not see the reopening.", fontsize=19, fontweight="bold")
    fig.text(0.04, 0.905, "San Francisco full-review building permits, 41 Fridays from 20 March to 25 December 2020.", color=sub)
    fig.savefig("screenshots/permit-shutdown.png", facecolor="white")
    return fig


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("analyse", "scenarios", "plot"))
    parser.add_argument("--permits", type=Path)
    parser.add_argument("--output", type=Path)
    a = parser.parse_args(argv)
    if a.command == "plot":
        plot()
        return
    if not a.permits:
        parser.error(f"{a.command} needs --permits")
    if a.command == "scenarios":
        rows = scenario_rows(a.permits)
        for by in ("value", "permits"):
            mine = [r for r in rows if r["by"] == by]
            print(by, len(mine), "weeks,", sum(r["low"] <= r["actual"] <= r["high"] for r in mine), "inside the range")
        if a.output:
            with a.output.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        return
    text = json.dumps(analyse(a.permits), indent=2) + "\n"
    print(text)
    if a.output:
        a.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
