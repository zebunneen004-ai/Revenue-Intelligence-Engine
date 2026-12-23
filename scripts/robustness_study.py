"""Does the flow model's lead survive when the simulated businesses differ from one another?

The plan is in docs/robustness-protocol.md. Read it before running the test seeds.

  python scripts/robustness_study.py generate --set practice --output runs/practice.csv
  python scripts/robustness_study.py evaluate --input runs/practice.csv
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
from early_warning_study import SHOCKS, change_week  # noqa: E402
from recovery_study import slow_clock  # noqa: E402

SETS = {"practice": (149001, 40), "test": (150001, 200)}
CONDITIONS = ("stable", "slowdown", "large_deals_slow", "more_losses", "stop")
METHODS = (*contest.METHODS, "average", "refreshed_by_age", "average_levelled", "flow_levelled")
FIELDS = ("seed", "condition", "week", "actual", *METHODS)
WEEKS = 60  # scored Fridays available after monitoring starts
BIG_DEAL_SPEED = 0.6            # speed of the largest fifth of deals after the change
LOSS_SHIFT = 0.6                # added to the log-odds of losing after the change
STOP_WEEKS, STOP_SPEED = 8, 0.1
CLEARLY_OFF = 0.10              # past forecasts less than this far off, in total, are not corrected

# How the businesses differ: lowest, highest, and whether the scale is multiplicative.
VARIED = {
    "n_opportunities": (1000, 6000, True),
    "stage_days": (0.5, 2.0, True),
    "amount_sigma": (0.4, 1.2, False),
    "win_shift": (-0.5, 0.5, False),
    "large_deal_days": (0.0, 0.3, False),
    "hidden_quality": (0.0, 1.5, False),
}


def business(seed, sets=SETS):
    """The settings of one business. A Latin hypercube spreads every setting evenly over its range."""
    for first, count in sets.values():
        if first <= seed < first + count:
            break
    else:
        raise ValueError(f"Seed {seed} belongs to neither the practice set nor the test set")
    rng = np.random.default_rng(first)
    share = np.stack([(rng.permutation(count) + rng.random(count)) / count for _ in VARIED], 1)[seed - first]
    out = {}
    for (name, (low, high, multiplies)), u in zip(VARIED.items(), share):
        out[name] = float(low * (high / low) ** u if multiplies else low + (high - low) * u)
    out["n_opportunities"] = round(out["n_opportunities"])
    return out


def histories(seed):
    """Weekly flows of one business under each condition."""
    import yaml
    from revenue_engine.simulate import clean_for_model, generate

    settings = business(seed)
    volume = settings.pop("n_opportunities")
    change = change_week(seed)

    def history(conversion=1.0, cycle=1.0, losses=0.0):
        cfg = yaml.safe_load(Path("config/scale20k.yaml").read_text(encoding="utf-8"))
        cfg["seed"] = seed
        changed = (conversion, cycle, losses) != (1.0, 1.0, 0.0)
        cfg["simulation"].update(
            n_opportunities=volume, shape={**settings, "post_loss_shift": losses}, regime_shift_enabled=changed,
            regime_shift_date=contest.FRIDAYS[change].isoformat(),
            regime_post_conversion_multiplier=conversion, regime_post_cycle_multiplier=cycle)
        return clean_for_model(generate(cfg))

    def clock(speed, weeks=None):
        out = np.ones(contest.WEEKS + WEEKS)
        start = contest.FIRST_MONITORED + change
        out[start:None if weeks is None else start + weeks] = speed
        return out

    stable = history()
    slowed = slow_clock(stable, clock(BIG_DEAL_SPEED))
    first_amount = stable["opportunities"].set_index("opportunity_id").initial_amount
    big = set(first_amount.index[first_amount >= first_amount.quantile(0.8)])
    mixed = {k: v.copy() for k, v in stable.items()}
    for table, column in (("opportunities", "closed_at"), ("stage_history", "entered_at"), ("amount_history", "effective_at")):
        mine = mixed[table].opportunity_id.isin(big)
        mixed[table][column] = mixed[table][column].where(~mine, slowed[table][column])
    yield "stable", contest.count_flows(stable)
    yield "slowdown", contest.count_flows(history(*SHOCKS["large"]))
    yield "large_deals_slow", contest.count_flows(mixed)
    yield "more_losses", contest.count_flows(history(losses=LOSS_SHIFT))
    yield "stop", contest.count_flows(slow_clock(stable, clock(STOP_SPEED, STOP_WEEKS)))


def refreshed_by_age(f):
    """Win rate by stage and weeks in stage over the last 26 completed weeks, steadied toward the stage's rate."""
    opened, value, paid = (f[k].astype(float) for k in ("open", "value", "paid"))
    training = slice(0, 57)
    original = paid[training].sum((0, 2)) / opened[training].sum((0, 2))
    out = []
    for t in range(contest.FIRST_MONITORED, contest.WEEKS):
        w = slice(t - 8 - contest.RECENT, t - 8)
        won, seen = paid[w].sum(0), opened[w].sum(0)
        stage = (won.sum(1) + 10 * original) / (seen.sum(1) + 10)
        out.append((value[t] * (won + 10 * stage[:, None]) / (seen + 10)).sum())
    return np.array(out)


def levels(f):
    """Actual revenue over forecast, for every forecast whose 60 days were over when monitoring began.

    Win chances are learned by counting deals. If large deals win less often or more slowly, the forecast in money
    is too high by about the same share every week, and history shows by how much. One number each for the chain and
    for the original win rates. Neither is updated later.
    """
    from revenue_engine.flow_forecast import weekly_table, win_chance
    opened, value, flows, paid, actual = (f[k].astype(float) for k in ("open", "value", "flows", "paid", "actual"))
    done, training = slice(0, contest.FIRST_MONITORED - 8), slice(0, 57)
    chance = win_chance(weekly_table(flows[:contest.FIRST_MONITORED - 1].sum(0)))
    original = paid[training].sum((0, 2)) / opened[training].sum((0, 2))
    return tuple(ratio if abs(ratio - 1) >= CLEARLY_OFF else 1.0 for ratio in (
        actual[done].sum() / (value[done] * chance).sum(), actual[done].sum() / (value[done].sum(2) @ original).sum()))


def rows_for(seed):
    rows = []
    for condition, f in histories(seed):
        actual, made = contest.forecasts(f)
        chain, rates = levels(f)
        made["flow_levelled"] = made["flow"] * chain
        made["average_levelled"] = (made["pace"] * rates + made["chain_recent"] * chain) / 2
        made["average"] = (made["pace"] + made["chain_recent"]) / 2
        made["refreshed_by_age"] = refreshed_by_age(f)
        rows += [(seed, condition, i, round(actual[i]), *(round(made[m][i]) for m in METHODS)) for i in range(WEEKS)]
    return rows


def generate(output, seeds, workers):
    """Write whole businesses, so an interrupted run resumes with the same command."""
    done = set()
    if output.exists():
        with output.open(encoding="utf-8", newline="") as f:
            kept = list(csv.reader(f))
        if not kept or tuple(kept[0]) != FIELDS:
            raise ValueError(f"{output} is not a robustness file. Choose another name")
        done = {int(r[0]) for r in kept[1:]}
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(",".join(FIELDS) + "\n", encoding="utf-8")
    todo = [s for s in seeds if s not in done]
    with ProcessPoolExecutor(workers) as pool:
        for n, rows in enumerate(pool.map(rows_for, todo), 1):
            with output.open("a", encoding="utf-8", newline="") as f:
                csv.writer(f, lineterminator="\n").writerows(rows)
            print(f"{n} of {len(todo)} businesses", flush=True)


def load(path):
    """Error, bias, range coverage and range score for each business, condition and method.

    Everything is a share of that business's own revenue, so a large business counts no more than a small one.
    """
    runs = {}
    with Path(path).open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, strict=True):
            runs.setdefault((int(r["seed"]), r["condition"]), []).append([float(r[k]) for k in FIELDS[3:]])
    seeds = sorted({s for s, _ in runs})
    if set(runs) != {(s, c) for s in seeds for c in CONDITIONS} or any(len(v) != WEEKS for v in runs.values()):
        raise ValueError("Incomplete file. Run the same generate command again to finish it")
    out = {k: np.zeros((len(seeds), len(CONDITIONS), len(METHODS))) for k in ("error", "bias", "inside", "range_score")}
    for (seed, condition), values in runs.items():
        at, v = (seeds.index(seed), CONDITIONS.index(condition)), np.array(values)
        gap, first = v[:, 1:] - v[:, :1], change_week(seed) + 1
        revenue = v[first:, 0].sum()
        out["error"][at] = np.abs(gap[first:]).sum(0) / revenue
        out["bias"][at] = gap[first:].sum(0) / revenue
        inside, points = [], []
        for t in range(first, WEEKS):
            known = np.sort(np.abs(gap[:t - 8]), 0)  # only forecasts whose 60 days are over
            radius = known[-(-(len(known) + 1) * 4 // 5) - 1]
            low, high = np.maximum(0, v[t, 1:] - radius), v[t, 1:] + radius
            miss = np.maximum(0, low - v[t, 0]) + np.maximum(0, v[t, 0] - high)
            inside.append(miss == 0)
            points.append(high - low + 10 * miss)  # interval score for an 80% range: width plus 2 / 0.2 times the miss
        out["inside"][at] = np.mean(inside, 0)
        out["range_score"][at] = np.sum(points, 0) / revenue
    return seeds, out


def evaluate(path):
    seeds, x = load(path)
    n, m, c = len(seeds), METHODS.index, CONDITIONS.index
    draws = np.random.default_rng(2027).integers(0, n, (5000, n))
    overall = x["error"].mean(1)

    def compare(ours, theirs):
        """Extra error of ours, as a share of theirs. Whole businesses are resampled."""
        ratios = np.sort(ours[draws].mean(1) / theirs[draws].mean(1) - 1)
        return round(float(ours.mean() / theirs.mean() - 1), 4), [round(float(ratios[i]), 4) for i in (124, 4874)]

    def check(name, rival):
        value, interval = compare(overall[:, m(name)], overall[:, m(rival)])
        better = round(float((overall[:, m(name)] < overall[:, m(rival)]).mean()), 4)
        return {"value": value, "interval_95": interval, "share_of_businesses_better": better,
                "passed": bool(interval[1] < 0 and better >= 0.6)}

    def harmless(name):
        value, interval = compare(x["error"][:, c("stable"), m(name)], x["error"][:, c("stable"), m("original")])
        return {"value": value, "interval_95": interval, "passed": bool(value <= 0.02)}

    table = lambda values: {k: {name: round(float(values[i, j]), 4) for j, name in enumerate(METHODS)} for i, k in enumerate(CONDITIONS)}
    known = [name for name, (first, count) in SETS.items() if seeds == list(range(first, first + count))]
    return {
        "set": known[0] if known else "part of a set, so not a result",
        "businesses": n,
        "checks": {"flow_against_average": check("flow", "average"),
                   "levelled_against_flow": check("flow_levelled", "flow"),
                   "levelled_against_levelled_average": check("flow_levelled", "average_levelled"),
                   "stable_flow_against_original": harmless("flow"),
                   "stable_levelled_against_original": harmless("flow_levelled")},
        "overall_error": {k: round(float(overall[:, j].mean()), 4) for j, k in enumerate(METHODS)},
        "levelled_against_each": {k: compare(overall[:, m("flow_levelled")], overall[:, m(k)]) for k in METHODS if k != "flow_levelled"},
        "error": table(x["error"].mean(0)), "bias": table(x["bias"].mean(0)),
        "inside_80_range": table(x["inside"].mean(0)), "range_score": table(x["range_score"].mean(0)),
        "flow_levelled_error_across_businesses": {
            k: [round(float(q), 4) for q in np.quantile(x["error"][:, i, m("flow_levelled")], (0.1, 0.5, 0.9))] for i, k in enumerate(CONDITIONS)},
    }


PERIODS = ((0, 26), (26, 52), (52, 78), (78, contest.FIRST_MONITORED - 8))  # weeks of history before monitoring


def high_or_low(seed):
    """How far the plain chain ran too high in one stable business: by number, by value, and by value in each period."""
    from revenue_engine.flow_forecast import weekly_table, win_chance
    f = next(histories(seed))[1]
    opened, value, flows, paid, actual = (f[k].astype(float) for k in ("open", "value", "flows", "paid", "actual"))
    chance = win_chance(weekly_table(flows[:contest.FIRST_MONITORED - 1].sum(0)))
    after = slice(contest.FIRST_MONITORED, contest.WEEKS)
    by_value = lambda w: float((value[w] * chance).sum() / actual[w].sum() - 1)
    return float((opened[after] * chance).sum() / paid[after].sum() - 1), by_value(after), [by_value(slice(*p)) for p in PERIODS]


def explain(workers):
    """Why forecasts run high when businesses differ. Practice businesses only."""
    first, count = SETS["practice"]
    seeds = range(first, first + count)
    with ProcessPoolExecutor(workers) as pool:
        number, value, history = zip(*pool.map(high_or_low, seeds))
    number, value, history = map(np.array, (number, value, history))
    slower = np.array([business(s)["large_deal_days"] for s in seeds]) >= np.mean(VARIED["large_deal_days"][:2])
    share = lambda v: round(float(v.mean()), 4)
    return {"set": "practice", "by_number": share(number), "by_value": share(value),
            "by_value_when_large_deals_are_barely_slower": share(value[~slower]),
            "by_value_when_large_deals_are_much_slower": share(value[slower]),
            "by_value_in_each_period_of_history": [share(h) for h in history.T]}


def contest_level(job):
    """The correction one business from the method contest would have had. Its history ends before any change."""
    seed, arm = job
    return levels(contest.simulate(job)[1][arm])[0]


def cost(workers):
    """What the correction costs where large and small deals behave alike: the 60 contest businesses, used before."""
    runs = {}
    with Path("results/method_contest/forecasts.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, strict=True):
            runs.setdefault((int(r["seed"]), r["arm"]), []).append((float(r["actual"]), float(r["flow"])))
    seeds = sorted({s for s, _ in runs})
    jobs = [(s, a) for s in seeds for a in ("stable", "seasonal")]
    with ProcessPoolExecutor(workers) as pool:
        level = dict(zip(jobs, pool.map(contest_level, jobs)))
    out = {}
    for arm in contest.ARMS:
        ours = theirs = 0.0
        for s in seeds:
            actual, flow = np.array(runs[s, arm])[change_week(s) + 1:].T
            ours += np.abs(flow * level[s, "seasonal" if arm.startswith("seasonal") else "stable"] - actual).sum()
            theirs += np.abs(flow - actual).sum()
        out[arm] = round(float(ours / theirs - 1), 4)
    return {"set": "method contest, already used", "businesses": len(seeds), "corrected": int(sum(level[s, "stable"] != 1 for s in seeds)),
            "extra_error": out}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--set", choices=SETS, required=True)
    g.add_argument("--workers", type=int, default=2)
    g.add_argument("--output", type=Path, required=True)
    e = sub.add_parser("evaluate")
    e.add_argument("--input", type=Path, required=True)
    e.add_argument("--output", type=Path)
    for name, words in (("explain", "Why the forecast ran high in practice"), ("cost", "What the correction costs where it is not needed")):
        w = sub.add_parser(name, help=words)
        w.add_argument("--workers", type=int, default=2)
        w.add_argument("--output", type=Path)
    a = parser.parse_args(argv)
    if a.command == "generate":
        first, count = SETS[a.set]
        generate(a.output, range(first, first + count), a.workers)
        return
    text = json.dumps({"explain": explain, "cost": cost}[a.command](a.workers) if a.command != "evaluate" else evaluate(a.input), indent=2) + "\n"
    print(text)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
