"""Would a speed for each stage improve the recovery range, and does the app notice when signing stops?

The plan and results are in docs/stage-speed.md. This runs the application's own code.

  python scripts/stage_speed_study.py generate --set practice --output build/stages.csv
  python scripts/stage_speed_study.py evaluate --input build/stages.csv
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from datetime import timedelta
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contest_study as contest  # noqa: E402
import large_deals_study as simulated  # noqa: E402
import robustness_study as varied  # noqa: E402
from revenue_engine import outlook as app  # noqa: E402

SETS = {"practice": (152001, 60), "test": (153001, 120)}
ARMS = ("stable", "even", "last_stage")  # nothing, every stage slows alike, or signing nearly stops while the earlier stages carry on
FIRST, WEEKS, SPEED_WEEKS, STAGE_PRIOR = contest.FIRST_MONITORED, 60, 2, 5.0
VERSIONS = ("one", "stage")  # one speed for all stages, or one for each
FIELDS = ("seed", "arm", "week", "since", "closed", "caution", "stopped", "actual", "flow", "miss", "back", "one_low", "one_high", "one_dated", "stage_low", "stage_high", "stage_dated")


def speed_by_stage(observed, expected, overall, weeks=SPEED_WEEKS, prior=STAGE_PRIOR):
    """The same measure for each stage, one row a week. A stage with few expected moves stays near the overall speed."""
    seen, normal = (np.asarray(x, float)[-weeks:].sum(0) for x in (observed, expected))
    return (seen + prior * overall) / (normal + prior)


def shock(seed, arm):
    """Closing week, weeks closed, and the speed of each stage while closed. Different and reproducible for every business."""
    rng = np.random.default_rng([seed, 11])
    start, closed, slow = int(rng.integers(22, 40)), int(rng.integers(4, 13)), float(rng.uniform(0.1, 0.5))
    early = float(rng.uniform(0.6, 1.0))
    if arm == "stable":
        return start, closed, np.ones(app.STAGES)
    return start, closed, np.full(app.STAGES, slow) if arm == "even" else np.r_[np.full(app.STAGES - 1, early), slow / 2]


def slow_stages(changes, speeds, start, closed):
    """Stretch each deal's wait in each stage by that stage's clock. Amounts keep the order they had."""
    day0, weeks = simulated.START, FIRST + WEEKS + 80
    edges, clocks = np.arange(weeks + 1) * 7.0, []
    for s in speeds:
        pace = np.ones(weeks)
        pace[FIRST + start:FIRST + start + closed] = s
        clocks.append(np.r_[0, np.cumsum(pace * 7)])
    out, last, now, before, held = [], None, 0.0, 0, 0
    for deal, day, stage, amount in changes:
        old = (day - day0).days
        if deal != last:
            last, now = deal, float(old)
        else:
            clock = clocks[held]
            done = (np.interp(now, edges, clock) if now >= 0 else now) + old - before
            now = float(np.interp(done, clock, edges)) if done >= 0 else done
        before, held = old, min(stage, app.STAGES - 1)
        out.append((deal, day0 + timedelta(days=int(now + 1e-9) if now >= 0 else int(np.floor(now))), stage, amount))
    return out


def rows_for(seed):
    varied_business = varied.business
    varied.business = lambda s, _=None: varied_business(s, SETS)
    try:
        changes = simulated.events(simulated.generate(seed))
    finally:
        varied.business = varied_business
    rows, last = [], simulated.START + timedelta(weeks=FIRST + WEEKS + 9)
    for arm in ARMS:
        start, closed, speeds = shock(seed, arm)
        f = app.weekly([e for e in slow_stages(changes, speeds, start, closed) if e[1] <= last], last)
        n = len(f["open"])
        first = n - 9 - WEEKS
        quarter = [app.quarter_week(f["start"] + timedelta(weeks=t)) for t in range(n)]
        s = app.signal(f, first, quarter)
        live = app.flow_model(f["open"], f["value"], f["flows"], f["won_before"], f["won_final"], first, calendar=quarter)
        for i in range(WEEKS):
            t = first + i
            found, open_now = app.signing(s["seen_by_stage"], s["expected_by_stage"], t), int(s["state"][i])
            row = [seed, arm, i, i - start, closed, open_now, "" if found is None else int(found["stopped"])]
            if arm == "stable" or i < start or not open_now:
                rows.append(row + [""] * (len(FIELDS) - len(row)))
                continue
            forward, lost = (app.speed_now(s["seen"][k, :t], s["expected"][k, :t]) for k in (0, 1))
            each = speed_by_stage(s["seen_by_stage"][:t], s["expected_by_stage"][:t], forward)
            done = range(first, t - 8)
            miss = app.usual_miss([live[j - first]["forecast"] for j in done], [f["actual"][j] for j in done])
            back = max(0, start + closed - i)
            row += [round(f["actual"][t]), round(live[i]["forecast"]), round(miss, 4), back]
            for speed in (forward, each):
                paths = app.scenarios(s["table"], f["value"][t], speed, lost, live[i]["price"])
                low, high = app.scenario_range(paths, miss)
                known = app.scenarios(s["table"], f["value"][t], speed, lost, live[i]["price"], back_in=(back,))[0]
                row += [round(low), round(high), round(known)]
            rows.append(row)
    return rows


def score(r, version):
    """The usual score for an 80% range: its width, plus ten times any miss. Lower is better."""
    low, high = r[f"{version}_low"], r[f"{version}_high"]
    return high - low + 10 * max(low - r["actual"], 0) + 10 * max(r["actual"] - high, 0)


def evaluate(path):
    """Each business counts the same. Intervals resample whole businesses."""
    runs = {}
    with Path(path).open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, strict=True):
            runs.setdefault(r["arm"], {}).setdefault(int(r["seed"]), []).append({k: float(v) if v else None for k, v in r.items() if k != "arm"})
    rng = np.random.default_rng(2026)
    picks = rng.integers(0, len(runs["even"]), (5000, len(runs["even"])))
    ci = lambda v: [round(float(q), 4) for q in np.quantile(v, (0.025, 0.975))]

    def share(values):
        v = np.array(values, float)
        return {"value": round(float(v.mean()), 4), "interval_95": ci(v[picks].mean(1))}

    flag = lambda r: bool(r["caution"] and r["stopped"])
    ever = lambda arm: [any(flag(r) for r in rows if 0 <= r["since"] <= r["closed"] + 4) for rows in runs[arm].values()]
    starts = [sum(flag(b) and not flag(a) for a, b in zip([{"caution": 0, "stopped": 0}, *rows], rows)) * 52 / WEEKS for rows in runs["stable"].values()]
    checks = {"flagged_when_signing_stops": share(ever("last_stage")), "flagged_when_every_stage_slows": share(ever("even")),
              "false_flags_per_year": share(starts)}
    checks["flagged_when_signing_stops"]["passed"] = checks["flagged_when_signing_stops"]["value"] >= 0.8
    checks["flagged_when_every_stage_slows"]["passed"] = checks["flagged_when_every_stage_slows"]["value"] <= 0.1
    checks["false_flags_per_year"]["passed"] = checks["false_flags_per_year"]["value"] <= 0.1
    out = {"businesses": len(runs["even"]), "warning": checks, "ranges": {}}
    for arm in ARMS[1:]:
        table = []
        for rows in runs[arm].values():
            rows = [r for r in rows if r["actual"] is not None]
            if rows:
                total = max(sum(r["actual"] for r in rows), 1)
                table.append([[np.mean([r[f"{v}_low"] <= r["actual"] <= r[f"{v}_high"] for r in rows]), sum(score(r, v) for r in rows) / total,
                               sum(r[f"{v}_high"] - r[f"{v}_low"] for r in rows) / total,
                               sum(abs(r[f"{v}_dated"] - r["actual"]) for r in rows) / total] for v in VERSIONS])
        x = np.array(table)
        some = x[rng.integers(0, len(x), (5000, len(x)))].mean(1)
        out["ranges"][arm] = {name: {"one_speed": round(float(x[:, 0, k].mean()), 4), "stage_speeds": round(float(x[:, 1, k].mean()), 4),
                                     "change": round(float(x[:, 1, k].mean() / x[:, 0, k].mean() - 1), 4), "interval_95": ci(some[:, 1, k] / some[:, 0, k] - 1)}
                              for k, name in enumerate(("inside", "range_score", "width", "error_with_true_date"))}
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate", help="Simulate businesses and forecast under each caution")
    g.add_argument("--set", choices=SETS, required=True)
    g.add_argument("--workers", type=int, default=2)
    g.add_argument("--output", type=Path, required=True, help="New file")
    e = sub.add_parser("evaluate", help="Summarise both versions")
    e.add_argument("--input", type=Path, required=True)
    e.add_argument("--output", type=Path)
    a = parser.parse_args(argv)
    if a.command == "evaluate":
        text = json.dumps(evaluate(a.input), indent=2) + "\n"
        a.output.write_text(text, encoding="utf-8") if a.output else print(text, end="")
        return
    first, count = SETS[a.set]
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open("x", encoding="utf-8", newline="") as f, ProcessPoolExecutor(a.workers) as pool:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(FIELDS)
        for rows in pool.map(rows_for, range(first, first + count)):
            out.writerows(rows)
            f.flush()


if __name__ == "__main__":
    main()
