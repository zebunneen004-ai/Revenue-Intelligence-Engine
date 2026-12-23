"""Exploratory: run the contest methods on the BPI Challenge 2017 loan log.

  python scripts/contest_loans.py --log "BPI Challenge 2017.xes.gz" --output results/method_contest/loans.csv
  python scripts/contest_loans.py --weekly results/method_contest/loans.csv
"""
import argparse
import csv
from datetime import timedelta
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import real_process_test as loans  # noqa: E402

METHODS = ("original", "results", "refreshed", "chain", "chain_recent", "pace", "flow")
HORIZON = 30 / 7
RECENT, LAG = 13, 5  # five months of history allow a shorter recent window than the main contest


def weekly_flows(deals, split):
    """Counts, values and moves by stage and weeks in stage, in the flow model's layout."""
    from revenue_engine.flow_forecast import AGES, LOST, STAGES, WON
    fridays = [split["first"] + timedelta(weeks=i) for i in range((split["last"] - split["first"]).days // 7 + 1)]
    n = len(fridays)
    opened, value, paid = (np.zeros((n, STAGES, AGES)) for _ in range(3))
    flows = np.zeros((n, STAGES, AGES, STAGES + 2))
    actual, before, final = np.zeros(n), np.zeros(n), np.zeros(n)
    for deal in deals:
        won, amount = loans.outcome(deal)
        states = [loans.state(deal, f) for f in fridays]
        for t, s in enumerate(states):
            if s is None:
                continue
            cell = s[0], min(s[1] // 7, AGES - 1)
            opened[t][cell] += 1
            value[t][cell] += s[2]
            if won and won <= fridays[t] + loans.HORIZON:
                paid[t][cell] += 1
                actual[t] += amount
            if t + 1 < n:
                if states[t + 1]:
                    to = states[t + 1][0]
                else:
                    to = WON if won and won <= fridays[t + 1] else LOST
                    if to == WON:
                        before[t + 1] += s[2]
                        final[t + 1] += amount
                flows[t][cell][to] += 1
    return fridays, opened, value, flows, paid, actual, before, final


def forecasts(data, first):
    from revenue_engine.flow_forecast import FORWARD, expected_moves, flow_model, weekly_table, win_chance
    fridays, opened, value, flows, paid, actual, before, final = data
    staged, count, wins = value.sum(2), opened.sum(2), paid.sum(2)
    ready = first - LAG + 1  # snapshots whose 30 days had passed before monitoring began
    rates = wins[:ready].sum(0) / count[:ready].sum(0)
    base = staged @ rates
    history = weekly_table(flows[:first - 1].sum(0))
    moves = (flows * FORWARD[None, :, None, :]).sum((1, 2, 3))
    normal = np.array([expected_moves(history, o)[0] for o in opened])
    out = {m: [] for m in METHODS}
    for t in range(first, len(fridays)):
        done = slice(max(0, t - LAG + 1 - 8), t - LAG + 1)
        window = slice(max(0, t - LAG + 1 - RECENT), t - LAG + 1)
        lately = slice(max(first - 1, t - 8), t)
        out["original"].append(base[t])
        out["results"].append(base[t] * actual[done].sum() / base[done].sum())
        out["refreshed"].append(staged[t] @ (wins[window].sum(0) / count[window].sum(0)))
        out["chain"].append((value[t] * win_chance(history, HORIZON)).sum())
        out["chain_recent"].append((value[t] * win_chance(weekly_table(flows[max(0, t - RECENT):t].sum(0)), HORIZON)).sum())
        out["pace"].append(base[t] * moves[lately].sum() / normal[lately].sum())
    out["flow"] = [r["forecast"] for r in flow_model(opened, value, flows, before, final, first, HORIZON)]
    return actual[first:], out


def evaluate(rows):
    out = {}
    for group in dict.fromkeys(r["group"] for r in rows):
        mine = [r for r in rows if r["group"] == group]
        actual = np.array([float(r["actual"]) for r in mine])
        gap = np.array([[float(r[m]) for m in METHODS] for r in mine]) - actual[:, None]
        error, n = np.abs(gap), len(mine)
        rng, block = np.random.default_rng(2026), 5
        starts = rng.integers(0, n - block + 1, (2000, n // block + 1))
        draws = [error[(s[:, None] + np.arange(block)).ravel()[:n]].sum(0) for s in starts]
        change = np.sort([d[-1] / d[0] - 1 for d in draws])
        out[group] = {"weeks": n, "error": dict(zip(METHODS, (error.sum(0) / actual.sum()).round(4).tolist())),
                      "bias": dict(zip(METHODS, (gap.sum(0) / actual.sum()).round(4).tolist())),
                      "flow_against_original": round(float(error[:, -1].sum() / error[:, 0].sum() - 1), 4),
                      "interval_95": [round(float(change[49]), 4), round(float(change[1949]), 4)]}
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--log", type=Path)
    source.add_argument("--weekly", type=Path)
    parser.add_argument("--output", type=Path)
    a = parser.parse_args(argv)
    if a.log:
        rows, deals = [], loans.read_log(a.log)
        for group in ("All", *loans.GOALS):
            data = weekly_flows([d for d in deals if group in ("All", d[0])], loans.SPLIT)
            first = data[0].index(loans.SPLIT["monitor"])
            actual, made = forecasts(data, first)
            rows += [dict(group=group, friday=data[0][first + i].isoformat(), actual=round(actual[i]),
                          **{m: round(made[m][i]) for m in METHODS}) for i in range(len(actual))]
        if a.output:
            with a.output.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
    else:
        with a.weekly.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, strict=True))
    print(json.dumps(evaluate(rows), indent=2))


if __name__ == "__main__":
    main()
