"""Does watching large deals on their own catch a slowdown that the main caution misses?

The plan is in docs/large-deals-protocol.md. This runs the application's own code on simulated CRM histories.

  python scripts/large_deals_study.py generate --set practice --output build/large.csv
  python scripts/large_deals_study.py evaluate --input build/large.csv
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from datetime import date, timedelta
import json
from pathlib import Path
from statistics import mean
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contest_study as contest  # noqa: E402
import robustness_study as varied  # noqa: E402
from early_warning_study import change_week  # noqa: E402
from make_outlook_demo import history  # noqa: E402
from recovery_study import slow_clock  # noqa: E402
from revenue_engine import outlook as app  # noqa: E402

SETS = {"practice": (148001, 120), "test": (151001, 200)}
varied.SETS.update({f"large_{name}": seeds for name, seeds in SETS.items()})
SPEEDS = {"stable": 1.0, "large_at_60": 0.6, "large_at_30": 0.3}  # speed of the largest fifth of deals after the change
FIELDS = ("seed", "condition", "change", "watched", "all_deals", "large_deals")
START, WEEKS, SOON = date(2023, 6, 2), 60, 8
STAGE = {**{name: i for i, name in enumerate(app.DEMO_STAGES.split(","))}, "Closed Won": app.WON, "Closed Lost": app.LOST}


def generate(seed):
    import yaml
    from revenue_engine import simulate
    settings = varied.business(seed)
    cfg = yaml.safe_load(Path("config/scale20k.yaml").read_text(encoding="utf-8"))
    cfg["seed"] = seed
    cfg["simulation"].update(n_opportunities=settings.pop("n_opportunities"), shape={**settings, "post_loss_shift": 0.0}, regime_shift_enabled=False)
    return simulate.clean_for_model(simulate.generate(cfg))


def events(raw):
    """The history as `revenue-outlook` would read it from a CRM export: one row per change, up to the closing date."""
    out, closed = [], set()
    for deal, at, stage, amount in history(raw).itertuples(index=False):
        if deal not in closed:
            out.append((deal, at.date(), STAGE[stage], float(amount)))
            if STAGE[stage] >= app.WON:
                closed.add(deal)
    return out


def states(changes):
    """Whether each caution was open on each watched Friday."""
    last = START + timedelta(weeks=contest.FIRST_MONITORED + WEEKS)
    f = app.weekly([e for e in changes if e[1] <= last], last)
    n = len(f["open"])
    first, quarter = n - WEEKS, [app.quarter_week(f["start"] + timedelta(weeks=t)) for t in range(n)]
    everything, found = app.signal(f, first, quarter)["state"], app.largest(f, first)
    if not found:
        return everything, None
    try:
        return everything, app.signal(found[0], first, quarter)["state"]
    except app.InputError:
        return everything, None


def rows_for(seed):
    raw, change = generate(seed), change_week(seed)
    size = raw["opportunities"].set_index("opportunity_id").initial_amount
    big = set(size.index[size >= size.quantile(0.8)])
    rows = []
    for condition, speed in SPEEDS.items():
        clock = np.ones(contest.WEEKS + WEEKS)
        clock[contest.FIRST_MONITORED + change:] = speed
        slowed, mixed = slow_clock(raw, clock), {k: v.copy() for k, v in raw.items()}
        for table, column in (("stage_history", "entered_at"), ("amount_history", "effective_at")):
            mine = mixed[table].opportunity_id.isin(big)
            mixed[table][column] = mixed[table][column].where(~mine, slowed[table][column])
        everything, large = states(events(mixed))
        bits = lambda s: "".join("1" if x else "0" for x in s)
        rows.append((seed, condition, change, int(large is not None), bits(everything), bits(large or [False] * len(everything))))
    return rows


def starts(state):
    return sum(on and not before for before, on in zip([False, *state], state))


def evaluate(path):
    runs = {}
    with Path(path).open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, strict=True):
            a, b = ([c == "1" for c in r[k]] for k in ("all_deals", "large_deals"))
            runs[int(r["seed"]), r["condition"]] = dict(change=int(r["change"]), watched=r["watched"] == "1", all=a, large=b,
                                                         either=[x or y for x, y in zip(a, b)])
    seeds = sorted({s for s, _ in runs})
    if len(runs) != len(seeds) * len(SPEEDS):
        raise ValueError("Some businesses are missing a condition")
    soon = lambda s, condition, which: any(runs[s, condition][which][runs[s, condition]["change"]:][:SOON])
    late = lambda s, condition, which: any(runs[s, condition][which][runs[s, condition]["change"]:][:26])
    yearly = lambda s, which: starts(runs[s, "stable"][which]) * 52 / WEEKS
    rng = np.random.default_rng(2026)
    picks = rng.integers(0, len(seeds), (5000, len(seeds)))

    def summary(values, passed):
        v = np.array(values, float)
        low, high = np.quantile(v[picks].mean(1), (0.025, 0.975))
        return {"value": round(float(v.mean()), 4), "interval_95": [round(float(low), 4), round(float(high), 4)], "passed": bool(passed(v.mean(), low))}

    return {
        "businesses": len(seeds), "large_deals_could_be_watched": round(mean(runs[s, "stable"]["watched"] for s in seeds), 4),
        "checks": {
            "extra_share_flagged_within_8_weeks": summary([soon(s, "large_at_60", "either") - soon(s, "large_at_60", "all") for s in seeds],
                                                          lambda v, low: v >= 0.2 and low > 0),
            "false_cautions_per_year_large_deals": summary([yearly(s, "large") for s in seeds], lambda v, low: v <= 0.5),
            "false_cautions_per_year_either": summary([yearly(s, "either") for s in seeds], lambda v, low: v <= 1.2)},
        "false_cautions_per_year_all_deals": round(mean(yearly(s, "all") for s in seeds), 4),
        "flagged": {c: {f"{which}_within_{n}_weeks": round(mean(when(s, c, which) for s in seeds), 4)
                        for which in ("all", "large", "either") for n, when in ((8, soon), (26, late))} for c in SPEEDS}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate", help="Simulate businesses and record both cautions")
    g.add_argument("--set", choices=SETS, required=True)
    g.add_argument("--workers", type=int, default=2)
    g.add_argument("--output", type=Path, required=True, help="New file")
    e = sub.add_parser("evaluate", help="Apply the pass marks")
    e.add_argument("--input", type=Path, required=True)
    e.add_argument("--output", type=Path)
    a = parser.parse_args(argv)
    if a.command == "evaluate":
        text = json.dumps(evaluate(a.input), indent=2) + "\n"
        a.output.write_text(text, encoding="utf-8") if a.output else print(text, end="")
        return
    if a.output.exists():
        parser.error(f"{a.output} already exists")
    first, count = SETS[a.set]
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(a.workers) as pool, a.output.open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(FIELDS)
        for rows in pool.map(rows_for, range(first, first + count)):
            out.writerows(rows)
            f.flush()


if __name__ == "__main__":
    main()
