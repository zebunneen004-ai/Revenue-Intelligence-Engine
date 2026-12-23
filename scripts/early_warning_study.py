"""Simulate weekly deal progress, then score the frozen caution rule and pace adjustment.

Run from the repository root:
  python scripts/early_warning_study.py generate --first-seed 82001 --runs 60 --output build/weekly.csv
  python scripts/early_warning_study.py evaluate --input results/early_warning/weekly.csv
Evaluation needs only the standard library.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
from random import Random
from statistics import mean, median

FIELDS = ("seed", "arm", "change", "friday", "open_last_week", "progressed", "expected", "variance",
          "calendar", "forecast_fils", "actual_fils")
FRIDAYS = [date(2025, 8, 8) + timedelta(weeks=i) for i in range(60)]
# (conversion multiplier, cycle-time multiplier) after the change date
SHOCKS = {"small": (0.95, 1.05), "medium": (0.90, 1.10), "large": (0.82, 1.22)}
SEASON = {"summer_wait_multiplier": 1.15, "quarter_end_pull_probability": 0.5}
ARMS = ("stable", "seasonal", "small", "medium", "large", "seasonal_medium", "discount")
DISCOUNT = 0.8  # the blind-spot arm: deals move normally but wins close 20% lower
PRIOR = 40  # expected moves used to steady each quarterly factor, about two weeks of activity
CHANGE_WEEKS = range(22, 43)  # 9 January to 29 May 2026


def change_week(seed):
    """A different, reproducible change date for every simulated business."""
    return CHANGE_WEEKS[(seed * 7919) % len(CHANGE_WEEKS)]


def simulate(job):
    import pandas as pd
    import yaml
    from revenue_engine.forecast_ranges import cents
    from revenue_engine.simulate import clean_for_model, generate
    from revenue_engine.snapshots import STAGE_ORDER, build_snapshots, leakage_errors

    seed, arm = job
    change = FRIDAYS[change_week(seed)]
    shock = SHOCKS.get(arm.removeprefix("seasonal_"))
    cfg = yaml.safe_load(Path("config/scale20k.yaml").read_text(encoding="utf-8"))
    cfg["seed"] = seed
    sim = cfg["simulation"]
    sim.update(n_opportunities=2000, regime_shift_date=change.isoformat(), regime_shift_enabled=bool(shock))
    if shock:
        sim.update(regime_post_conversion_multiplier=shock[0], regime_post_cycle_multiplier=shock[1])
    if arm.startswith("seasonal"):
        sim["seasonality"] = SEASON
    ev = cfg["evaluation"]
    # Use every Friday before monitoring starts as progress history. The forecast's own win
    # rates still come from the original training year. The extra Friday supplies the first
    # at-risk deals.
    ev.update(validation_start="2024-07-05", validation_end="2025-07-18",
              calibration_start="2025-07-25", calibration_end="2025-07-25", test_start="2025-08-01")
    raw = clean_for_model(generate(cfg))
    raw["activities"] = raw["activities"].iloc[:0]  # unused here, and slow to summarise
    if arm == "discount":
        won = raw["opportunities"].loc[lambda o: (o.final_status == "Closed Won") & (o.closed_at >= pd.Timestamp(change))]
        last = raw["amount_history"].sort_values(["opportunity_id", "effective_at"]).groupby("opportunity_id").amount.last()
        cut = pd.DataFrame({"opportunity_id": won.opportunity_id, "effective_at": won.closed_at,
                            "amount": (won.opportunity_id.map(last) * DISCOUNT).round(2), "reason": "discount"})
        raw["amount_history"] = pd.concat([raw["amount_history"], cut], ignore_index=True)
    frame = build_snapshots(raw, cfg, 60)
    if problems := leakage_errors(frame, 60):
        raise ValueError(problems)
    train, test = (frame.loc[frame.era == era].copy() for era in ("train", "test"))
    rates = train.groupby("stage").won_within_60.mean()
    test["point"] = test.amount * test.stage.map(rates).fillna(train.won_within_60.mean())
    totals = test.groupby("snapshot_date")[["point", "realized_revenue_60"]].sum()

    # Did each deal open last Friday sit in a later stage, or won, by this Friday?
    pairs = frame[["opportunity_id", "snapshot_date", "stage", "stage_age_days"]].copy()
    pairs["friday"] = pairs.snapshot_date + pd.Timedelta(days=7)
    pairs = pairs.loc[pairs.friday <= pd.Timestamp(ev["test_end"])]
    events = (raw["stage_history"].sort_values(["entered_at", "event_index"])
              .rename(columns={"stage": "end_stage"})[["opportunity_id", "end_stage", "entered_at"]])
    pairs = pd.merge_asof(pairs.sort_values("friday"), events, by="opportunity_id",
                          left_on="friday", right_on="entered_at", direction="backward")
    end = pairs.end_stage.map({**STAGE_ORDER, "Closed Won": 4, "Closed Lost": -1})
    if end.isna().any():
        raise ValueError("Unknown stage")
    pairs["progress"] = (end > pairs.stage.map(STAGE_ORDER)).astype(int)
    pairs["age_band"] = pd.cut(pairs.stage_age_days, [-1, 6, 13, 27, 55, float("inf")], labels=False)
    monitored = pairs.friday >= pd.Timestamp(FRIDAYS[0])
    group = ["stage", "age_band"]
    cells = pairs.loc[~monitored].groupby(group).progress.agg(["sum", "size"])
    base = pairs.loc[~monitored].groupby("stage").progress.mean()
    pairs = pairs.join(cells, on=group)
    # Shrink sparse age bands toward their stage's own rate.
    pairs["p"] = (pairs["sum"].fillna(0) + 10 * pairs.stage.map(base)) / (pairs["size"].fillna(0) + 10)
    pairs["v"] = pairs.p * (1 - pairs.p)
    weekly = pairs.groupby("friday").agg(n=("progress", "size"), y=("progress", "sum"), mu=("p", "sum"), v=("v", "sum"))

    # Learn the usual rhythm within a quarter from the same history.
    week = [(d - (d - pd.offsets.QuarterEnd(1))).days // 7 for d in weekly.index]
    weekly["week"] = [min(w, 12) for w in week]
    past = weekly.loc[weekly.index < pd.Timestamp(FRIDAYS[0])].groupby("week")[["y", "mu"]].sum()
    weekly["calendar"] = weekly.week.map((past.y + PRIOR) / (past.mu + PRIOR))
    weekly = weekly.loc[weekly.index >= pd.Timestamp(FRIDAYS[0])]
    if len(weekly) != 60 or weekly.isna().any().any():
        raise ValueError("Missing weekly signal")
    return [(seed, arm, change.isoformat() if shock or arm == "discount" else "", r.Index.date().isoformat(), r.n, r.y, f"{r.mu:.6f}",
             f"{r.v:.6f}", f"{r.calendar:.6f}", cents(Decimal(str(r.point))), cents(Decimal(str(r.realized_revenue_60))))
            for r in weekly.join(totals).itertuples()]


def generate_file(output, seeds, workers):
    with output.open("x", encoding="utf-8", newline="") as f, ProcessPoolExecutor(workers) as pool:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        for rows in pool.map(simulate, [(s, a) for s in seeds for a in ARMS]):
            writer.writerows(rows)
            f.flush()


def low_misses(forecast, actual):
    """Did revenue land below the expanding 80% range? None until 12 results have matured."""
    out, errors = [], [abs(a - f) for f, a in zip(forecast, actual)]
    for i in range(60):
        known = sorted(errors[:max(0, i - 8)])  # 60 days take nine Fridays to elapse
        if len(known) < 12:
            out.append(None)
            continue
        radius = known[-(-(len(known) + 1) * 4 // 5) - 1]
        low, high = max(0, forecast[i] - radius), forecast[i] + radius
        out.append((actual[i] < low, low <= actual[i] <= high, high - low))
    return out


def load(path):
    """One record per simulated business and scenario, with the frozen rule applied."""
    from revenue_engine.early_warning import monitor
    rows = {}
    with Path(path).open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("Unexpected columns")
        for r in reader:
            rows.setdefault((int(r["seed"]), r["arm"]), []).append(r)
    seeds = sorted({s for s, _ in rows})
    if set(rows) != {(s, a) for s in seeds for a in ARMS}:
        raise ValueError("Every business needs every scenario")
    runs = {}
    for (seed, arm), weeks in rows.items():
        if [w["friday"] for w in weeks] != [d.isoformat() for d in FRIDAYS]:
            raise ValueError("Missing or repeated weeks")
        moved, raw, var, cal = zip(*((int(w["progressed"]), float(w["expected"]), float(w["variance"]),
                                      float(w["calendar"])) for w in weeks))
        expected = [m * c for m, c in zip(raw, cal)]
        # sum(p) - sum(p * (1 - p)) is sum(p squared), so the calendar factor can be applied exactly.
        variance = [e - (m - v) * c * c for e, m, v, c in zip(expected, raw, var, cal)]
        state, speed = zip(*monitor(moved, expected, variance))
        forecast = [int(w["forecast_fils"]) for w in weeks]
        actual = [int(w["actual_fils"]) for w in weeks]
        adjusted = [f * s for f, s in zip(forecast, speed)]
        first = change_week(seed) + 1
        plain, fixed = low_misses(forecast, actual)[first:], low_misses(adjusted, actual)[first:]
        after = list(state[first:])
        runs[seed, arm] = dict(
            openings=sum(on and not before for before, on in zip((False, *state), state)) * 52 / 57,
            weeks_to_flag=after.index(True) + 1 if any(after) else None,
            share_flagged=mean(after),
            flags=[(on, m[0]) for on, m in zip(after, plain)],
            actual=sum(actual[first:]), forecast=sum(forecast[first:]), adjusted=sum(adjusted[first:]),
            error=sum(abs(f - a) for f, a in zip(forecast[first:], actual[first:])),
            adjusted_error=sum(abs(f - a) for f, a in zip(adjusted[first:], actual[first:])),
            inside=mean(m[1] for m in plain), adjusted_inside=mean(m[1] for m in fixed),
            width=mean(m[2] for m in plain), adjusted_width=mean(m[2] for m in fixed))
    return seeds, runs


def miss_ratio(runs, seeds):
    """Low misses under caution against low misses when clear, half stable and half slowdown."""
    tally = {True: [0, 0], False: [0, 0]}
    for arm, weight in (("stable", 2), ("medium", 1), ("large", 1)):
        for s in seeds:
            for on, missed in runs[s, arm]["flags"]:
                tally[on][0] += weight * missed
                tally[on][1] += weight
    on, off = (a / b if b else 0 for a, b in (tally[True], tally[False]))
    return on, off, on / off if off else float("inf")


def interval(statistic, seeds, draws=2000):
    """95% percentile interval, resampling whole simulated businesses."""
    rng = Random(2026)
    values = sorted(statistic(rng.choices(seeds, k=len(seeds))) for _ in range(draws))
    return [values[int(draws * 0.025)], values[int(draws * 0.975) - 1]]


def evaluate(path):
    seeds, runs = load(path)
    total = lambda arm, key, chosen: sum(runs[s, arm][key] for s in chosen)
    rate = lambda arm: lambda chosen: mean(runs[s, arm]["openings"] for s in chosen)
    quick = lambda arm: lambda chosen: mean((runs[s, arm]["weeks_to_flag"] or 99) <= 8 for s in chosen)
    change = lambda arm: lambda chosen: total(arm, "adjusted_error", chosen) / total(arm, "error", chosen) - 1
    checks = {
        "false_cautions_per_year_stable": (rate("stable"), lambda v, ci: v <= 1),
        "false_cautions_per_year_seasonal": (rate("seasonal"), lambda v, ci: v <= 1),
        "large_slowdown_flagged_within_8_weeks": (quick("large"), lambda v, ci: v >= 0.8),
        "low_miss_ratio_caution_vs_clear": (lambda c: miss_ratio(runs, c)[2], lambda v, ci: v >= 1.5 and ci[0] > 1),
        "error_change_after_large_slowdown": (change("large"), lambda v, ci: v <= -0.2),
        "error_change_when_stable": (change("stable"), lambda v, ci: v <= 0.05),
    }
    out = {"businesses": len(seeds), "checks": {}, "scenarios": {}}
    for name, (statistic, passed) in checks.items():
        value, ci = statistic(seeds), interval(statistic, seeds)
        out["checks"][name] = {"value": round(value, 4), "interval_95": [round(c, 4) for c in ci],
                               "passed": bool(passed(value, ci))}
    on, off, _ = miss_ratio(runs, seeds)
    out["low_miss_rate"] = {"under_caution": round(on, 4), "clear": round(off, 4)}
    for arm in ARMS:
        flagged = [runs[s, arm]["weeks_to_flag"] for s in seeds]
        actual = total(arm, "actual", seeds)
        out["scenarios"][arm] = {
            "flagged_within_8_weeks": round(quick(arm)(seeds), 4),
            "median_weeks_to_flag": None if (m := median(w or 99 for w in flagged)) >= 60 else m,
            "share_of_weeks_under_caution": round(mean(runs[s, arm]["share_flagged"] for s in seeds), 4),
            **{f"{prefix}{name}": round(value, 4) for prefix, point, err, inside in
               (("", "forecast", "error", "inside"), ("adjusted_", "adjusted", "adjusted_error", "adjusted_inside"))
               for name, value in (("bias", total(arm, point, seeds) / actual - 1),
                                   ("error", total(arm, err, seeds) / actual),
                                   ("coverage", mean(runs[s, arm][inside] for s in seeds)))},
            "average_actual_aed": round(actual / sum(len(runs[s, arm]["flags"]) for s in seeds) / 100),
            "width_change": round(mean(runs[s, arm]["adjusted_width"] for s in seeds)
                                  / mean(runs[s, arm]["width"] for s in seeds) - 1, 4)}
    return out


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
    if a.command == "generate":
        generate_file(a.output, range(a.first_seed, a.first_seed + a.runs), a.workers)
        return
    text = json.dumps(evaluate(a.input), indent=2) + "\n"
    print(text)
    if a.output:
        a.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
