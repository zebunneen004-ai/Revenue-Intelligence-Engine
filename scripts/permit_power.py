"""What could the permit test show? Simulate shutdowns of known size from 2017 and 2018 permit rates.

  python scripts/permit_power.py --permits i98e-djp9.csv --output results/permits/power.json
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import permit_test as study  # noqa: E402

HISTORY, SHOCK, SCORED = 104, 115, 41
CASES = {
    "No slowdown": lambda k: 1.0,
    "Steady at 80%": lambda k: 0.8,
    "Steady at 60%": lambda k: 0.6,
    "25% for 8 weeks, then 75%": lambda k: 0.25 if k < 8 else 0.75,
    "25% for 6 weeks, then normal": lambda k: 0.25 if k < 6 else 1.0,
}


def usual(path):
    """Weekly table, typical pipeline, arrivals, and how much weekly activity varies beyond chance."""
    from revenue_engine.flow_forecast import FORWARD, LOST, WON, expected_moves, weekly_table
    permits = study.load(path, study.PERIODS["practice"][-1])
    f = study.weekly_flows(permits[permits.kind.isin(study.REVIEW)], "2017-01-06", "2018-10-26", "permits")
    flows, opened = f["flows"][:-1], f["open"]
    table = weekly_table(flows.sum(0))
    expected = np.array([expected_moves(table, o)[0] for o in opened[:-1]])
    ratio = (flows * FORWARD[None, :, None, :]).sum((1, 2, 3)) / expected
    size = opened.sum((1, 2))
    arrivals = (np.diff(size) + flows[..., [WON, LOST]].sum((1, 2, 3))).mean()
    return table, opened[60:].mean(0).round().astype(int), arrivals, np.sqrt(max(ratio.var() - (1 / expected).mean(), 0))


def simulate(table, start, arrivals, spread, speed, rng):
    from revenue_engine.flow_forecast import AGES, STAGES, WON, adjust, win_chance
    weeks = SHOCK + SCORED + 9
    opened, flows = np.zeros((weeks, STAGES, AGES)), np.zeros((weeks, STAGES, AGES, STAGES + 2))
    now = start.copy()
    for t in range(weeks):
        opened[t] = now
        pace = max(0.05, 1 + spread * rng.standard_normal()) * (speed(t - SHOCK + 1) if t >= SHOCK - 1 else 1)
        chance, then = adjust(table, pace), np.zeros_like(now)
        for s in range(2):
            for a in range(AGES):
                if now[s, a]:
                    moved = rng.multinomial(now[s, a], chance[s, a] / chance[s, a].sum())
                    flows[t, s, a] = moved
                    then[s, min(a + 1, AGES - 1)] += moved[s]
                    then[1, 0] += moved[1] if s == 0 else 0
        then[0, 0] += rng.poisson(arrivals)
        now = then
    # Permits issued within 60 days of each Friday, following that week's pipeline through the moves that happened.
    seen = np.where(opened[..., None] > 0, flows / np.maximum(opened, 1)[..., None], table)
    paid = np.zeros_like(opened)
    for t in range(weeks - 9):
        chance = 4 / 7 * seen[t + 8][..., WON]
        for h in range(7, -1, -1):
            step = seen[t + h]
            onward = np.einsum("sad,d->sa", step[..., :STAGES], chance[:, 0])
            stay = step[np.arange(STAGES), :, np.arange(STAGES)]
            older = chance[:, np.minimum(np.arange(AGES) + 1, AGES - 1)]
            chance = step[..., WON] + onward + stay * (older - chance[:, :1])
        paid[t] = opened[t] * chance
    keep = slice(0, weeks - 9)
    won = flows[..., WON].sum((1, 2))
    return dict(open=opened[keep], value=opened[keep], flows=flows[keep], paid=paid[keep],
                actual=paid.sum((1, 2))[keep], won=won[keep])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--permits", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=200)
    parser.add_argument("--output", type=Path)
    a = parser.parse_args(argv)
    parts, out = usual(a.permits), {"runs": a.runs}
    out["weekly_spread_beyond_chance"] = round(float(parts[-1]), 3)
    flow = study.METHODS.index("flow")
    for name, speed in CASES.items():
        rng, errors, change = np.random.default_rng(1), [], []
        for _ in range(a.runs):
            f = simulate(*parts, speed, rng)
            made = study.forecasts(f, HISTORY)
            actual = f["actual"][SHOCK:]
            gap = np.abs(np.array([made[m][SHOCK - HISTORY:] for m in study.METHODS]) - actual)
            errors.append(gap.sum(1) / actual.sum())
            starts = rng.integers(0, SCORED - 8, (400, 5))
            total = gap[:, (starts[:, :, None] + np.arange(9)).reshape(400, -1)[:, :SCORED]].sum(2)
            change.append(np.sort(total[flow] / total, axis=1)[:, 389] - 1)
        errors, change = np.array(errors), np.array(change)
        ratio = errors[:, [flow]] / errors - 1
        rate = lambda hit: dict(zip(study.METHODS[:-1], (hit[:, :-1].mean(0)).round(2).tolist()))
        out[name] = {"error": dict(zip(study.METHODS, errors.mean(0).round(3).tolist())),
                     "flow_ahead": rate(ratio < 0), "flow_ahead_with_interval": rate((ratio < 0) & (change < 0)),
                     "main_mark_met": round(float(((ratio[:, 0] <= -0.2) & (change[:, 0] < 0)).mean()), 2)}
    text = json.dumps(out, indent=2) + "\n"
    print(text)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
