"""Test recovery scenarios on simulated businesses hit by a temporary shutdown.

  python scripts/recovery_study.py generate --first-seed 94001 --runs 60 --output results/recovery/weekly.csv
  python scripts/recovery_study.py evaluate --input results/recovery/weekly.csv
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contest_study as contest  # noqa: E402

ARMS = ("sudden", "gradual")      # how normal speed returns
RAMP = 8                          # weeks a gradual recovery takes
FIRST, WEEKS = contest.FIRST_MONITORED, contest.WEEKS
NAMES = ("back_0", "back_2", "back_4", "back_6", "not_yet")


def shock(seed):
    """Closing week, weeks closed and speed while closed. Different and reproducible for every business."""
    rng = np.random.default_rng([seed, 5])
    return int(rng.integers(22, 40)), int(rng.integers(4, 13)), float(rng.uniform(0.1, 0.5))


def weekly_speed(seed, arm):
    """Speed of the business clock in each calendar week."""
    start, closed, slow = shock(seed)
    speed = np.ones(WEEKS + 60)
    a = FIRST + start
    speed[a:a + closed] = slow
    if arm == "gradual":
        speed[a + closed:a + closed + RAMP] = slow + (1 - slow) * (np.arange(RAMP) + 1) / (RAMP + 1)
    return speed


def slow_clock(raw, speed):
    """Delay every event after a deal is created, as if work ran at the given weekly speed."""
    import pandas as pd
    origin = pd.Timestamp("2023-06-02")
    day = lambda s: (pd.to_datetime(s) - origin) / pd.Timedelta(days=1)
    before = 400.0  # deals created up to this many days before the first Friday
    edges = np.r_[-before, np.arange(len(speed) + 1) * 7.0]
    clock = np.r_[-before, np.r_[0, np.cumsum(speed * 7)]]
    created = day(raw["opportunities"].set_index("opportunity_id").created_at)

    def move(ids, when):
        c, d = created.loc[ids].to_numpy(), day(when).to_numpy()
        done = np.interp(c, edges, clock) + (d - c)
        later = np.where(done > clock[-1], edges[-1] + done - clock[-1], np.interp(done, clock, edges))
        return origin + pd.to_timedelta(np.floor(np.where(np.isnan(d), np.nan, later) + 1e-9), unit="D")

    out = {k: v.copy() for k, v in raw.items()}
    o, h, a = (out[k] for k in ("opportunities", "stage_history", "amount_history"))
    o["closed_at"] = move(o.opportunity_id, o.closed_at)
    h["entered_at"] = move(h.opportunity_id, h.entered_at)
    a["effective_at"] = move(a.opportunity_id, a.effective_at)
    return out


def rows_for(seed):
    import yaml
    from revenue_engine.early_warning import caution, recent_score, shortfall, WINDOW, OPEN_AT, CLOSE_AT
    from revenue_engine.flow_forecast import CALENDAR_PRIOR, FORWARD, LOST, flow_model, weekly_table
    from revenue_engine.recovery import scenarios, speed_now
    from revenue_engine.simulate import clean_for_model, generate
    cfg = yaml.safe_load(Path("config/scale20k.yaml").read_text(encoding="utf-8"))
    cfg["seed"] = seed
    cfg["simulation"].update(n_opportunities=2000, regime_shift_enabled=False)
    raw = clean_for_model(generate(cfg))
    quarter = contest.quarter_weeks()
    label = quarter[np.minimum(np.arange(WEEKS) + 1, WEEKS - 1)]
    rows = []
    for arm in ARMS:
        f = contest.count_flows(slow_clock(raw, weekly_speed(seed, arm)))
        opened, value, flows = (f[k].astype(float) for k in ("open", "value", "flows"))
        actual, made = contest.forecasts(f)
        table = weekly_table(flows[:FIRST - 1].sum(0))
        chance = np.stack([(table * FORWARD[:, None, :]).sum(-1), table[..., LOST]])
        expected = np.stack([(opened * c).sum((1, 2)) for c in chance])
        variance = (opened * chance[0] * (1 - chance[0])).sum((1, 2))
        seen = np.stack([(flows * FORWARD[None, :, None, :]).sum((1, 2, 3)), flows[..., LOST].sum((1, 2))])
        for q in np.unique(label):
            used = np.flatnonzero(label[:FIRST - 1] == q)
            factor = (seen[:, used].sum(1) + CALENDAR_PRIOR) / (expected[:, used].sum(1) + CALENDAR_PRIOR)
            expected[:, label == q] *= factor[:, None]
            variance[label == q] *= factor[0]
        z = [shortfall(*r) for r in zip(seen[0, :-1], expected[0, :-1], variance[:-1])]  # move seen on Friday t + 1
        spread = max(1.0, float(np.std(z[:FIRST - 1], ddof=1)))
        state = caution(recent_score([v / spread for v in z[FIRST - 1:]], WINDOW), OPEN_AT, CLOSE_AT)
        live = flow_model(opened, value, flows, f["won_before"], f["won_final"], FIRST, calendar=quarter)
        for i, t in enumerate(range(FIRST, WEEKS)):
            speeds = [speed_now(seen[k, :t], expected[k, :t]) for k in (0, 1)]
            paths = scenarios(table, value[t], *speeds, live[i]["price"])
            rows.append((seed, arm, i, int(state[i]), round(speeds[0], 4), round(actual[i]), round(made["original"][i]),
                         round(made["chain_recent"][i]), round(made["pace"][i]), round(made["flow"][i]), *map(round, paths)))
    return rows


FIELDS = ("seed", "arm", "week", "caution", "speed", "actual", "original", "chain_recent", "pace", "flow", *NAMES)


def generate_file(output, seeds, workers):
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="") as f, ProcessPoolExecutor(workers) as pool:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        for rows in pool.map(rows_for, seeds):
            writer.writerows(rows)
            f.flush()


def load(path):
    """Scored weeks: the caution is open and the closure has begun. Returns totals per business, scenario and measure."""
    from revenue_engine.recovery import BACK_IN, scenario_range, usual_miss
    runs = {}
    with Path(path).open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, strict=True):
            runs.setdefault((int(r["seed"]), r["arm"]), []).append(r)
    seeds, dates = sorted({s for s, _ in runs}), np.array([9 if b is None else b for b in BACK_IN])
    if set(runs) != {(s, a) for s in seeds for a in ARMS} or any(len(v) != 60 for v in runs.values()):
        raise ValueError("Incomplete study")
    out = {}
    for (seed, arm), rows in runs.items():
        start, closed, _ = shock(seed)
        # A gradual recovery has no single date. Its midpoint, four weeks after reopening, stands in for one.
        back = start + closed + (RAMP // 2 if arm == "gradual" else 0)
        actual, flow = (np.array([float(r[k]) for r in rows]) for k in ("actual", "flow"))
        t = {k: 0.0 for k in (*MEASURES, "actual", "weeks", "in_scenarios", "in_flow", "wide_scenarios", "wide_flow")}
        for w in range(start + 1, 60):
            if rows[w]["caution"] != "1":
                continue
            paths = [float(rows[w][n]) for n in NAMES]
            pick = lambda off: paths[int(np.abs(np.clip(back - w + off, 0, 9) - dates).argmin())]
            made = {"original": [float(rows[w]["original"])], "chain_recent": [float(rows[w]["chain_recent"])],
                    "flow": [flow[w]], "right_date": [pick(0)], "two_weeks_out": [pick(-2), pick(2)],
                    "four_weeks_out": [pick(-4), pick(4)]}
            for k, v in made.items():
                t[k] += np.mean([abs(f - actual[w]) for f in v])
            known = slice(0, w - 8)  # forecasts whose 60 days have passed
            low, high = scenario_range(paths, usual_miss(flow[known], actual[known]))
            gaps = np.sort(np.abs(actual[known] - flow[known]))
            radius = gaps[-(-(len(gaps) + 1) * 4 // 5) - 1]
            t["actual"] += actual[w]
            t["weeks"] += 1
            t["in_scenarios"] += low <= actual[w] <= high
            t["in_flow"] += max(0, flow[w] - radius) <= actual[w] <= flow[w] + radius
            t["wide_scenarios"] += high - low
            t["wide_flow"] += flow[w] + radius - max(0, flow[w] - radius)
        out[seed, arm] = t
    return seeds, out


MEASURES = ("original", "chain_recent", "flow", "right_date", "two_weeks_out", "four_weeks_out")
MARKS = {"right_date": -0.25, "two_weeks_out": -0.10, "four_weeks_out": 0.0}


def evaluate(path, draws=5000):
    seeds, totals = load(path)
    rng = np.random.default_rng(2026)
    picks = rng.integers(0, len(seeds), (draws, len(seeds)))
    result, checks = {}, {}
    for arm in ARMS:
        column = lambda k: np.array([totals[s, arm][k] for s in seeds], float)
        share = lambda a, b: float(column(a).sum() / column(b).sum())

        def spread(a, b):
            values = np.sort(column(a)[picks].sum(1) / column(b)[picks].sum(1))
            return float(values[int(.025 * draws) - 1]), float(values[int(.975 * draws) - 1])

        result[arm] = {"weeks": int(column("weeks").sum()), "businesses_cautioned": int((column("weeks") > 0).sum()),
                       "error": {k: round(share(k, "actual"), 4) for k in MEASURES},
                       "coverage": {k: round(share(f"in_{k}", "weeks"), 4) for k in ("scenarios", "flow")},
                       "width_against_flow": round(share("wide_scenarios", "wide_flow"), 4)}
        for k, mark in MARKS.items():
            low, high = spread(k, "flow")
            value = share(k, "flow") - 1
            checks[f"{arm}/{k}"] = {"value": round(value, 4), "interval_95": [round(low - 1, 4), round(high - 1, 4)],
                                    "passed": bool(value <= mark and high < 1)}
        low, high = spread("in_scenarios", "weeks")
        checks[f"{arm}/coverage"] = {"value": result[arm]["coverage"]["scenarios"], "interval_95": [round(low, 4), round(high, 4)],
                                     "passed": bool(share("in_scenarios", "weeks") >= 0.8)}
        checks[f"{arm}/width"] = {"value": result[arm]["width_against_flow"], "passed": bool(share("wide_scenarios", "wide_flow") <= 1.6)}
    return {"businesses": len(seeds), "checks": checks, **result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--first-seed", type=int, required=True)
    g.add_argument("--runs", type=int, required=True)
    g.add_argument("--workers", type=int, default=2)
    g.add_argument("--output", type=Path, required=True)
    e = sub.add_parser("evaluate")
    e.add_argument("--input", type=Path, required=True)
    e.add_argument("--output", type=Path)
    a = parser.parse_args(argv)
    if a.command == "evaluate":
        text = json.dumps(evaluate(a.input), indent=2) + "\n"
        print(text)
        if a.output:
            a.output.write_text(text, encoding="utf-8")
        return
    generate_file(a.output, range(a.first_seed, a.first_seed + a.runs), a.workers)


if __name__ == "__main__":
    main()
