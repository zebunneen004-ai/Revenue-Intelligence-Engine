"""Rebuild the paired synthetic stress study from the repository root."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
import csv
from pathlib import Path

from revenue_engine.forecast_ranges import cents

SHIFT = "2026-04-03"
SEEDS = range(53001, 53021)
FIELDS = ("seed", "scenario", "issued", "stage_fils", "actual_fils")


def simulate_weekly(job):
    import yaml
    from revenue_engine.simulate import clean_for_model, generate
    from revenue_engine.snapshots import build_snapshots, leakage_errors

    seed, scenario = job
    cfg = yaml.safe_load(Path("config/scale20k.yaml").read_text(encoding="utf-8"))
    cfg["seed"] = seed
    cfg["simulation"].update(n_opportunities=2000, regime_shift_date=SHIFT,
                             regime_shift_enabled=(scenario == "shift"))
    e = cfg["evaluation"]
    if (date.fromisoformat(e["train_end"]) + timedelta(days=60) >= date.fromisoformat(e["test_start"])
            or date.fromisoformat(e["test_end"]) + timedelta(days=60) >
            date.fromisoformat(cfg["simulation"]["end_date"])):
        raise ValueError("Unmatured outcome window")
    snaps = build_snapshots(clean_for_model(generate(cfg)), cfg, 60)
    errors = leakage_errors(snaps, 60)
    if errors:
        raise ValueError(errors)
    train = snaps[snaps.era == "train"]
    test = snaps[snaps.era == "test"].copy()
    rates = train.groupby("stage").won_within_60.mean()
    test["point"] = test.amount * test.stage.map(rates).fillna(train.won_within_60.mean())
    if test[["point", "realized_revenue_60"]].isna().any().any():
        raise ValueError("Incomplete weekly data")
    totals = test.groupby("snapshot_date")[["point", "realized_revenue_60"]].sum()
    if len(totals) != 60:
        raise ValueError("Expected 60 weekly origins")
    return [(seed, scenario, day.date().isoformat(), cents(Decimal(str(point))),
             cents(Decimal(str(actual)))) for day, point, actual in totals.itertuples()]


def generate_archive(output, workers):
    jobs = [(s, scenario) for s in SEEDS for scenario in ("stable", "shift")]
    if output.exists():
        raise ValueError("Choose a new output file")
    rows = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for batch in pool.map(simulate_weekly, jobs):
            rows.extend(batch)
            print(*batch[0][:2], "complete", flush=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        writer.writerows(rows)


def score(weekly):
    """Evaluate the stage benchmark alone. Preserve whole seeds for comparisons."""
    from collections import defaultdict
    from revenue_engine.forecast_ranges import HORIZON, MIN_HISTORY, LEVELS, interval, evaluate, summarize

    by_seed = defaultdict(dict)
    with weekly.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("Bad weekly schema")
        for r in reader:
            key = int(r["seed"]), r["scenario"]
            day = date.fromisoformat(r["issued"])
            point, actual = int(r["stage_fils"]), int(r["actual_fils"])
            if None in r or min(point, actual) < 0 or day in by_seed[key]:
                raise ValueError("Invalid weekly row")
            by_seed[key][day] = point, actual
    if set(by_seed) != {(s, c) for s in SEEDS for c in ("stable", "shift")}:
        raise ValueError("Unpaired or unexpected simulations")
    dates = [date(2025, 8, 8) + timedelta(weeks=i) for i in range(60)]
    change = date.fromisoformat(SHIFT)
    results = []
    for (seed, scenario), weeks in sorted(by_seed.items()):
        if set(weeks) != set(dates):
            raise ValueError("Incomplete origins")
        groups = defaultdict(list)
        for day in dates:
            mature = [weeks[d][1] - weeks[d][0] for d in dates if d + HORIZON <= day]
            if len(mature) < MIN_HISTORY:
                continue
            point, actual = weeks[day]
            if day < change:
                phases = ("before",) if day + HORIZON < change else ("crossing",)
            else:
                phases = ("post", "first_9" if day < change + HORIZON else "later")
            for level in LEVELS:
                for policy, history in (("expanding", mature), ("frozen", mature[:MIN_HISTORY])):
                    bounds = interval(point, history, level)
                    row = {**evaluate(bounds, actual, level), "point": point, "actual": actual}
                    for phase in phases:
                        groups[level, policy, phase].append(row)
        for (level, policy, phase), block in groups.items():
            results.append(dict(seed=seed, scenario=scenario, target=level, policy=policy,
                                phase=phase, **summarize(block)))
    return results


def comparison(rows):
    """Paired empirical coverage difference, resampling seed pairs with replacement."""
    from random import Random
    from statistics import mean
    print("Target / policy / period / dates per seed / stable % / shift % / delta pp / 95% bootstrap pp")
    for level in (80, 90):
        for policy in ("expanding", "frozen"):
            for phase in ("before", "crossing", "first_9", "later", "post"):
                cells = {(r["seed"], r["scenario"]): r for r in rows
                         if (r["target"], r["policy"], r["phase"]) == (level, policy, phase)}
                sizes = {r["dates"] for r in cells.values()}
                if len(sizes) != 1:
                    raise ValueError("Unequal exposure by seed")
                n = sizes.pop()
                a, b = ([cells[s, c]["inside"] for s in SEEDS] for c in ("stable", "shift"))
                diff = [y-x for x, y in zip(a, b)]
                rng = Random(2026)
                draws = sorted(sum(rng.choices(diff, k=len(diff))) for _ in range(5000))
                lo, hi = [100*draws[i]/(len(diff)*n) for i in (124, 4874)]
                print(level, policy, phase, n, *(f"{100*mean(v)/n:.2f}" for v in (a, b, diff)),
                      f"[{lo:.2f}, {hi:.2f}]")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weekly", type=Path, default=Path("results/range_stress/weekly.csv"))
    parser.add_argument("--generate", action="store_true", help="Simulate into a new weekly file")
    parser.add_argument("--output", type=Path, help="Optional new per-seed summary CSV")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.generate:
        generate_archive(args.weekly, args.workers)
    rows = score(args.weekly)
    comparison(rows)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
