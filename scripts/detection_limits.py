"""How many deals does a team need before the caution can tell a slowdown from chance?

  python scripts/detection_limits.py --output results/detection_limits.json
"""
import argparse
import json
from pathlib import Path

import numpy as np

EXPECTED, SPEEDS, SPREADS = (5, 10, 20, 40, 80, 160), (0.8, 0.6, 0.4, 0.2), (1.0, 2.0)
CHANCE = 0.13  # a typical deal's chance of moving forward in one week


def states(expected, speed, spread, rng, runs=20000, before=12, after=8):
    """The published caution rule on simulated weeks. Returns its state for every run and week."""
    from revenue_engine.early_warning import CLOSE_AT, OPEN_AT, WINDOW
    deals = round(expected / CHANCE)
    pace = np.r_[np.ones(before), np.full(after, speed)]
    chance = np.full((runs, before + after), CHANCE) * pace
    if spread > 1:
        # Busy and quiet weeks: the same average, with weekly variance `spread` squared times larger.
        size = np.sqrt((spread ** 2 - 1) * (1 - CHANCE) / (deals * CHANCE))
        shape = 1 / size ** 2
        chance = np.minimum(chance * rng.gamma(shape, 1 / shape, chance.shape), 1)
    z = (deals * CHANCE - rng.binomial(deals, chance)) / np.sqrt(deals * CHANCE * (1 - CHANCE)) / spread
    total = np.cumsum(np.c_[np.zeros((runs, WINDOW)), z], 1)
    score = (total[:, WINDOW:] - total[:, :-WINDOW]) / np.sqrt(WINDOW)
    score[:, :WINDOW - 1] = -np.inf
    state, active = np.zeros_like(score, bool), np.zeros(runs, bool)
    for t in range(score.shape[1]):
        active = score[:, t] >= np.where(active, CLOSE_AT, OPEN_AT)
        state[:, t] = active
    return state


def noticed_speed(expected, spread=1.0):
    """Speed at which four weeks of shortfall reach the opening level on average."""
    from revenue_engine.early_warning import OPEN_AT, WINDOW
    return max(0.0, 1 - OPEN_AT * spread / np.sqrt(WINDOW) * np.sqrt((1 - CHANCE) / expected))


def study():
    rng, out = np.random.default_rng(2026), []
    for spread in SPREADS:
        for expected in EXPECTED:
            calm = states(expected, 1.0, spread, rng, runs=2000, before=0, after=523)
            opened = (calm[:, 4:] & ~calm[:, 3:-1]).sum() / (2000 * 519 / 52)
            out.append({"spread": spread, "expected": expected, "false_cautions_per_year": round(float(opened), 2),
                        "noticed_speed": round(float(noticed_speed(expected, spread)), 3),
                        "caught": {f"{s:g}": round(float(states(expected, s, spread, rng)[:, 12:].any(1).mean()), 3) for s in SPEEDS}})
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path)
    a = parser.parse_args(argv)
    rows = study()
    for r in rows:
        print(r)
    if a.output:
        a.output.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
