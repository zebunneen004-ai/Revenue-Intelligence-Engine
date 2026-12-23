"""Recovery scenarios: the arithmetic, the simulated shutdowns and the published figures."""
import csv
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

from revenue_engine.flow_forecast import AGES, LOST, STAGES, WON, adjust, win_chance
from revenue_engine.recovery import scenario_range, scenarios, speed_now, usual_miss, win_chance_along

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import recovery_study as study  # noqa: E402


@pytest.fixture
def table():
    rng = np.random.default_rng(3)
    t = np.zeros((STAGES, AGES, STAGES + 2))
    for s in range(STAGES):
        forward, lost = rng.uniform(0.05, 0.25, AGES), rng.uniform(0.01, 0.1, AGES)
        t[s, :, s + 1 if s + 1 < STAGES else WON] = forward
        t[s, :, LOST] = lost
        t[s, :, s] = 1 - forward - lost
    return t


def test_a_constant_speed_matches_the_flow_model(table):
    expected = win_chance(adjust(table, 0.6, 0.8))
    assert np.allclose(win_chance_along(table, [(0.6, 0.8)] * 9), expected)


def test_scenarios_by_hand():
    t = np.zeros((STAGES, AGES, STAGES + 2))
    t[:, :, :STAGES] = np.eye(STAGES)[:, None, :]
    t[3, :, 3], t[3, :, WON] = 0.5, 0.5
    value = np.zeros((STAGES, AGES))
    value[3, 0] = 100
    # Two weeks ahead. Closed means no wins at all.
    assert scenarios(t, value, 0.0, 0.0, back_in=(0, 1, None), horizon=2) == pytest.approx([75, 50, 0])
    assert scenarios(t, value, 0.0, 0.0, price=0.9, back_in=(0,), horizon=2) == pytest.approx([67.5])


def test_a_later_recovery_never_helps_when_work_is_slow(table):
    value = np.full((STAGES, AGES), 10.0)
    path = scenarios(table, value, 0.3, 1.0)
    assert path == sorted(path, reverse=True)
    assert path[0] == pytest.approx((value * win_chance(table)).sum())


def test_speed_and_range():
    assert speed_now([50, 10, 10], [20, 20, 20]) == pytest.approx(25 / 45)
    with pytest.raises(ValueError):
        speed_now([1], [1, 2])
    assert usual_miss([100] * 11, [90] * 11) is None
    assert usual_miss([100] * 12, [100 - i for i in range(12)]) == pytest.approx(0.10)
    assert scenario_range([50, 80], 0.1) == pytest.approx((45, 88))
    assert scenario_range([50, 80], 1.5)[0] == 0


def test_the_slow_clock_delays_only_what_is_still_to_come():
    day = lambda n: pd.Timestamp("2023-06-02") + pd.Timedelta(days=n)
    raw = {"opportunities": pd.DataFrame({"opportunity_id": ["a", "b"], "created_at": [day(0), day(14)], "closed_at": [day(10), day(28)]}),
           "stage_history": pd.DataFrame({"opportunity_id": ["a", "a", "b"], "entered_at": [day(0), day(10), day(21)]}),
           "amount_history": pd.DataFrame({"opportunity_id": ["b"], "effective_at": [day(14)]})}
    speed = np.ones(20)
    speed[1:3] = 0.5  # days 7 to 21 run at half speed
    out = study.slow_clock(raw, speed)
    assert out["stage_history"].entered_at.tolist() == [day(0), day(13), day(24)]
    assert out["opportunities"].closed_at.tolist() == [day(13), day(31)]
    assert out["amount_history"].effective_at.tolist() == [day(14)]
    same = study.slow_clock(raw, np.ones(20))
    assert same["opportunities"].equals(raw["opportunities"])


def test_published_results_match_the_archived_weeks():
    result = study.evaluate(ROOT / "results/recovery/weekly.csv")
    assert result == json.loads((ROOT / "results/recovery/summary.json").read_text(encoding="utf-8"))
    assert all(c["passed"] for c in result["checks"].values()) and len(result["checks"]) == 10
    text = (ROOT / "docs/recovery.md").read_text(encoding="utf-8")
    whole = lambda v: f"{100 * v:.0f}%".replace("-", "\u2212")
    for check in ("right_date", "two_weeks_out", "four_weeks_out", "coverage"):
        cells = [f"{whole(c['value'])} ({whole(c['interval_95'][0])} to {whole(c['interval_95'][1])})"
                 for c in (result["checks"][f"{arm}/{check}"] for arm in study.ARMS)]
        assert "| " + " | ".join(cells) + " | Pass |" in text
    for arm, name in (("sudden", "Sudden recovery"), ("gradual", "Gradual recovery")):
        assert "| " + " | ".join([name, *(f"{100 * result[arm]['error'][k]:.1f}%" for k in study.MEASURES)]) + " |" in text


def test_gain_without_a_date():
    """Averaging the five scenarios, recomputed here from the archive."""
    ours, flow = dict.fromkeys(study.ARMS, 0.0), dict.fromkeys(study.ARMS, 0.0)
    with (ROOT / "results/recovery/weekly.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, strict=True):
            if r["caution"] == "1" and int(r["week"]) > study.shock(int(r["seed"]))[0]:
                actual = float(r["actual"])
                ours[r["arm"]] += abs(sum(float(r[n]) for n in study.NAMES) / 5 - actual)
                flow[r["arm"]] += abs(float(r["flow"]) - actual)
    cut = [round(100 * (1 - ours[a] / flow[a])) for a in study.ARMS]
    text = (ROOT / "docs/recovery.md").read_text(encoding="utf-8")
    assert f"cuts the error by {cut[0]}% after a sudden recovery and {cut[1]}% after a gradual one" in text


def test_permit_illustration():
    with (ROOT / "results/permits/scenarios.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, strict=True))
    for by in ("value", "permits"):
        mine = [r for r in rows if r["by"] == by]
        assert len(mine) == 17
        assert sum(float(r["low"]) <= float(r["actual"]) <= float(r["high"]) for r in mine) == 15


def test_detection_limits():
    import detection_limits as limits
    rows = json.loads((ROOT / "results/detection_limits.json").read_text(encoding="utf-8"))
    text = (ROOT / "docs/detection-limits.md").read_text(encoding="utf-8")
    for r in rows:
        cells = [str(r["expected"]), *(f"{100 * r['caught'][s]:.0f}%" for s in ("0.8", "0.6", "0.4", "0.2")), f"{r['false_cautions_per_year']:.2f}"]
        assert "| " + " | ".join(cells) + " |" in text
    # Half as deep a slowdown needs four times the deals.
    assert 1 - limits.noticed_speed(80) == pytest.approx((1 - limits.noticed_speed(20)) / 2)
    assert 1 - limits.noticed_speed(80, 2.0) == pytest.approx(1 - limits.noticed_speed(20))
    caught = limits.states(20, 0.6, 1.0, np.random.default_rng(1), runs=2000)[:, 12:].any(1).mean()
    assert caught > 0.97
