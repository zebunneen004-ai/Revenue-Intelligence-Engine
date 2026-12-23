"""Check the bounds in docs/slowdown-theory.md, and tie its figures to archived results."""
import csv
import json
from itertools import product
from pathlib import Path
import runpy
from statistics import mean

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
T = runpy.run_path(str(ROOT / "scripts/slowdown_theory.py"))
PAGE = (ROOT / "docs/slowdown-theory.md").read_text(encoding="utf-8")
values, slow = T["values"], T["slow"]


def line(moves, lost):
    """Stages in a row, with no dependence on time in stage."""
    k = len(moves)
    t = np.zeros((k, 1, k + 2))
    for i, (p, l) in enumerate(zip(moves, lost)):
        t[i, 0, i + 1], t[i, 0, k + 1], t[i, 0, i] = p, l, 1 - p - l
    return t


def kept(table, alpha, weeks):
    return values(slow(table, alpha), weeks)[weeks, 0, 0] / values(table, weeks)[weeks, 0, 0]


def test_values_equal_a_direct_sum_over_paths():
    p, l, weeks = (0.2, 0.3), (0.1, 0.25), 6
    direct = sum((1 - p[0] - l[0]) ** a * p[0] * (1 - p[1] - l[1]) ** b * p[1]
                 for a, b in product(range(weeks), repeat=2) if a + b + 2 <= weeks)
    assert values(line(p, l), weeks)[weeks, 0, 0] == pytest.approx(direct)


def test_simple_case_bounds_and_both_ends():
    rng = np.random.default_rng(1)
    for _ in range(300):
        k = int(rng.integers(1, 5))
        p, l, alpha = rng.uniform(0.05, 0.6, k), rng.uniform(0.02, 0.39, k), rng.uniform(0.1, 1)
        table = line(p, l)
        limit = np.prod(alpha * (p + l) / (alpha * p + l))
        assert kept(table, alpha, k) == pytest.approx(alpha ** k)
        assert kept(table, alpha, 4000) == pytest.approx(limit)
        for weeks in (k + 1, k + 7, k + 30):
            assert alpha ** k - 1e-12 <= kept(table, alpha, weeks) <= limit + 1e-12


def test_random_models_agree_with_the_table_of_claims():
    for (duration, regress, skip), broken in T["check_random"](60, seed=11, long=400).items():
        assert broken["lower"] == broken["at_most_one_when_forward_is_good"] == 0
        if not (regress or skip):
            assert broken["at_most_one"] == broken["at_most_limit"] == 0


def test_gap_formula():
    """The loss from slowing equals the week-by-week sum on the page."""
    table = T["random_table"](np.random.default_rng(5), 3, 4, True, True, True)
    alpha, weeks = 0.7, 8
    v, w, slowed = values(table, weeks), values(slow(table, alpha), weeks), slow(table, alpha)
    here = np.zeros((3, 4))
    here[0, 0] = 1
    total = 0
    for t in range(weeks):
        left, after = weeks - t - 1, np.zeros((3, 4))
        for s, a in product(range(3), range(4)):
            older = min(a + 1, 3)
            for d in range(s + 1, 4):
                worth = 1 if d == 3 else v[left, d, 0]
                total += here[s, a] * (1 - alpha) * table[s, a, d] * (worth - v[left, s, older])
            for d in range(3):
                after[d, older if d == s else 0] += here[s, a] * slowed[s, a, d]
        here = after
    assert v[weeks, 0, 0] - w[weeks, 0, 0] == pytest.approx(total)


def test_published_examples():
    table = line((0.15, 0.15), (0.05, 0.05))
    for weeks, label in ((2, "2 weeks"), (4, "4 weeks"), (9, "9 weeks"), (20, "20 weeks"), (4000, "No limit")):
        r = kept(table, 0.8, weeks)
        assert f"| {label} | {r:.3f} | {100 * (1 - r):.0f}% |" in PAGE
    routes = np.zeros((3, 1, 5))
    routes[0, 0, [3, 1, 4]] = 0.005, 0.495, 0.5
    routes[1, 0, [2, 4]] = routes[2, 0, [3, 4]] = 0.1, 0.9
    assert kept(routes, 0.8, 1) == pytest.approx(0.8)
    assert kept(routes, 0.8, 4000) == pytest.approx(0.741, abs=5e-4)


def test_published_project_and_random_figures():
    with (ROOT / "results/theory/by_business.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    names = {"1": "1 (earliest)", "2": "2", "3": "3", "4": "4 (last)"}
    for stage, name in names.items():
        mine = [r for r in rows if r["stage"] == stage]
        assert len(mine) == 40
        cells = [mean(float(r[k]) for r in mine) for k in ("path_bound", "kept", "long_run")]
        assert "| " + " | ".join([name, *(f"{c:.3f}" for c in cells)]) + " |" in PAGE
    seeds = {r["seed"] for r in rows}
    total = lambda s, k: sum(float(r[k]) for r in rows if r["seed"] == s)
    assert f"| Whole pipeline | | {mean(total(s, 'value_after') / total(s, 'value_before') for s in seeds):.3f} | |" in PAGE
    assert all(r["at_most_one"] == "1" for r in rows)
    assert len({r["seed"] for r in rows if r["at_most_limit"] == "0"}) == 14
    random = json.loads((ROOT / "results/theory/random_models.json").read_text(encoding="utf-8"))
    count = lambda k: sum(r["broken"][k] for r in random)
    assert sum(r["models"] for r in random) == 32000 and count("lower") == 0
    assert f"failed in {count('at_most_one')}, and never" in PAGE and count("at_most_one_when_forward_is_good") == 0
    assert f"failed in {count('at_most_limit'):,}, all" in PAGE
