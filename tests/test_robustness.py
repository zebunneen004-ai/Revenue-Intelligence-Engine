"""Check the robustness study before it is run: its businesses, its scoring and its written plan."""
import csv
from pathlib import Path
import sys

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import robustness_study as study  # noqa: E402


@pytest.mark.parametrize("name", study.SETS)
def test_every_setting_is_spread_evenly_over_its_range(name):
    first, count = study.SETS[name]
    drawn = [study.business(s) for s in range(first, first + count)]
    assert drawn[3] == study.business(first + 3)
    for setting, (low, high, multiplies) in study.VARIED.items():
        v = np.array([d[setting] for d in drawn], float)
        share = np.log(v / low) / np.log(high / low) if multiplies else (v - low) / (high - low)
        # One business in each equal slice. Whole numbers of deals can round across an edge.
        slices = np.bincount(np.clip((share * count).astype(int), 0, count - 1), minlength=count)
        assert (slices == 1).all() if setting != "n_opportunities" else slices.max() <= 2


def test_seeds_outside_both_sets_are_refused():
    with pytest.raises(ValueError, match="neither the practice set nor the test set"):
        study.business(93001)


def test_the_usual_shape_changes_nothing():
    from revenue_engine.simulate import generate
    cfg = yaml.safe_load((ROOT / "config/scale20k.yaml").read_text(encoding="utf-8"))
    cfg["simulation"]["n_opportunities"] = 60
    usual = generate(cfg)
    cfg["simulation"]["shape"] = {"stage_days": 1.0, "amount_sigma": 0.75, "hidden_quality": 1.0, "win_shift": 0.0,
                                  "large_deal_days": 0.0, "post_loss_shift": 0.0}
    same = generate(cfg)
    assert usual.stage_history.equals(same.stage_history) and usual.opportunities.equals(same.opportunities)
    cfg["simulation"]["shape"] = {"stage_days": 2.0}
    slower = generate(cfg)
    assert slower.stage_history.groupby("opportunity_id").size().mean() < usual.stage_history.groupby("opportunity_id").size().mean()
    cfg["simulation"]["shape"] = {"speed": 2.0}
    with pytest.raises(ValueError, match="Unknown shape setting"):
        generate(cfg)


def write(path, forecast):
    """Three businesses with revenue of 100 a week. forecast(seed, condition, method) gives a constant forecast."""
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(study.FIELDS)
        for seed in (149001, 149002, 149003):
            for c in study.CONDITIONS:
                w.writerows((seed, c, i, 100, *(forecast(seed, c, m) for m in study.METHODS)) for i in range(study.WEEKS))


def test_scoring_by_hand(tmp_path):
    path = tmp_path / "weekly.csv"
    write(path, lambda seed, c, m: {"flow": 110, "average": 80}.get(m, 150))
    result = study.evaluate(path)
    assert result["set"].startswith("part of a set")
    assert result["error"]["stop"]["flow"] == 0.1 and result["bias"]["stop"]["average"] == -0.2
    assert result["main"] == {"flow_against_average": -0.5, "interval_95": [-0.5, -0.5], "share_of_businesses_better": 1.0, "passed": True}
    assert result["safety"]["passed"] and result["safety"]["stable_flow_against_original"] == -0.8
    # The range is the forecast plus or minus its usual miss, so it always just reaches the outcome.
    assert result["inside_80_range"]["stable"]["flow"] == 1 and result["range_score"]["stable"]["flow"] == 0.2


def test_a_lead_in_too_few_businesses_does_not_pass(tmp_path):
    path = tmp_path / "weekly.csv"
    write(path, lambda seed, c, m: {"flow": 101 if seed == 149001 else 141, "average": 140}.get(m, 150))
    main = study.evaluate(path)["main"]
    assert main["flow_against_average"] < 0 and main["share_of_businesses_better"] == pytest.approx(1 / 3, abs=1e-4)
    assert not main["passed"]


def test_unfinished_files_are_refused(tmp_path):
    path = tmp_path / "weekly.csv"
    write(path, lambda *_: 100)
    path.write_text("\n".join(path.read_text(encoding="utf-8").splitlines()[:-1]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Incomplete file"):
        study.evaluate(path)


def test_the_plan_describes_the_code():
    plan = (ROOT / "docs/robustness-protocol.md").read_text(encoding="utf-8")
    for first, count in study.SETS.values():
        assert f"seeds {first} to {first + count - 1}" in plan
    low, high, _ = study.VARIED["n_opportunities"]
    assert f"{low:,} to {high:,}" in plan and f"at {study.BIG_DEAL_SPEED:.0%} speed" in plan
    assert f"by {study.LOSS_SHIFT} in log-odds" in plan and f"at {study.STOP_SPEED:.0%} speed for eight weeks" in plan
    published = (ROOT / "results/robustness/summary.json").exists()
    assert published != ("Status: planned, not run" in plan)
